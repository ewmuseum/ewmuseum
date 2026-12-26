#!/usr/bin/env node
/**
 * worker/test-page-limiter.mjs — the page rate limiter's own test (hook c314, the Janitor's D567). No network, no Worker
 * runtime, no wrangler:
 *
 *   node worker/test-page-limiter.mjs
 *
 * Exits 0 on green, 1 on any failure — per this repo's first invariant, read the exit code, not the printed output.
 *
 * worker/index.mjs cannot be imported by plain Node (it imports headers.json without an import attribute), which is why
 * the limiter lives in its own module and is tested here directly, exactly as worker/find-record.mjs is. Covered: the
 * exempt paths (and the percent-encoded near-misses that must NOT be exempt), the forum box, within the limit, over it
 * (the 429's status, Retry-After, body, Cache-Control and X-Robots-Tag), the optional site-wide ceiling, how many
 * binding calls are spent, fail-open on a missing binding and on a throwing one, and that the limiter steps aside
 * (returns null) in every case where the page must be served unchanged.
 */
import {
  pageRateLimit, pageLimitExempt, isForumBox, tooManyRequests,
  PAGE_RETRY_AFTER_S, PAGE_LIMIT, FORUM_BOX_KEYS,
} from "./page-limiter.mjs";

let fails = 0, passes = 0;
function ok(cond, what) { if (cond) passes++; else { fails++; console.log("FAIL: " + what); } }
function eq(a, b, what) { ok(JSON.stringify(a) === JSON.stringify(b), `${what}: got ${JSON.stringify(a)} want ${JSON.stringify(b)}`); }

// --- the exempt paths ------------------------------------------------------
for (const p of [
  "/robots.txt", "/sitemap.xml", "/sitemaps/sitemap-1.xml", "/sitemaps/sitemap-2.xml", "/sitemaps/", "/sitemaps",
  "/feed.xml", "/crawler", "/crawler.html", "/crawler/", "/crawler/upcoming.ics",
  "/feed/" + "a".repeat(32) + ".xml",
]) ok(pageLimitExempt(p), `exempt: ${p}`);

for (const p of [
  "/", "/index.html", "/promotions/pcw/", "/characters/x.html", "/search.html", "/style.css", "/js/theme.js",
  "/%72obots.txt",            // the raw path is tested on purpose: a percent form is never exempt
  "/robots.txt/x", "/sitemaps.xml.html", "/crawlers/x.html", "/crawler.html.bak", "/feed.xml.html",
  "/feed/short.xml",          // below the token length
  "/feed/" + "a".repeat(32) + ".xml/x",
]) ok(!pageLimitExempt(p), `not exempt: ${p}`);

// --- the forum box ---------------------------------------------------------
// The two strings are the key form worker/index.mjs's searchClientKey() produces for 91.99.77.152 and
// 2a01:4f8:1c18:636::/64 (the Cloudflare custom rule's own two entries).
ok(isForumBox("ip4:91.99.77.152"), "the forum box's v4 address is exempt");
ok(isForumBox("ip6:2a01:4f8:1c18:636::/64"), "the forum box's v6 /64 is exempt");
ok(!isForumBox("ip4:91.99.77.153") && !isForumBox("ip6:2a01:4f8:1c18:637::/64") && !isForumBox("") && !isForumBox(null),
   "nothing else is the forum box");
eq(FORUM_BOX_KEYS.size, 2, "two forum-box keys");

// --- the harness -----------------------------------------------------------
const req = (ip) => ({ headers: { get: (h) => (h.toLowerCase() === "cf-connecting-ip" ? ip : null) } });
const clientKey = (r) => {
  const ip = String(r.headers.get("CF-Connecting-IP") || "");
  return ip ? "ip4:" + ip : "ip:unknown";
};
/** A limiter binding that allows `n` calls and refuses the rest, counting every call. */
function limiter(n) {
  const b = { calls: 0, limit: async () => { b.calls += 1; return { success: b.calls <= n }; } };
  return b;
}
const u = (p) => new URL("https://ewmuseum.org" + p);
const deps = { clientKey };

// within the limit: null, and exactly one binding call
{
  const per = limiter(5);
  const res = await pageRateLimit(req("203.0.113.9"), { PAGE_LIMITER: per }, u("/promotions/pcw/"), deps);
  ok(res === null, "within the limit the limiter steps aside");
  eq(per.calls, 1, "one binding call per page request");
}

// an exempt path costs no binding call at all
{
  const per = limiter(0);
  const res = await pageRateLimit(req("203.0.113.9"), { PAGE_LIMITER: per }, u("/robots.txt"), deps);
  ok(res === null, "an exempt path is served");
  eq(per.calls, 0, "an exempt path spends no binding call");
}

// the forum box costs no binding call either
{
  const per = limiter(0);
  const res = await pageRateLimit(req("91.99.77.152"), { PAGE_LIMITER: per }, u("/characters/x.html"), deps);
  ok(res === null, "the forum box is served");
  eq(per.calls, 0, "the forum box spends no binding call");
}

// over the limit: the 429
{
  const per = limiter(0);
  const res = await pageRateLimit(req("203.0.113.9"), { PAGE_LIMITER: per }, u("/characters/x.html"), deps);
  ok(res instanceof Response, "over the limit answers a Response");
  eq(res.status, 429, "the status is 429");
  eq(res.headers.get("Retry-After"), String(PAGE_RETRY_AFTER_S), "Retry-After is the limiter's window");
  eq(res.headers.get("Cache-Control"), "no-store", "the 429 is never cached");
  eq(res.headers.get("Content-Type"), "text/plain; charset=utf-8", "a plain-text body");
  eq(res.headers.get("X-Robots-Tag"), "noindex, nofollow", "the 429 is not indexable");
  const body = await res.text();
  ok(body.length > 0 && body.length < 200, `the body is tiny (${body.length} bytes)`);
  ok(!/<[a-z]/i.test(body), "the body carries no markup");
}

// a caller's own Retry-After is honoured
{
  const res = await pageRateLimit(req("203.0.113.9"), { PAGE_LIMITER: limiter(0) }, u("/x.html"), { clientKey, retryAfter: 30 });
  eq(res.headers.get("Retry-After"), "30", "the caller's Retry-After is used");
}
eq(tooManyRequests().headers.get("Retry-After"), String(PAGE_RETRY_AFTER_S), "the default Retry-After");
ok(PAGE_LIMIT > 0 && PAGE_RETRY_AFTER_S > 0, "the documented numbers are positive");

// the optional site-wide ceiling: a second call only when the binding is bound
{
  const per = limiter(5), site = limiter(0);
  const res = await pageRateLimit(req("203.0.113.9"), { PAGE_LIMITER: per, PAGE_LIMITER_SITE: site }, u("/x.html"), deps);
  eq(res && res.status, 429, "the site ceiling can refuse a request the per-address limit allowed");
  eq([per.calls, site.calls], [1, 1], "two calls when the site ceiling is bound");
}
{
  const per = limiter(0), site = limiter(5);
  const res = await pageRateLimit(req("203.0.113.9"), { PAGE_LIMITER: per, PAGE_LIMITER_SITE: site }, u("/x.html"), deps);
  eq(res && res.status, 429, "the per-address limit refuses without asking the site ceiling");
  eq([per.calls, site.calls], [1, 0], "the site ceiling is not asked once the address is already over");
}

// FAIL OPEN — the one place this module inverts the search's rule
{
  const res = await pageRateLimit(req("203.0.113.9"), {}, u("/x.html"), deps);
  ok(res === null, "a missing PAGE_LIMITER binding serves the page (fail open)");
}
{
  const res = await pageRateLimit(req("203.0.113.9"), { PAGE_LIMITER: {} }, u("/x.html"), deps);
  ok(res === null, "a binding with no limit() serves the page (fail open)");
}
{
  const err = console.error; let logged = 0; console.error = () => { logged += 1; };
  const res = await pageRateLimit(req("203.0.113.9"), { PAGE_LIMITER: { limit: async () => { throw new Error("boom"); } } }, u("/x.html"), deps);
  console.error = err;
  ok(res === null, "a throwing limiter serves the page (fail open)");
  eq(logged, 1, "and logs once");
}
{
  const res = await pageRateLimit(req("203.0.113.9"), { PAGE_LIMITER: limiter(0) }, u("/x.html"), {});
  ok(res === null, "no clientKey: serves the page rather than limiting everyone together");
}

console.log(`\npage limiter: ${passes} passed, ${fails} failed`);
process.exit(fails ? 1 : 0);
