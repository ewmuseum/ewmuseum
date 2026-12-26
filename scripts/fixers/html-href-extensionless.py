#!/usr/bin/env python3
"""Standing preflight fixer (hook c465, lane BODYHREF, 2026-10-22; board card internal-links-html-308): every
internal link on a served page carries the address the site actually SERVES.

WHY. worker/index.mjs resolvePath answers "/x.html" with a 308 to "/x" and "/x/index.html" with a 308 to "/x/", so a
link written with ".html" spends one redirect per crawl. Cloudflare, the 23 h to 2026-10-21 18:53: Googlebot 7,603
requests served 200 and 5,338 answered 308. Hook c435 moved the chrome's own links (2,138,288 hrefs) and c465 moves
every WRITER of a page's body; this fixer carries the same move into the pages no generator rewrites (a wing index, a
roleplay, a news page, an archived document, an essay) and keeps them there -- the same division of labour, and the
same reference-only rule, as fix-unit-page-hrefs.py (hook c424).

REFERENCES ONLY. It rewrites the VALUE of an href attribute inside an <a>, <link> or <area> tag and nothing else: not
one word of any page's text, no other attribute, no tag. (A bare-word regex over served prose once rewrote ~93 pages'
words; a fixer touches references.) Measured on the tree at b72bf3b3d45: all 1,605,471 root-relative ".html" hrefs
sit inside one of those three tags, none outside. The rule is the same one scripts/stamp-chrome.mjs applies on the
writing side (pageHrefsExtensionless over chromeHrefsExtensionless, hooks c465/c435); the hook's own fixtures run
both over the same inputs and compare them byte for byte.

WHAT IT WILL NOT TOUCH: an href that is not root-relative (a scheme, "//", a bare fragment or query, a relative path
-- 0 in the tree today); an href whose target .html file does not exist (0 today: a moved page's old address is the
forwards' business, and _redirects already answers the extensionless form); an href whose extensionless form would
collide with a real object of that exact name, which the Worker serves first (resolvePath step 4b); a page under
scripts/, js/, data/, docs/, templates/, functions/, worker/, bot/ or tests/ -- not served pages, and
templates/chrome.html is hook c435's own; and the prerendered rows inside data/*-index.json, which the search
instruments render client-side -- those are not pages and are left for their own card.

Honours MUSEUM_ROOT. Idempotent: a second run finds nothing. Prints one summary line: hrefs rewritten by class
(a page -> no extension, a directory index -> a trailing slash, the root index -> /) and by kind of page.
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); from gate_detect import live_running as _live_running
import collections, os, re, subprocess, sys

TAG = "html-href-extensionless"
M = _ROOT
SKIP_TOP = {".git", ".claude", "node_modules", "scripts", "js", "data", "docs", "templates", "functions",
            "worker", "bot", "tests"}

# an <a>/<link>/<area> tag, and the href attribute inside one
TAG_RE = re.compile(r"<(?:a|link|area)\b[^>]*>", re.I | re.S)
HREF_RE = re.compile(r"""(\bhref\s*=\s*)(["'])(/(?!/)[^"'?#]*?\.html)((?:[?#][^"']*)?)\2""")

CLASS = {"page": "a page -> no extension", "dir": "a directory index -> a trailing slash",
         "root": "the root index -> /"}


def served_files():
    """Every path in the served tree, so a rewrite is only ever made to an address that is really there."""
    out = set()
    for d, dirs, files in os.walk(M):
        if os.path.relpath(d, M) == ".":
            dirs[:] = [x for x in dirs if x not in SKIP_TOP]
        for f in files:
            out.add(os.path.relpath(os.path.join(d, f), M))
    return out


def candidates():
    """Pages carrying a root-relative ".html" href: git grep over tracked + untracked *.html, else a walk."""
    r = subprocess.run(["git", "-C", M, "-c", "core.quotePath=false", "grep", "-l", "-z", "-E", "--untracked",
                        "-e", r'href="/[^"]*\.html', "-e", r"href='/[^']*\.html", "--", "*.html"],
                       capture_output=True)
    if r.returncode in (0, 1) and not r.stderr.strip():
        return [p for p in r.stdout.decode("utf-8", "replace").split("\0") if p]
    out = []
    for d, dirs, files in os.walk(M):
        if os.path.relpath(d, M) == ".":
            dirs[:] = [x for x in dirs if x not in SKIP_TOP]
        out.extend(os.path.relpath(os.path.join(d, f), M) for f in files if f.endswith(".html"))
    return out


def kind_of(rel):
    p = rel.split("/")
    if len(p) == 1: return "top-level pages"
    if p[0] == "promotions":
        return "promotions/" + (p[2] if len(p) > 3 else "wing index")
    return p[0]


def served_form(path, files):
    """(the address the Worker answers 200 for `path`, its class), or None to leave the href exactly as it is."""
    if path[1:] not in files:
        return None                                  # the target is not there: not this fixer's business
    if path == "/index.html":
        return "/", "root"
    if path.endswith("/index.html"):
        return path[:-len("index.html")], "dir"
    bare = path[:-len(".html")]
    if bare[1:] in files:
        return None                                  # an object of that exact name is served first (resolvePath 4b)
    return bare, "page"


def rewrite(text, files, by_class=None):
    """The whole rule, on one page's text: returns (new text, how many hrefs moved)."""
    n = 0

    def one_href(m):
        nonlocal n
        got = served_form(m.group(3), files)
        if not got:
            return m.group(0)
        new, cls = got
        n += 1
        if by_class is not None:
            by_class[CLASS[cls]] += 1
        return f"{m.group(1)}{m.group(2)}{new}{m.group(4)}{m.group(2)}"

    return TAG_RE.sub(lambda t: HREF_RE.sub(one_href, t.group(0)), text), n


def main():
    if _live_running("^(sh -c )?node scripts/(privacy-check|cross-reference|validate|registry-validate|build-data|stamp-chrome)", M):
        print(f"{TAG}: gate/render running -- skipped")
        return 0
    files = served_files()
    pages = hrefs = 0
    by_class = collections.Counter()
    by_kind = collections.Counter()
    for rel in candidates():
        if rel.split("/", 1)[0] in SKIP_TOP: continue
        p = os.path.join(M, rel)
        try:
            with open(p, encoding="utf-8", newline="") as fh: text = fh.read()
        except (OSError, UnicodeDecodeError):
            continue
        new_text, n = rewrite(text, files, by_class)
        if n and new_text != text:
            tmp = p + ".c465.new"
            with open(tmp, "w", encoding="utf-8", newline="") as fh: fh.write(new_text)
            st = os.stat(p); os.chmod(tmp, st.st_mode & 0o7777); os.replace(tmp, p)
            pages += 1; hrefs += n; by_kind[kind_of(rel)] += n
    cls = "; ".join(f"{k} {v}" for k, v in sorted(by_class.items(), key=lambda kv: (-kv[1], kv[0])))
    kinds = ", ".join(f"{k} {v}" for k, v in sorted(by_kind.items(), key=lambda kv: (-kv[1], kv[0]))[:12])
    print(f"{TAG}: {hrefs} internal href(s) moved to the served address on {pages} page(s)"
          + (f" [{cls}]" if cls else "") + (f" [{kinds}]" if kinds else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
