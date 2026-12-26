/**
 * THE E-WRESTLING MUSEUM — the page rate limiter (the Janitor, desk D567, 2026-10-12, verbatim: "turn Bot Fight Mode off
 * (keep the AI-crawler block)" ... "I'm mostly concerned about server costs from bots ... I don't want to have to pay for
 * ridiculous server load due to blind data harvesting"; hook c314).
 *
 * WHAT IT IS. One Workers Rate Limiting call per page request, keyed on the reader's own address, allowing PAGE_LIMIT
 * requests in PAGE_RETRY_AFTER_S seconds. Over it: 429, Retry-After, a one-line plain body, never cached. Nothing else
 * about a served page changes — this module never touches serve(), its headers or its bytes; it either steps aside
 * (returns null) or answers 429 before serve() is reached.
 *
 * WHY 240 A MINUTE. Four a second, sustained, per address. The museum's `_headers` sets `Cache-Control: no-cache` for
 * everything, so one page view is an HTML request plus a handful of conditional requests for the stylesheet, the scripts
 * and the figures (mostly 304s); even a gallery page with fifty figures, opened twice in a minute, stays under this. A
 * reader never meets it. A harvester pulling 119,000 objects flat out meets it in the first minute and is held to about
 * 345,000 requests a day from one address instead of as many as it can open. Googlebot's and Bingbot's normal crawl of a
 * site this size runs well under one request a second, and both back off on a 429 with Retry-After, so no crawler needs
 * an exemption: see THE BOT QUESTION below.
 *
 * FAIL OPEN, ON PURPOSE. This is the one place the museum's limiter discipline is inverted. /api/search refuses (503)
 * when its bindings are missing, because an unmetered search spends money per call ("the search is never unmetered").
 * A page is cheap; a museum that answers 503 to every reader because a binding went missing is not. So a missing
 * PAGE_LIMITER binding, or a limiter call that throws, serves the page and logs once. The real ceiling on a runaway bill
 * is the account's own, not this function's.
 *
 * THE BOT QUESTION. Cloudflare's verified-bot signal (request.cf.botManagement.verifiedBot / verifiedBotCategory) is a
 * Bot Management field; worker/index.mjs reads no request.cf field at all today, and whether it is populated on a FREE
 * plan was not verifiable from this machine (the session that wrote this made no network call). So this module does NOT
 * consult it, and it does NOT trust a User-Agent string: a self-declared "Googlebot" is one HTTP header, which is
 * exactly what a blind harvester sends. The limit is instead set generously enough that a real search crawler never
 * reaches it. If a verified-bot signal is ever available and wanted, the hook is one `if` at the top of pageRateLimit.
 *
 * EXEMPT, never counted, never a limiter call:
 *   - /robots.txt, /sitemap*.xml, /sitemaps/* — the crawl policy and the index of what to crawl. Rate-limiting the map
 *     teaches a polite crawler exactly the wrong lesson.
 *   - /feed.xml and /feed/<token>.xml — the accessions feed (hook c221, D497); a feed reader polls on its own clock.
 *   - /crawler, /crawler.html, /crawler/* — the public crawler documentation the museum's own user-agent points at
 *     (CURATION v98) and the public upcoming-shows feed under it (D408). An operator who sees our crawler in their logs
 *     must always be able to read that page.
 *   - the forum box (FORUM_BOX_KEYS) — 91.99.77.152 and 2a01:4f8:1c18:636::/64, forum.ewmuseum.org. One Cloudflare
 *     custom rule already skips the /api/search limit for it; this keeps its page reads unlimited too.
 * The path test runs on the RAW url.pathname, not a percent-decoded one, on purpose: `/%72obots.txt` is therefore NOT
 * exempt. Exemption read too narrowly costs one limiter call; read too widely it is a bypass.
 *
 * Imported by worker/index.mjs (openDoor). No I/O but the rate-limit binding in `env`, so the whole module runs under
 * plain Node — see worker/test-page-limiter.mjs.
 */

/** The binding's window, in seconds (wrangler.toml: `period = 60`). The Retry-After the 429 carries. */
export const PAGE_RETRY_AFTER_S = 60;

/** Documentation only: the number that governs is `limit` in wrangler.toml's PAGE_LIMITER block. Kept in step by hand. */
export const PAGE_LIMIT = 240;

/**
 * The forum box, in the key form worker/index.mjs's searchClientKey() produces ("ip4:<address>", or an IPv6 address by
 * its /64 as "ip6:<four groups>::/64"). Coupled to that function by shape: if searchClientKey's form ever changes,
 * these two strings must change with it, or the exemption silently stops matching.
 */
export const FORUM_BOX_KEYS = new Set(["ip4:91.99.77.152", "ip6:2a01:4f8:1c18:636::/64"]);

/** true when this client key is the forum box's. */
export function isForumBox(key) {
  return FORUM_BOX_KEYS.has(String(key || ""));
}

const SITEMAP_RE = /^\/sitemap[A-Za-z0-9._-]*\.xml$/;
const FEED_TOKEN_PATH_RE = /^\/feed\/[A-Za-z0-9_-]{24,256}\.xml$/;

/** true when this path is never rate-limited. Pure; takes the raw (undecoded) pathname. */
export function pageLimitExempt(pathname) {
  const p = String(pathname || "");
  if (p === "/robots.txt" || p === "/feed.xml") return true;
  if (SITEMAP_RE.test(p)) return true;
  if (p === "/sitemaps" || p === "/sitemaps/" || p.startsWith("/sitemaps/")) return true;
  if (p === "/crawler" || p === "/crawler.html" || p === "/crawler/" || p.startsWith("/crawler/")) return true;
  if (FEED_TOKEN_PATH_RE.test(p)) return true;
  return false;
}

/** The 429: tiny, plain, uncached, unindexed. Not a museum page, so the `_headers` manifest is deliberately not applied. */
export function tooManyRequests(retryAfter = PAGE_RETRY_AFTER_S) {
  return new Response("Too many requests. Please slow down; the museum is read by people.\n", {
    status: 429,
    headers: {
      "Retry-After": String(retryAfter),
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Robots-Tag": "noindex, nofollow",
    },
  });
}

/**
 * The limiter. Returns null to carry on (serve the page unchanged), or a 429 Response.
 *
 * deps comes from worker/index.mjs: { clientKey(request), retryAfter? }.
 *
 * At most ONE binding call per non-exempt request. The optional site-wide ceiling costs a SECOND call, so it is taken
 * only when the PAGE_LIMITER_SITE binding is actually bound — arming it is a wrangler.toml block and no code change,
 * and while it is unbound nothing extra is spent.
 */
export async function pageRateLimit(request, env, url, deps) {
  const { clientKey, retryAfter = PAGE_RETRY_AFTER_S } = deps || {};
  if (pageLimitExempt(url.pathname)) return null;
  const per = env.PAGE_LIMITER;
  if (!per || typeof per.limit !== "function") return null; // fail open: see the header
  if (typeof clientKey !== "function") return null;
  const key = clientKey(request);
  if (isForumBox(key)) return null;
  let ok;
  try {
    const mine = await per.limit({ key });
    ok = Boolean(mine && mine.success);
    const site = env.PAGE_LIMITER_SITE;
    if (ok && site && typeof site.limit === "function") {
      const all = await site.limit({ key: "site" });
      ok = Boolean(all && all.success);
    }
  } catch (e) {
    console.error("page limiter failed:", String((e && e.message) || e).slice(0, 200));
    return null; // fail open
  }
  return ok ? null : tooManyRequests(retryAfter);
}
