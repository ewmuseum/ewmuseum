// THE FRONT-DOOR WALK, one copy (hook c617, 2026-11-09; the Janitor's D885 and D887). Moved line for line out of
// scripts/validate.mjs's REACHABILITY block (the orphan audit made permanent, 2026-08-22), which now calls it unchanged,
// so the gate's check and cross-reference.mjs's holdings register read ONE walk: the register lists only the served
// files this walk does not reach once the holdings pages themselves are set aside (D885: "lists only the served files no
// show row, RP listing or other page reaches").
import { readFileSync, readdirSync, statSync } from "node:fs";
import { resolve, relative } from "node:path";

// Every served .html page under ROOT, as ROOT-relative paths (the same skip list the gate has always used).
export function collectServedPages(ROOT) {
  const allPages = new Set();
  (function collect(dir) {
    for (const name of readdirSync(dir)) {
      if (name === ".git" || name === ".claude" || name === "bot" || name === "node_modules" || name === "functions" || name === "scripts" || name === "js" || name === "docs" || name === "templates" || name === "data") continue;
      const p = resolve(dir, name);
      if (statSync(p).isDirectory()) collect(p);
      else if (name.endsWith(".html")) allPages.add(relative(ROOT, p));
    }
  })(ROOT);
  return allPages;
}

// hook c464 (lane BODYHREF, 2026-10-22; board card internal-links-html-308): THE SERVED ORDER. This crawl
// decides which file an internal link reaches, and an extensionless link is how the site is linked now
// (hook c435 moved the chrome, c465 the body links). The old rule dropped the trailing slash and then tried the
// DIRECTORY first, which is the opposite of what the Worker does (worker/index.mjs resolvePath: an exact object,
// then "<p>.html", then "<p>/index.html" via a 308 to "<p>/"; and "<p>/" is the directory index, falling back to
// "<p>.html"). Two stems in this tree exist as both -- rps.html + rps/index.html and shows.html + shows/index.html,
// four different pages, all four linked -- so the old order resolved "/rps" to the by-year index and would have
// called rps.html and shows.html unreachable (a gate error) the moment their inbound links stopped saying ".html".
export function makeNormalize(allPages) {
  return (h) => {
    let p = h.replace(/^\//, "");
    if (p === "" || p === "/") return "index.html";
    if (p.endsWith("/")) {
      if (allPages.has(p + "index.html")) return p + "index.html";
      const stem = p.slice(0, -1) + ".html";
      return allPages.has(stem) ? stem : p + "index.html";
    }
    if (p.endsWith(".html")) return p;
    if (allPages.has(p + ".html")) return p + ".html";
    return allPages.has(p + "/index.html") ? p + "/index.html" : p + ".html";
  };
}

// The pages reachable from the front door (index.html) by following internal links. `skip(page)`, when given, sets
// pages aside: they are neither reached nor followed (cross-reference.mjs passes the holdings pages; the gate passes
// nothing, so its walk is exactly the one it always ran).
export function reachFromFrontDoor(ROOT, allPages, { skip = null } = {}) {
  const hrefRe = /href="(\/[^"#?]*)/g;
  const normalize = makeNormalize(allPages);
  const seen = new Set(["index.html"]);
  const queue = ["index.html"];
  while (queue.length) {
    const cur = queue.pop();
    let text;
    try { text = readFileSync(resolve(ROOT, cur), "utf8"); } catch { continue; }
    for (const m of text.matchAll(hrefRe)) {
      const n = normalize(m[1]);
      if (allPages.has(n) && !seen.has(n) && !(skip && skip(n))) { seen.add(n); queue.push(n); }
    }
  }
  return seen;
}
