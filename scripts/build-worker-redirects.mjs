#!/usr/bin/env node
/**
 * THE MUSEUM — bake `_redirects` into the serving Worker (hook c389; the Janitor's D667, 2026-10-17: "forward old
 * addresses from now on (we build the forward)").
 *
 * The same shape, and for the same reason, as scripts/build-worker-headers.mjs: Cloudflare Pages reads `_redirects`
 * off the deploy itself, a Worker cannot (no filesystem, and `_redirects` is a hosting control file that
 * scripts/r2-sync.mjs keeps out of the R2 tree), so this script parses the checked-in `_redirects` at BUILD time into
 * `worker/redirects.json`, which `worker/index.mjs` imports and applies per request.
 *
 * THE POINT OF DOING IT THIS WAY: `_redirects` stays the single source of truth in the platform's own standard format,
 * so the Pages rollback path and the live Worker forward identically from one file, and the file stays readable and
 * hand-editable. scripts/fixers/forward-moved-pages.py regenerates the block between `# forwards:start/end` from git's
 * own record of what moved; everything else in the file is somebody's hand-written rule and is carried across
 * untouched.
 *
 * Run:
 *   node scripts/build-worker-redirects.mjs           # write worker/redirects.json
 *   node scripts/build-worker-redirects.mjs --check   # fail if it is stale
 *
 * `--check` is what the R2 deploy path runs first (scripts/r2-sync.mjs), so a deploy can never ship a Worker whose
 * baked forwards lag the file.
 *
 * OUTPUT SHAPE
 *   {
 *     "_generated": "...",          // provenance, never hand-edit
 *     "sourceSha256": "<hex>",      // of _redirects, for the staleness check
 *     "exact": { "/old": ["/new", 301], ... }   // exact-path rules, the only kind the museum emits
 *   }
 *
 * A map, not a list: the Worker's lookup is one hash hit per 404, whatever the rule count. Splats and placeholders are
 * REFUSED here rather than half-supported — the museum's forwards are one moved page to one moved page, and a rule
 * this bake cannot represent must fail the build loudly instead of silently not forwarding.
 */
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SOURCE = resolve(ROOT, "_redirects");
const OUT = resolve(ROOT, "worker", "redirects.json");
const OK_STATUS = new Set([301, 302, 303, 307, 308]);

/**
 * Parse Cloudflare's `_redirects` format: one rule per line, `from to [status]`, `#` comments, blank lines ignored.
 * Both paths must be absolute and exact (no `*`, no `:placeholder`); the status defaults to Cloudflare's own 302.
 */
export function parseRedirects(text) {
  const exact = {};
  const problems = [];
  const lines = text.split(/\r?\n/);

  for (let i = 0; i < lines.length; i++) {
    const stripped = lines[i].trim();
    if (!stripped || stripped.startsWith("#")) continue;
    const parts = stripped.split(/\s+/);
    if (parts.length < 2 || parts.length > 3) {
      problems.push(`line ${i + 1}: expected "from to [status]" — got ${JSON.stringify(stripped)}`);
      continue;
    }
    const [from, to, rawStatus] = parts;
    if (!from.startsWith("/")) {
      problems.push(`line ${i + 1}: the old address must start with "/" — got ${JSON.stringify(from)}`);
      continue;
    }
    if (/[*:]/.test(from) || /[*:]/.test(to.replace(/^https?:/, ""))) {
      problems.push(`line ${i + 1}: splats and :placeholders are not baked — one moved page, one rule (${JSON.stringify(stripped)})`);
      continue;
    }
    const status = rawStatus === undefined ? 302 : Number(rawStatus);
    if (!OK_STATUS.has(status)) {
      problems.push(`line ${i + 1}: ${JSON.stringify(rawStatus)} is not a redirect status`);
      continue;
    }
    if (from === to) {
      problems.push(`line ${i + 1}: a rule from an address to itself would loop`);
      continue;
    }
    if (Object.prototype.hasOwnProperty.call(exact, from)) {
      problems.push(`line ${i + 1}: ${JSON.stringify(from)} already has a forward above it`);
      continue;
    }
    exact[from] = [to, status];
  }

  // A chain (A -> B where B -> C) costs the visitor two round trips and, if it ever closed on itself, would loop.
  // The fixer collapses chains at source; this catches a hand-written one.
  for (const [from, [to]] of Object.entries(exact)) {
    if (Object.prototype.hasOwnProperty.call(exact, to)) {
      problems.push(`${JSON.stringify(from)} forwards to ${JSON.stringify(to)}, which forwards on — collapse it`);
    }
  }

  return { exact, problems };
}

function build() {
  if (!existsSync(SOURCE)) {
    throw new Error("_redirects is missing — the Worker's forwards come from it and nowhere else.");
  }
  const text = readFileSync(SOURCE, "utf8");
  const { exact, problems } = parseRedirects(text);
  if (problems.length) {
    throw new Error(`_redirects did not parse cleanly:\n  - ${problems.join("\n  - ")}`);
  }
  return {
    _generated: "scripts/build-worker-redirects.mjs — generated from _redirects; never hand-edit",
    sourceSha256: createHash("sha256").update(text).digest("hex"),
    exact,
  };
}

const manifest = build();
const serialized = JSON.stringify(manifest, null, 2) + "\n";
const n = Object.keys(manifest.exact).length;

if (process.argv.includes("--check")) {
  const existing = existsSync(OUT) ? readFileSync(OUT, "utf8") : null;
  if (existing !== serialized) {
    console.error(
      "build-worker-redirects: worker/redirects.json is STALE (or missing) relative to _redirects.\n" +
        "Run `npm run worker:redirects` and commit the result before deploying.",
    );
    process.exit(1);
  }
  console.log(`build-worker-redirects: OK — worker/redirects.json matches _redirects (${n} forward(s)).`);
} else {
  mkdirSync(dirname(OUT), { recursive: true });
  writeFileSync(OUT, serialized);
  console.log(`build-worker-redirects: worker/redirects.json written — ${n} forward(s).`);
}
