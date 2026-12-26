#!/usr/bin/env python3
"""fix-unit-page-hrefs (standing fixer; hook c424, lane UNITPATH, 2026-10-20 by date).

WHY. The Janitor, chat 2026-10-20: "Also saw units listed as characters ie
https://ewmuseum.org/characters/the-unnamed-stable-ufw-ultra-2000" and "clean up the second + ensure we structurally
prevent that from happening in the future". Every one of the museum's 4,098 unit pages was generated under
characters/<id>.html with the breadcrumb "Museum / Characters". Hook c424 moved them: scripts/cross-reference.mjs now
renders a unit at units/<id>.html (crumb "Museum / Units") and a character at characters/<id>.html, links every unit at
/units/<id>.html, and removes a unit's old characters/ page itself. This fixer carries the move into the pages the
generator does not write: wing pages, roleplays, news, archived documents, essays, figure and memorial pages -- any
served page whose hand-authored or earlier-baked link still points at /characters/<unit-id>.html.

WHAT IT TOUCHES: REFERENCES ONLY (the 2026-09-27 rule: a bare-word pattern once rewrote ~93 served pages' prose). The one
shape rewritten is an href ATTRIBUTE's value:
    href="/characters/<id>.html..."   href='/characters/<id>'   href="https://ewmuseum.org/characters/<id>#..."
where <id> is a CURRENT UNIT id (data/shards/*/units.json) -- the path segment becomes /units/, everything else in the
attribute (the host, ".html" or not, a #fragment or ?query) and every other byte of the page is left as it was. A
character id is never touched (the id sets are disjoint; registry-validate keeps them so). Visible text, data-entity
attributes, prose and every non-href attribute are never read for rewriting. The precedent for touching a museum-
inserted href inside a verbatim artifact is THE FRONT-ENTRANCE RENAME (/wrestlers/ -> /characters/ in ~1,200 served
artifacts, under the verbatim rule's chrome/wrapping carve-out): a link the museum put there is presentation.

WHICH FILES: every *.html file of the museum tree that `git grep` (tracked and untracked, ignored files excluded)
finds carrying "/characters/<unit-id>" -- a fixed-string prefilter, so the preflight reads only candidate pages, never
the whole 2 GB tree in Python. Outside a git work tree it falls back to a walk. characters/ and units/ are generated
(the gate's refresh:links rewrites them) and are skipped. Honours MUSEUM_ROOT. Idempotent: a second run finds nothing.
Prints one summary line: files and hrefs rewritten, by kind of page (the top directory, or promotions/<sub>).
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); from gate_detect import live_running as _live_running
import collections, glob, json, os, re, subprocess, sys, tempfile

TAG = "fix-unit-page-hrefs"
M = _ROOT
SKIP_TOP = {"characters", "units", ".git", ".claude", "node_modules", "functions", "bot"}

if _live_running("^(sh -c )?node scripts/(privacy-check|cross-reference|validate|registry-validate|build-data)", M):
    print(f"{TAG}: gate/render running -- skipped"); sys.exit(0)


def unit_ids():
    ids = set()
    for f in glob.glob(f"{M}/data/shards/*/units.json"):
        try:
            rows = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            print(f"{TAG}: could not read {os.path.relpath(f, M)}; nothing rewritten"); sys.exit(1)
        ids.update(r.get("id") for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str) and r.get("id"))
    return ids


def grep_ids(ids):
    """Files carrying /characters/<unit-id>: git grep -F over tracked + untracked *.html; None outside a work tree."""
    fd, pat = tempfile.mkstemp(prefix="c424-unit-ids-", suffix=".txt")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("".join(f"/characters/{i}\n" for i in sorted(ids)))
        r = subprocess.run(["git", "-C", M, "-c", "core.quotePath=false", "grep", "-l", "-z", "-F", "--untracked",
                            "-f", pat, "--", "*.html"], capture_output=True)
        if r.returncode in (0, 1) and not r.stderr.strip():
            return [p for p in r.stdout.decode("utf-8", "replace").split("\0") if p]
    finally:
        try: os.remove(pat)
        except OSError: pass
    return None


def walk_all():
    out = []
    for d, dirs, files in os.walk(M):
        rel = os.path.relpath(d, M)
        if rel == ".":
            dirs[:] = [x for x in dirs if x not in SKIP_TOP]
        out.extend(os.path.relpath(os.path.join(d, f), M) for f in files if f.endswith(".html"))
    return out


# --- UNIT-HREF SCOPE (hook c759, lane GATESPLIT2) ---
# THE EXACT NARROWING (the pass-2 note's item 5; this fixer took 233/400 s a cycle, nearly all of it one git grep of
# 5191 patterns over every page of the tree).  A page can only NEED this rewrite if its own bytes changed since the
# last completed run, or if the unit-id SET grew (a new id makes an href on an untouched page rewritable for the
# first time).  So the stamp below carries the previous run's id set and the commit it ran at, and:
#   stamp missing/unreadable/another root/a commit this repo does not have -> the full grep, as before
#   any id removed or renamed                                             -> the full grep, as before
#   ids added    -> the whole tree is grepped for the NEW ids only, plus every changed page for the whole set
#   ids unchanged-> the changed pages only
# "changed" = git diff <stamp commit>..HEAD UNION git status -uall, so a file committed between two runs cannot slip
# through; a rename or any status line this does not understand is a full run.  Nothing about WHICH href is rewritten
# changes: the candidates are only ever a superset of the pages that can carry one.
STAMP = os.environ.get("UNIT_HREF_STAMP") or os.path.join(
    os.environ.get("WORKSHOP_ROOT") or os.path.join(os.path.dirname(M), "archive"),
    "ops-scratch", "fix-unit-page-hrefs.stamp")


def git_out(*args):
    """stdout of `git -C M <args>`, or None if git failed or said anything on stderr."""
    try:
        r = subprocess.run(["git", "-C", M, "-c", "core.quotePath=false", *args], capture_output=True)
    except OSError:
        return None
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8", "replace")


def read_stamp():
    """{'root':..,'head':..,'ids':set,'pending':set} or None.  `pending` (hook c787) is the ids whose
    whole-tree grep a CYCLE run deferred to the next full run; a stamp written before c787 has none."""
    try:
        with open(STAMP, encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError):
        return None
    head = root = None
    ids = set()
    pending = set()
    body = None
    seen_ids = False
    for line in text.split("\n"):
        if line == "ids:":
            body = ids; seen_ids = True; continue
        if line == "pending:":
            body = pending; continue
        if body is not None:
            if line:
                body.add(line)
            continue
        if line.startswith("head="):
            head = line[5:].strip()
        elif line.startswith("root="):
            root = line[5:].strip()
    if not head or not root or not seen_ids:
        return None
    return {"root": root, "head": head, "ids": ids, "pending": pending}


def write_stamp(ids, head, pending=()):
    try:
        os.makedirs(os.path.dirname(STAMP), exist_ok=True)
        tmp = STAMP + ".c759.new"
        pending = sorted(set(pending))
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(f"# {TAG} scope stamp (hook c759): the id set and the commit of the last COMPLETED run.\n")
            fh.write(f"# pending: (hook c787) unit ids added on a cycle run that had no page at the stamp commit;\n"
                     f"# the whole-tree grep for them is owed to the next FULL run.\n")
            fh.write(f"root={os.path.realpath(M)}\nhead={head}\ncount={len(ids)}\n")
            fh.write("pending:\n" + "".join(f"{i}\n" for i in pending))
            fh.write(f"ids:\n")
            fh.write("".join(f"{i}\n" for i in sorted(ids)))
        os.replace(tmp, STAMP)
    except OSError as e:
        print(f"{TAG}: could not write the scope stamp {STAMP} ({e}); the next run greps the whole tree")


def changed_pages(since):
    """Repo-relative *.html changed since <since> and uncommitted right now, or None on anything not understood."""
    out = set()
    diff = git_out("diff", "--name-only", f"{since}..HEAD")
    if diff is None:
        return None
    out.update(p for p in diff.split("\n") if p.endswith(".html"))
    st = git_out("status", "--porcelain=1", "-uall")
    if st is None:
        return None
    for line in st.split("\n"):
        if not line:
            continue
        xy, path = line[:2], line[3:]
        if len(line) < 4 or xy[0] in "RC" or xy[1] in "RC" or "->" in path:
            return None            # a rename or a copy: the full grep
        if xy[0] == "D" or xy[1] == "D":
            continue               # a deleted page needs no rewrite
        if xy not in ("??", "!!") and not set(xy) <= set("AMT "):
            return None            # a state this scoping does not cover
        if xy == "!!":
            continue
        if path.endswith(".html"):
            out.add(path)
    return {p for p in out if os.path.isfile(os.path.join(M, p))}


def full_scan(ids):
    """The fixer's own whole-tree candidate set, unchanged: the git grep, or the walk outside a work tree."""
    got = grep_ids(ids)
    return got if got is not None else walk_all()


# --- NEW IDS: THE WHOLE-TREE GREP IS THE WEEKLY TIER'S (hook c787, lane PREFLIGHTINC1, 2026-11-18) ---
# c759 above greps the WHOLE TREE whenever the unit-id set grew, which is most windows: 225 s median, 305 s peak of a
# cycle's preflight, nearly all of it that one git grep over 2 GB.  What a new id can actually reach is narrower:
#   * a page CHANGED since the stamp is already a candidate, whatever the id (c759's `changed` set, unchanged here);
#   * a page UNCHANGED since the stamp can only carry "/characters/<new id>" if that address existed when the page was
#     written -- i.e. if characters/<id>.html is in the stamp's own commit.  `git cat-file -e <stamp head>:characters/
#     <id>.html` answers that per id in milliseconds, and those ids (a unit re-minted from a character id) still take
#     the whole-tree grep on the spot, every cycle.
#   * what is left is an id that never had a page at that commit, so a reference to it on an untouched page was
#     ALREADY a broken link before this fixer could rewrite it (the gate's own internal-link check is what finds that,
#     and it is not this fixer's rule).  Those ids are carried in the stamp as `pending` and grepped over the whole
#     tree by the next FULL run -- GAVELS 2026-11-17, "EVERY CYCLE CHECKS WHAT CHANGED; THE WHOLE SITE ONCE A WEEK".
# A FULL run (TIER_MODE=full -- the default when nothing sets it -- FIXERS_MODE=full or UNIT_HREF_SCOPE=off) greps the
# whole tree for every id added since the stamp AND every id a cycle run deferred, so `pending` is emptied by it; c759's
# own escalations (no stamp, another root, an id removed, a git state it does not cover) are untouched and still mean
# the whole-tree grep for the whole id set, which also clears `pending`.  Nothing about WHICH href is rewritten moves:
# the candidate list is still only ever a superset of the pages that can carry one.
C787_FULL = (os.environ.get("TIER_MODE", "full") != "cycle"
             or os.environ.get("FIXERS_MODE", "") == "full"
             or os.environ.get("UNIT_HREF_SCOPE", "") == "off")
C787_PENDING = set()        # what this run owes the next full run; read by main() for the stamp


def c787_had_page(head, i):
    """True when characters/<i>.html existed at commit <head> (so an untouched page could link it)."""
    return git_out("cat-file", "-e", f"{head}:characters/{i}.html") is not None


def candidates(ids):
    """The pages that could carry a /characters/<unit-id> href, and the reason, as (list, reason)."""
    global C787_PENDING
    C787_PENDING = set()
    head = (git_out("rev-parse", "HEAD") or "").strip()
    if not head:
        return full_scan(ids), "no git HEAD"
    st = read_stamp()
    if st is None:
        return full_scan(ids), f"no usable stamp at {STAMP}"
    if st["root"] != os.path.realpath(M):
        return full_scan(ids), "the stamp was written for another museum root"
    if (git_out("cat-file", "-e", st["head"] + "^{commit}") is None):
        return full_scan(ids), "the stamp names a commit this repo does not have"
    gone = st["ids"] - ids
    if gone:
        return full_scan(ids), f"{len(gone)} unit id(s) removed or renamed since the stamp"
    changed = changed_pages(st["head"])
    if changed is None:
        return full_scan(ids), "git reported a state this scoping does not cover"
    new = (ids - st["ids"]) | (st.get("pending") or set()) & ids
    out = set(changed)
    reason = f"{len(changed)} changed page(s)"
    if new:
        # hook c787: on a cycle run only the ids that HAD a page at the stamp commit are grepped tree-wide now.
        now = new if C787_FULL else {i for i in sorted(new) if c787_had_page(st["head"], i)}
        if not C787_FULL:
            C787_PENDING = new - now
        if now:
            hits = grep_ids(now)
            if hits is None:
                return full_scan(ids), "the new-id grep failed"
            out.update(hits)
            reason += f" + the whole tree for {len(now)} new unit id(s) ({len(hits)} hit)"
        if C787_PENDING:
            reason += (f" + {len(C787_PENDING)} new unit id(s) with no page at the stamp commit, "
                       f"owed to the next full run (hook c787)")
    return sorted(out), reason
# --- end unit-href scope (c759) ---


HREF = re.compile(r"""(\bhref\s*=\s*["'])((?:https?://(?:www\.)?ewmuseum\.org)?)/characters/([A-Za-z0-9-]+)(?=(?:\.html)?(?:[#?"']))""")


def kind_of(rel):
    p = rel.split("/")
    if len(p) == 1: return "top-level pages"
    if p[0] == "promotions":
        return "promotions/" + (p[2] if len(p) > 3 else "wing index")
    return p[0]


def main():
    ids = unit_ids()
    if not ids:
        print(f"{TAG}: no unit ids read; nothing to do"); return 0
    files = hrefs = 0
    by_kind = collections.Counter()
    head0 = (git_out("rev-parse", "HEAD") or "").strip()   # hook c759: read BEFORE the pass, stamped after it
    cands, why = candidates(ids)
    print(f"{TAG}: {len(cands)} candidate page(s) — {why} (hook c759)")
    for rel in cands:
        if rel.split("/", 1)[0] in SKIP_TOP: continue
        p = os.path.join(M, rel)
        try:
            with open(p, encoding="utf-8", newline="") as fh: text = fh.read()
        except (OSError, UnicodeDecodeError):
            continue
        n = 0
        def sub(m):
            nonlocal n
            if m.group(3) not in ids: return m.group(0)
            n += 1
            return f"{m.group(1)}{m.group(2)}/units/{m.group(3)}"
        new = HREF.sub(sub, text)
        if n and new != text:
            tmp = p + ".c424.new"
            with open(tmp, "w", encoding="utf-8", newline="") as fh: fh.write(new)
            st = os.stat(p); os.chmod(tmp, st.st_mode & 0o7777); os.replace(tmp, p)
            files += 1; hrefs += n; by_kind[kind_of(rel)] += n
    detail = ", ".join(f"{k} {v}" for k, v in sorted(by_kind.items(), key=lambda kv: (-kv[1], kv[0])))
    print(f"{TAG}: {hrefs} unit href(s) /characters/ -> /units/ in {files} page(s)" + (f" [{detail}]" if detail else ""))
    # hook c759: the stamp is written only HERE, at the end of a run that completed, and records the commit the run
    # read.  A run that dies anywhere above leaves the old stamp (or none), and the next run greps the whole tree.
    if head0:
        write_stamp(ids, head0, C787_PENDING)
    return 0


if __name__ == "__main__":
    sys.exit(main())
