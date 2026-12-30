#!/usr/bin/env node
/**
 * THE MUSEUM — public-plumbing stamper (PHASE-3 PLUMBING, the Janitor's
 * directive, 2026-08-22: "go ahead and do all of the plumbing for public,
 * even with the auth wall still there for now").
 *
 * Reads data/site-config.json's `public` flag and stamps three artifacts
 * so the whole open/gated state is ONE flag flip away, never a hand-edit
 * across files:
 *
 *   - sitemap.xml + sitemaps/sitemap-N.xml — every served page (404.html
 *     excluded), generated from the same page walk validate.mjs uses. Hook
 *     c305 (launch day, Search Console: "couldn't fetch"): the sitemaps
 *     protocol caps ONE sitemap file at 50,000 URLs and 50 MB, and this
 *     museum serves 119,243 pages, so /sitemap.xml is a <sitemapindex> over
 *     children of at most 45,000 URLs each. Every <loc> is the CANONICAL
 *     extensionless URL the Worker answers with 200 (worker/index.mjs
 *     resolvePath: "/x.html" -> 308 "/x", "/x/index.html" -> 308 "/x/"),
 *     never a URL that redirects. Generated in BOTH states (it is inert
 *     behind the gate); robots.txt only advertises it when public.
 *   - robots.txt — gated: Disallow all (the gate 403s crawlers anyway;
 *     this just says so politely). Public: search crawlers welcome,
 *     sitemap advertised, and the settled crawler policy applied — bulk/AI
 *     training consumers are pointed at the repository mirror instead of
 *     the rendered site (CRAWLER POLICY, phase-3 design ledger).
 *   - _headers robots block ("# robots:start/end" markers, same chrome
 *     pattern as the clacks lines): gated -> X-Robots-Tag: noindex;
 *     public -> X-Robots-Tag: nocache (Bing/Copilot's own control: stay
 *     search-indexed, limit verbatim reuse in AI answers — the Janitor to
 *     confirm at the open).
 *
 * THE INDEXABLE FLAG (the Janitor, desk D429, 2026-10-07: "index from day
 * one" ... "the indexing should explicitly deny AI model training usage";
 * hook c115, launch day). data/site-config.json `indexable: true` opens
 * robots.txt and the `_headers` robots block to search engines on its own,
 * while `public` keeps governing the pages' own noindex meta (validate.mjs);
 * `public: true` implies it. The open robots.txt carries the Content-Signal
 * line (contentsignals.org: search=yes, ai-train=no), names the AI-training
 * crawlers it refuses, and keeps /api/ out.
 *
 * Run: folded into `npm run stats`. Idempotent. `--robots-only` stamps
 * robots.txt and _headers and leaves sitemap.xml and sitemaps/ alone (c115).
 */
import { readFileSync, writeFileSync, readdirSync, statSync, mkdirSync, rmSync } from "node:fs";
import { resolve, dirname, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { spawn, spawnSync } from "node:child_process"; // hook c436: <lastmod> from git

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const cfg = JSON.parse(readFileSync(resolve(ROOT, "data", "site-config.json"), "utf8"));
const PUBLIC = cfg.public === true;
const INDEXABLE = PUBLIC || cfg.indexable === true; // D429 (hook c115): robots.txt + the _headers robots block
const ROBOTS_ONLY = process.argv.includes("--robots-only");
const ORIGIN = "https://ewmuseum.org";
// THE SITEMAP INDEX (hook c305, 2026-10-12). 45,000 leaves headroom under the protocol's 50,000-URL cap for the pages
// the next waves add between gates. The children live in their own top-level directory: scripts/deploy-allowlist.mjs
// allows "sitemaps", .assetsignore deliberately does NOT list it, so scripts/r2-sync.mjs uploads them and the Worker
// serves them as application/xml. Both documents are written here and nowhere else.
const CHUNK = 45000;
const SITEMAP_DIR = "sitemaps";
const SM_NS = "http://www.sitemaps.org/schemas/sitemap/0.9";
const xmlDoc = (tag, lines) =>
  `<?xml version="1.0" encoding="UTF-8"?>\n<${tag} xmlns="${SM_NS}">\n${lines.map((l) => l + "\n").join("")}</${tag}>\n`;

// Same walk-exclusions as validate.mjs's reachability check.
const SKIP = new Set([".git", ".claude", "bot", "node_modules", "functions", "scripts", "js", "docs", "templates", "data"]);
const pages = [];
if (!ROBOTS_ONLY) (function collect(dir) { // --robots-only: no page walk, sitemap.xml untouched
  for (const name of readdirSync(dir)) {
    if (SKIP.has(name)) continue;
    const p = resolve(dir, name);
    if (statSync(p).isDirectory()) collect(p);
    else if (name.endsWith(".html")) pages.push(relative(ROOT, p));
  }
})(ROOT);
pages.sort();

// CANONICAL URL FORM (hook c305) — exactly worker/index.mjs resolvePath()'s canonicalization, so no <loc> is a 308:
// "/index.html" and "/x/index.html" lose the index and keep the trailing slash (the Worker serves foo/index.html at
// "/foo/"); every other "/x.html" loses the extension (the Worker serves foo.html at "/foo", .html-before-directory, so
// "/rps" and "/rps/" stay the two different pages they are). A "-index.html" leaf is an ordinary page, not a directory
// index: it only loses ".html", because endsWith("/index.html") is false for it.
const urls = pages
  .filter((p) => p !== "404.html")
  .map((p) => {
    let path = "/" + p.replace(/\\/g, "/");
    if (path.endsWith("/index.html")) path = path.slice(0, -"index.html".length);
    else if (path.endsWith(".html")) path = path.slice(0, -".html".length);
    return `${ORIGIN}${path.replace(/&/g, "&amp;")}`;
  });
// THE SITEMAP LASTMOD (hook c436, lane SEOPASS, 2026-10-21; the Janitor, chat, on Bing: verified Bingbot read robots.txt
// and all three sitemaps ~every 6 h for three days and fetched 0 pages; the sitemaps carried no <lastmod>). Every <url>
// now carries <lastmod>YYYY-MM-DD</lastmod>, the date its page last changed, from git: a page that differs from HEAD
// (or is not committed yet) changed TODAY (`date`, local), since the gate this runs in commits it; any other page takes
// the committer date (%cs) of the last commit that touched it, read newest-first from `git log` and stopped as soon as
// every page has its date. Each child's <sitemap> entry in the index carries the newest date of its own URLs. Not a git
// work tree (a scratch copy without --git), or git failing: no <lastmod> at all, the sitemaps exactly as before, never a
// guessed date. `git status` runs with --no-optional-locks, so it never writes the index under a running gate.
async function gitLastmod(rels) {
  const want = new Set(rels.map((r) => r.replace(/\\/g, "/")));
  const probe = spawnSync("git", ["-C", ROOT, "rev-parse", "--show-prefix"], { encoding: "utf8" });
  if (probe.status !== 0 || probe.stdout.trim() !== "") return null; // not the top of a git work tree
  const now = new Date();
  const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  const out = new Map();
  const st = spawnSync("git", ["--no-optional-locks", "-C", ROOT, "-c", "core.quotepath=off", "status", "--porcelain=v1", "-z",
    "--untracked-files=all", "--no-renames", "--", "*.html"], { encoding: "utf8", maxBuffer: 1 << 30 });
  if (st.status !== 0) return null;
  for (const e of st.stdout.split("\0")) if (e.length > 3 && want.has(e.slice(3))) out.set(e.slice(3), today);
  let pending = 0;
  for (const p of want) if (!out.has(p)) pending++;
  if (!pending) return out;
  const ok = await new Promise((res) => {
    const child = spawn("git", ["-C", ROOT, "-c", "core.quotepath=off", "log", "--format=%x01%cs", "--name-only", "--no-renames",
      "-z", "HEAD", "--", "*.html"], { stdio: ["ignore", "pipe", "ignore"] });
    let buf = "", date = null, done = false;
    child.stdout.setEncoding("utf8");
    child.stdout.on("data", (chunk) => {
      if (done) return;
      buf += chunk;
      const parts = buf.split("\0");
      buf = parts.pop();
      for (let tok of parts) {
        if (tok.startsWith("\n")) tok = tok.slice(1);
        if (!tok) continue;
        if (tok.charCodeAt(0) === 1) { date = tok.slice(1); continue; }
        if (date && !out.has(tok) && want.has(tok)) {
          out.set(tok, date);
          if (--pending === 0) { done = true; child.kill(); break; } // our own child, by its handle: every page dated
        }
      }
    });
    child.on("error", () => res(false));
    child.on("close", (code) => res(done || code === 0));
  });
  return ok ? out : null;
}
const SERVED = pages.filter((p) => p !== "404.html");
const LASTMOD = ROBOTS_ONLY ? null : await gitLastmod(SERVED);
const lastmodOf = new Map(); // url -> YYYY-MM-DD
if (LASTMOD) SERVED.forEach((p, i) => { const d = LASTMOD.get(p.replace(/\\/g, "/")); if (d) lastmodOf.set(urls[i], d); });
const lastmodTag = (d) => (d ? `<lastmod>${d}</lastmod>` : "");
const chunks = [];
for (let i = 0; i < urls.length; i += CHUNK) chunks.push(urls.slice(i, i + CHUNK));
if (!chunks.length) chunks.push([]); // a <sitemapindex> with no child is invalid; an empty child <urlset> is not
if (!ROBOTS_ONLY) {
  const dir = resolve(ROOT, SITEMAP_DIR);
  mkdirSync(dir, { recursive: true });
  chunks.forEach((chunk, i) => writeFileSync(resolve(dir, `sitemap-${i + 1}.xml`),
    xmlDoc("urlset", chunk.map((u) => `  <url><loc>${u}</loc>${lastmodTag(lastmodOf.get(u))}</url>`)))); // c436 lastmod
  // Stale children from a larger earlier run: this ONE directory, this ONE name shape, nothing else ever removed.
  for (const name of readdirSync(dir)) {
    const m = /^sitemap-([0-9]+)\.xml$/.exec(name);
    if (m && Number(m[1]) > chunks.length) rmSync(resolve(dir, name));
  }
  writeFileSync(resolve(ROOT, "sitemap.xml"), xmlDoc("sitemapindex",
    chunks.map((c, i) => `  <sitemap><loc>${ORIGIN}/${SITEMAP_DIR}/sitemap-${i + 1}.xml</loc>${lastmodTag(c.map((u) => lastmodOf.get(u) || "").sort().pop())}</sitemap>`))); // c436
}

const robots = INDEXABLE
  ? `# THE E-WRESTLING MUSEUM — crawler policy
#
# Search crawlers are welcome.
#
# AI-training use is NOT licensed, from here or from the repository —
# most of this collection is other people's creative work, held in
# trust; the museum cannot grant training rights it does not own.
# See LICENSE.md in the repository. No commercial use either way.
#
# WANT THE WHOLE COLLECTION? Please do not crawl it page by page.
# The entire site is published as one repository, refreshed monthly.
# One download is faster for you and cheaper for everyone than
# crawling page by page, which will mostly be challenged:
#   https://github.com/ewmuseum/ewmuseum
#   https://gitlab.com/ewmuseum1/ewmuseum
#   https://archive.org/search?query=identifier%3Aewmuseum-%2A  (dated snapshots)
# The terms above apply to those copies exactly as they do here.
#
# Content-Signal (contentsignals.org): search=yes (index us, link us,
# show short excerpts); ai-train=no (no training or fine-tuning).
# Filtered list views (a ?query) are closed to every crawler; the lists
# themselves stay open. SEO link-index crawlers are turned away.

User-agent: GPTBot
Disallow: /

User-agent: ClaudeBot
Disallow: /

User-agent: Claude-Web
Disallow: /

User-agent: anthropic-ai
Disallow: /

User-agent: CCBot
Disallow: /

User-agent: Google-Extended
Disallow: /

User-agent: Applebot-Extended
Disallow: /

User-agent: PerplexityBot
Disallow: /

User-agent: Bytespider
Disallow: /

User-agent: meta-externalagent
Disallow: /

User-agent: cohere-ai
Disallow: /

User-agent: AhrefsBot
Disallow: /

User-agent: MJ12bot
Disallow: /

User-agent: SemrushBot
Disallow: /

User-agent: DotBot
Disallow: /

User-agent: SERankingBacklinksBot
Disallow: /

# Bing's own AI-training preference (Microsoft, 30 Oct 2026): training is refused site-wide.
# The X-Robots-Tag nocache header stays beside it until 1 Feb 2027, when Bing honours this group.
User-Agent: __usage_ai-training
Disallow: /

# meta-webindexer (Meta AI's web indexer) is welcome but slowed: it sent 94,922 requests in two days.
User-agent: meta-webindexer
Crawl-delay: 5
Content-Signal: search=yes, ai-train=no
Allow: /
Disallow: /api/
Disallow: /appearances?
Disallow: /appearances.html?
Disallow: /rps?
Disallow: /rps.html?
Disallow: /relationships?
Disallow: /relationships.html?
Disallow: /reigns?
Disallow: /reigns.html?
Disallow: /bestowals?
Disallow: /bestowals.html?
Disallow: /matches?
Disallow: /matches.html?

# Claude-SearchBot is welcome but rate-limited: it was about 47% of one day's traffic.
User-agent: Claude-SearchBot
Crawl-delay: 2
Content-Signal: search=yes, ai-train=no
Allow: /
Disallow: /api/
Disallow: /appearances?
Disallow: /appearances.html?
Disallow: /rps?
Disallow: /rps.html?
Disallow: /relationships?
Disallow: /relationships.html?
Disallow: /reigns?
Disallow: /reigns.html?
Disallow: /bestowals?
Disallow: /bestowals.html?
Disallow: /matches?
Disallow: /matches.html?

# Every crawler without its own group: a Crawl-delay of 5 seconds. Search engines that honour it
# (Bing, Seznam, Petal, Yandex) stay welcome; Googlebot ignores Crawl-delay.
User-agent: *
Crawl-delay: 5
Content-Signal: search=yes, ai-train=no
Allow: /
Disallow: /api/
Disallow: /appearances?
Disallow: /appearances.html?
Disallow: /rps?
Disallow: /rps.html?
Disallow: /relationships?
Disallow: /relationships.html?
Disallow: /reigns?
Disallow: /reigns.html?
Disallow: /bestowals?
Disallow: /bestowals.html?
Disallow: /matches?
Disallow: /matches.html?

Sitemap: ${ORIGIN}/sitemap.xml
`
  : `# THE E-WRESTLING MUSEUM — the site is gated (public:false).
# Nothing to index yet; the gate answers 403 regardless.

User-agent: *
Disallow: /
`;
writeFileSync(resolve(ROOT, "robots.txt"), robots);

const headersPath = resolve(ROOT, "_headers");
const raw = readFileSync(headersPath, "utf8");
const block = INDEXABLE ? "  X-Robots-Tag: nocache, noai, noimageai" : "  X-Robots-Tag: noindex";
const re = /(  # robots:start\n)([\s\S]*?)(  # robots:end)/;
if (!re.test(raw)) throw new Error('_headers: no "# robots:start/end" marker pair found');
const out = raw.replace(re, (_w, a, _b, c) => `${a}${block}\n${c}`);
if (out !== raw) writeFileSync(headersPath, out);

console.log(`stamp-public: ${PUBLIC ? "PUBLIC" : INDEXABLE ? "gated pages, indexable" : "gated"} — sitemap.xml ${ROBOTS_ONLY ? "left as it is" : urls.length + " urls in " + chunks.length + " file(s), " + lastmodOf.size + " with <lastmod>"}, robots.txt ${INDEXABLE ? "open" : "closed"}, X-Robots-Tag ${INDEXABLE ? "nocache" : "noindex"}.`);
