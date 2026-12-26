#!/usr/bin/env python3
"""Standing fixer (hook c389, 2026-10-17; the Janitor's D667, desk send 2026-10-17 14:49Z: "forward old addresses from now
on (we build the forward)"). THE MUSEUM FORWARDS ITS MOVED PAGES.

CURATION v64 (restated in v70) let a moved page move with no trace -- "no redirects, no stubs" -- because the site sat
behind the invite gate and no outside link could exist. The gate came down 2026-10-12 12:00 PDT and ewmuseum.org is
public. From that moment an old address is an address somebody may hold, so it forwards to the new one.

WHERE THE MOVES COME FROM: git, not a ledger anybody has to remember to write. One whole-tree rename diff,
`git diff -M --diff-filter=R --name-status <GATE_OPEN> HEAD -- '*.html'`, from the last commit before the gate opened
(BASE below) to HEAD. That is deliberately not `git log --diff-filter=R`:
  - a whole-tree diff finds a move an applier made as a delete in one commit and an add in the next (the per-commit log
    finds 93 such renames since the opening; the whole-tree diff finds 183), and
  - a chain A -> B -> C collapses to one rule A -> C, with no stale middle rule, because the diff is recomputed from the
    one fixed base on every run. The forwards block is therefore a pure function of (BASE, HEAD): it never accretes.
A page MOVED BY ANY MEANS -- hook, applier, wave, hand -- is picked up with no step for anyone to forget.

WHAT IT REFUSES TO FORWARD (each line is law, none is invented here):
  1. CURATION v123 {#no-forward-rename}, THE ONE EXCEPTION D667 KEEPS. A file name that spells a withheld real name or a
     takedown subject's old name is renamed with NO forward: the old address would re-publish the name. Two independent
     guards, either of which is enough to refuse:
       a. the privacy lookup by import (the workshop's tools/coordinator-2026-09-03/privacy-lookup.py, never a print of a term):
          a path is refused when lib_hit() (a takedown library) matches it, or when an ACTIVE, gate-enforced DENY
          ledger row matches it AND applies to the page (amended by D776, 2026-10-28; see HOOK c527 below). Both are
          tested on the path AS WRITTEN and on its DE-SLUGGED form (hyphens and underscores to spaces), because a ledger
          term is word-bounded on whitespace and "a-b-c" would otherwise clear a guard that "a b c" fails. Old side
          and new side both. A ledger row that is an allow, retired or otherwise inert, or a deny scoped to another
          page or wing, no longer blocks a forward.
       b. the id-rename record (the workshop's desk/retired-ids.tsv): an old path whose stem is a retired id whose reason names
          #no-forward-rename or a takedown is refused outright.
     A refused path is COUNTED, never printed, and never written to _redirects.
  2. GENERATED PAGINATION. characters/a-z/ shard file names are the alphabetical RANGE they cover, not a page identity;
     they are re-cut whenever the character count moves, and git's rename detection pairs them by similarity. A forward
     from one range name to another is a guess, and the churn would eat the platform's rule budget. Excluded (EXCLUDE).
  3. A dead end: an old path that still exists in HEAD (not a move at all), or a new path that does not.

HOW IT REACHES THE WIRE: this fixer writes museum/_redirects, the Cloudflare standard control file, between its
`# forwards:start` / `# forwards:end` markers and nowhere else; every hand-written line in that file is left alone.
`_redirects` is a hosting control file, not museum content (scripts/r2-sync.mjs PAGES_CONTROL_FILES keeps it out of the
bucket), so the serving Worker cannot read it at request time; scripts/build-worker-redirects.mjs bakes it into
worker/redirects.json at build time, exactly as scripts/build-worker-headers.mjs bakes _headers, and r2-sync refuses a
deploy whose bake is stale. Nothing here deploys, commits or publishes.

HOOK c424 (lane UNITPATH, 2026-10-20), three changes for a move of 4,098 pages (every unit page, characters/<id>.html
-> units/<id>.html):
  - THE WORKING TREE, NOT HEAD. v142(a): "the forward is part of the move, not a courtesy that follows it a window
    later". Diffing to HEAD forwarded a move only at the preflight AFTER the window that committed it, so for that one
    window the old address answered 404. The diffs now run to the working tree's *.html: a temporary index
    (a copy of the live index, so unchanged files are not re-hashed) takes `git add -A -- '*.html'` and is diffed
    --cached against BASE and against HEAD. The live index, HEAD and the refs are never touched; the temporary index is removed. On any
    git failure it falls back to BASE..HEAD, as before. Once the window commits, the working tree IS HEAD for every
    committed page, so the block is the same pure function of (BASE, the tree) it always was.
  - PAGES BORN AFTER THE OPENING. The whole-tree diff from BASE sees a page created after the opening and later moved
    as a plain add (no old side at BASE), so it never forwarded one: 127 of the 4,098 unit pages. The committed renames
    since BASE (git log -M, in order) are read as well, and chains collapse to their last address.
  - THE RENAME LIMIT. git gives up inexact rename detection past diff.renameLimit (1,000 by default) and then reports
    NO inexact rename at all, which would have dropped every forward, old ones included. The diff passes -l RENAME_LIMIT.
  - THE BUDGET. MAX_RULES was Cloudflare Pages' 2,000-static-rule budget. Pages cannot serve this tree at all (its
    20,000-file deploy ceiling, docs/OPERATIONS.md; the tree has well over 100,000 files), and the Worker that does
    serve it reads the baked map with one hash lookup per 404, whatever its size. The cap is now the Worker's own
    sanity bound, 20,000.

HOOK c524 (lane FWDSTEM, 2026-10-28; the Janitor: "404s seem to imply broken links we need to fix"). Three more records
of a move, each read only for an old page that is GONE from the tree (it was at BASE, or was added since -- as a new
file or as a rename's target -- and later deleted) and that no rename above already places. Every rule they add passes the same guards as any other (WHAT IT
REFUSES, 1a and 1b, unchanged), and the block stays a pure function of (BASE, the tree):
  - THE SAME FILE NAME, ELSEWHERE. A page whose file name now lives in exactly one other directory under characters/,
    units/ or promotions/, where that file was born after BASE, moved there: git paired neither the delete with the add
    (a page refiled across commits that grew or changed past the similarity threshold), but the name is the identity.
    Refused as a guess when the name has two homes, when two gone pages share it, or when the home already stood at
    BASE (a page deleted beside its twin is not a move).
  - AN ID MERGED INTO ANOTHER. A gone characters/<id> or units/<id> page whose id data/aliases.json carries forward
    (#slugs-are-identifiers: aliases.json is an id's only escape hatch) forwards to the alias target's live page.
  - A RENAME THAT LED NOWHERE. A chain whose last address is itself gone is resolved by the two records above; a chain
    still ending nowhere is a dead end, as before.
  - A GONE PAGINATION NAME (rule 2 stands: no forward from one range name to another) forwards to the A-Z register's
    landing, characters/a-z/index.html, one exact rule per gone range name, never a splat.

HOOK c527 (lane FWDGUARD, 2026-10-28; the Janitor's D776, desk send 2026-10-28T19:42Z: "narrow the guard
(recommended)"). Guard 1a matched EVERY ledger row whatever its status or scope (privacy-lookup's term_in()), so a
same-name move (characters/X -> units/X) was refused when X's name sat in an allow row, a retired row, or a deny scoped to
some other page: 271 privacy refusals at HEAD 5fa738805c2, 235 of them same-name moves with no in-scope active deny.
Guard 1a now refuses only when
  (i)  a ledger row the gate ENFORCES AS A DENY (privacy-lookup's Row.denies: the status base word is deny,
       already-denied or applied, read exactly as scripts/privacy-check.mjs reads it, hook c346) matches the path AND
       APPLIES TO THE PAGE: the row has no scope (a global deny reaches every file), or one of its scope parts, read
       through the gate's own alias rule (scopeParts in privacy-check.mjs / _c426_scope_alias in land-check.py:
       characters/<rest> also names units/<rest> except the a-z register; promotions/<wing>/rp/<rest> also names
       promotions/<wing>/archive/<rest>), is a prefix of the old page, the new page, or a file the forward is written
       into (_redirects, worker/redirects.json); or
  (ii) a takedown library matches (lib_hit, unchanged).
Guard 1b (the id retired for privacy or a takedown) is unchanged. Two readings fail closed on purpose: a scoped allow
does NOT lift an in-scope deny here (the forward line lives in _redirects and its bake, which no page's allow covers),
and the gate's memorial exemption is not applied (a deny row on a memorial subject's name still refuses). Every ledger
pending fragment is read (privacy-lookup's ledger()), as the landing checker does. No term, row or refused path is printed.

HOOK c528 (lane WDFANDOM1, 2026-10-28; GAVELS D775, "withdraw all three wings now": the three wings served wholly
from a fed's own Fandom wiki are withdrawn "with retired ids and forwards to each wing's placard, which stays as a
link to the fed's Fandom wiki"). A withdrawal is not a move, so nothing above forwards it; D775 orders the forward.
Read only from an APPLIED wave under the workshop's fwrestling-census waves folder: every row of its
delta/data/pages-withdraw.json whose reason opens with a forwarding ruling (C528_RULINGS: D775) forwards its page to
the wing's placard, promotions/<wing>/index.html; when those rows name ONE wing, the entity pages
(characters/, units/, titles/, awards/<id>.html) of every id the same wave's <kind>-retire.json retires under the
same ruling forward there too. Only a GONE page (at BASE or born since, not in the tree) whose placard is in the
tree is forwarded; a withdrawn page wins over a same-file-name home, and a rename whose last address was withdrawn
forwards to the placard. Every rule passes guard 1a (as hook c527 narrowed it) and 1b unchanged. Any other withdrawal
(a privacy withdrawal, a flame) still forwards nowhere.

HOOK c622 (lane C622HOOK1, 2026-11-10; GAVELS 2026-11-09 FORWARDS FOLLOW THE CLEANUP (D885/D886/D887, under D667), the
Janitor: "With redirects to the actual RPs and shows once the duplicates are gone right": "every address the holdings,
fold and row-fix work retires forwards (301) to the actual show or RP page"). The bake (scripts/build-worker-redirects.mjs)
refuses a second rule for one source and a rule whose target forwards on. A rule written OUTSIDE this fixer's markers (a
hand line, or a hook's own block such as hook c617's holdings forwards) can meet a rule this fixer derives from git, and
at the first preflight after c617 it does: 16 old holdings-other-N addresses this fixer forwards to holdings-news-N pages
that c617 retires and forwards itself (the pages are still in the tree until the gate's refresh:links). Two rules, read
from the rules OUTSIDE the markers only (never from this block):
  (ii) HELD: a derived rule whose OLD address is already a source outside the block is not written; the outside rule
       wins. Counted, never printed by address.
  (i)  COLLAPSED: a derived rule A -> X whose X is a source outside the block (X -> T) is written A -> T, one hop, with
       T as the outside rule writes it, whether X is still in the tree or gone (a dead end through a forwarded X is
       resolved to T, not dropped). T is read as a page of the tree (exact, <p>.html, <p>/index.html; a query or a
       fragment ignored); a T that names no page of the tree is a dead end, as any other. Every test below the hold
       (a live move, guards 1a and 1b) applies to (A, T) exactly as to any rule.
Both are no-ops while no outside rule shares a source with this block or is the target of one of its rules (the tree at
museum HEAD 1ec3ffe5028: block and summary byte-identical before and after). The block stays a pure function of (BASE,
the tree, the rules outside the markers). When either count is not zero, one more line after the summary gives both.

HOOK c628 (lane C628HOOK1, 2026-11-11; GAVELS row 913 FORWARDS FOLLOW THE CLEANUP: "a page DELETED because its twin
already serves (a duplicate gone, not a move) is not a rename in git's eyes and is NOT caught by that fixer, so the wave
that removes it writes its forward explicitly ... The D667 exception stands: a file name spelling a withheld name gets no
forward"). The wave writes that forward as DATA: a row of its delta/data/pages-withdraw.json may carry "forward_to", the
survivor's page path ("/promotions/<wing>/archive/<file>.html"). Read from a wave under the workshop's fwrestling-census waves folder (the
folder hook c528 reads) whose APPLIED or pages-withdraw.json.APPLIED stamp stands, and only once the page is gone from
the tree, the row forwards its page to forward_to, one 301, whatever its reason; a rename whose last address is that page
follows it there. REFUSED as a fixer error (rc 1, nothing written; the wave and row are named, never an address): a
forward_to that is not a /<path>.html page path, names the withdrawn page itself, names a page an applied wave withdraws,
or names no page of the tree; a withdrawn address another rule already forwards (a rule outside the markers, so c622's
rule stands; another forward_to; or a derived rule to a live page, such as c528's placard); a forward_to that a rule
outside the markers forwards on. D667: every forward_to rule then passes guards 1a and 1b exactly as any rule does (the
old and the new address), so a file name spelling a withheld name gets no forward (counted, never printed).
scripts/fixers/apply-pages-withdraw.py --check (and so land-check's L-PAGESWITHDRAW) judges forward_to before the wave
lands. A no-op while no row carries forward_to (museum HEAD 5453967168c: block and summary byte-identical before and
after). When a forward_to rule is written, one more line after the summary counts them.

HOOK c678 (lane PAGEFWD1, 2026-11-16; card pagination-forwards-gap-1116; Google's Page indexing report listed
/characters/a-z/mmi-mmj/ and /rps/undated/6/ as 404 with no forward). Two gaps in the forwards for generated listing pages:
  - EVERY GONE RANGE NAME. Hook c524 read a page's birth as a plain add in the log or the LAST target a git rename
    gave its old name (the dict keyed by old name keeps one target). An A-Z shard born as the target of a rename and
    then renamed away again, after its old name had been renamed once before, was neither: 50 of the 425 range names that
    have been gone since the opening were left with no forward (mmi-mmj among them). Every rename target in the three
    records is now a page the museum once held, so each gone range name forwards to the A-Z landing, as c524 intended.
  - A GONE NUMBERED LISTING PAGE. A page of a generated listing, rps/<bucket>/N.html, whose bucket is still listed
    by rps/<bucket>/index.html, forwards to that index (one exact rule per gone page, never a splat) once the page is
    gone from the tree and no rename already places it. Every rule passes guards 1a and 1b as any other does. When one is
    written, one more line after the summary counts them.
The block stays a pure function of (BASE, the tree, the rules outside the markers); every rule written before is unchanged.

HOOK c755 (lane FWDMOVE1, 2026-11-17; card queue-first-machinery-1117; GAVELS 2026-11-17 CYCLE LENGTH, the Janitor:
"The length of the cycle needs to be reduced"). THE RENAME DETECTION RUNS OVER THE PATHS THAT CHANGED. This fixer was
the most expensive step of the preflight -- 259 min over 18 runs, peak 21.2 min, more than the gate's whole privacy
step -- and measurement (lane FWDMOVE1, museum HEAD 881d9007af0) put all of it in ONE command, the whole-tree diff
BASE -> the working tree: 411 s of a 497 s run, against 0.4 s for the same diff with --no-renames. The cost is not the
walk and not the index: it is git's inexact rename detection over 5,243 sources (pages at BASE, gone from the tree)
x 62,162 destinations (pages in the tree, not at BASE) -- a matrix that grows with every page the museum accessions,
recomputed from nothing on every preflight although the tree moves by a handful of pages between two of them.
Nothing above changes. What changes is how the three records are READ, through a manifest in the workshop
(SCRATCH_ROOT/forward-moved-manifest.json, the shape of the gate's own xref-manifest.json: schema, root, written, code):
  - WHAT AN IMMUTABLE COMMIT DECIDES IS REMEMBERED. The committed records -- the `log -M` renames and the
    `--diff-filter=A` births over BASE..HEAD, 48.5 s of every run -- cannot change for a commit that already stood:
    the manifest keeps them and only the commits SINCE its own HEAD are read, and none at all when HEAD has not
    moved, which is every red-handler re-run. Nothing git can still be asked cheaply is cached: the pages at BASE
    (0.1 s), the tree (0.1 s) and the HEAD-to-tree diff (0.6 s) are read whole on every run, and the detection needs
    the BASE blobs anyway.
  - THE DETECTION RUNS OVER THE SOURCES AND DESTINATIONS THAT CHANGED. A page can only have MOVED since the last pass
    if it was deleted or added, so the sources and destinations are compared with the manifest's. When neither set
    changed, the remembered pairing stands (the whole 411 s is not spent). When they did, git's own detection runs
    twice over two trees written for it -- the sources at their BASE blobs against the destinations born since plus
    every destination a remembered pair holds (so git itself re-settles the competition between them and drops a
    stale pair), and any source gone since against every destination -- and the candidates are assigned the way
    diffcore-rename assigns them: best score first, then destination, then source, each used once. The detection is
    git's, over the same kind of queue (disjoint path sets: every source a delete, every destination an add).
  - A WHOLE-TREE PASS, the one command hook c424 wrote, when the manifest is missing, unreadable, incomplete or was
    written for another museum root, another BASE, another git or another version of THIS FILE (its own md5), when
    HEAD is not a descendant of the manifest's or the history since it is not linear, and in any case once a WEEK
    (GAVELS 2026-11-17, the Janitor: a cycle checks only what changed, and the whole tree once a week). So a pairing
    this reading could in principle differ on -- a destination born since taking a source from a pair settled before
    it, cascading to a destination the restricted pass did not carry -- is corrected within the week.
  - A PAIRING CHOSEN AMONG TIED BEST SCORES IS NOT FORWARDED, in the whole-tree pass and in the restricted one
    alike (the coordinator, 2026-11-18, under GAVELS D954 A MOVED-PAGE FORWARD IS NEVER A SIMILARITY GUESS and its
    reason that a wrong 301 is worse than a 404). Measuring this reading found the law a gap: where several
    destinations score the SAME against one source, which one wins is decided by git's array order, so the answer
    moves when the pools move. On one scratch museum, deleting one unrelated page moved four of 7,587 rules -- four
    template-identical /figures/<name>-real pages -- in the WHOLE-TREE pass itself, the fixer as it stood
    disagreeing with ITSELF between two trees one deleted page apart. That choice was never a reading of the
    museum; it was a coin toss, and hook c671 already refuses the same kind of guess. So after the pairing is made,
    git is asked twice more over the same pools with the settled side taken out: a source whose best score is
    matched by a SECOND destination, or a destination whose best score is matched by a SECOND source, is refused
    and its old address 404s, counted on a line of its own. An EXACT rename (one blob at both ends, which leaves
    the pools before the inexact matrix is built) is never refused. The refusals are remembered with the pairing.
  - WHAT IS PROVED (the sitting of 2026-11-18, in this hook's PROOF): whole-tree against incremental, byte for byte
    in _redirects and in the summary, on an unchanged tree, a page RENAMED, a page DELETED, and a page renamed AND
    edited in the same step; every rule the tie guard removes, listed; and the deleted-page tree differing from the
    unchanged one in that page's own line alone. A manifest that cannot be written is not an error: the next run
    takes the whole tree.

HOOK c791 (lane FWDMOVE2, 2026-11-18; GAVELS 2026-11-17 CYCLE LENGTH + "EVERY CYCLE CHECKS WHAT CHANGED", the
Janitor 2026-11-18: "Most steps cost the size of the museum, not the size of the change"). THE PRIVACY GUARD IS
ASKED ABOUT THE PAIRS IT HAS NOT ALREADY CLEARED. With hook c755's reading installed, the rename detection is no
longer where the time goes. Measured on a scratch overlay of the live tree (lane FWDMOVE2, 2026-11-18, museum HEAD
a81ae7e0428, every git call and every phase timed): a 487 s run spends 64 s reading the records (31 s of it the
temporary index's own `git add -A`, 31 s the three restricted detections) and 422 s in ONE loop -- the privacy
guard, hook c527's reading, asked afresh about every one of the 8,238 pairs on every preflight, although the pairs
and the ledger it reads are the same ones it cleared an hour before. That cost is the size of the museum's whole
move record, not of the window.
WHAT IS REMEMBERED, AND ONLY THAT: the pairs the guard CLEARED. A workshop file of its own
(SCRATCH_ROOT/forward-moved-privacy.json; schema, written, digest, full, safe) holds the (old, new) pairs for which
unsafe() returned None, under a DIGEST of every byte the verdict depends on -- this file, privacy-lookup.py, the
redaction ledger, every pending ledger fragment by name, and every takedown library module -- read by their bytes,
never their contents (a takedown file is taken by its NAME, takedown-*, whatever its extension, so a library's own
overrides file counts as much as the library). A pair the guard REFUSED is not written anywhere, by address or by count: a refusal is
remembered by being absent, which is the same thing as new, so it is judged again. So the reading fails closed four
ways over: a pair not in the file is judged; a digest that differs by one byte of one ledger row voids every
remembered verdict and every pair is judged again that run; a file that is missing, unreadable, of another schema
or that cannot be written judges everything; and the whole set expires once a WEEK whatever the digest says
(C755_FULL_EVERY, the same bound the whole-tree pass keeps), so no verdict can stand longer than that without
being taken again from the ledger itself. Nothing about WHICH pairs the guard refuses, or how many, changes: the
summary's refusal counts are the same numbers, taken the same way, and a new deny row reaches every pair the moment
it is written. One more line after the summary counts the verdicts taken from the file when there are any.

HOOK c909 (lane CYCLEFAST1, 2026-11-22; the Janitor: "Never throttle, cap or hold the upstream stage. Speed up the
slow stage."). c791's remembered verdicts held in one preflight of ten (886-895): every landing moves the ledger digest,
so the loop asked every pair of every row again (mean 524 s). The guard now asks each string only the rows whose own
prefilter can pass (an index by key prefix and by the wrapped form's first run, built once), through the same matches()
and scope test, so the verdicts are the loop's. Kill switch: SCRATCH_ROOT/C909-OFF or C909_OFF=1. See privacy_guard().

Honours MUSEUM_ROOT and WORKSHOP_ROOT. Idempotent: a second run on an unchanged tree rewrites nothing. Prints ONE
summary line (counts only), plus a line per problem it could not fix.
"""
import glob
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

M = os.environ.get("MUSEUM_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = os.environ.get("WORKSHOP_ROOT") or os.path.join(os.path.dirname(os.path.abspath(M)), "archive")

# The last commit before the gate came down (2026-10-12 12:00 PDT; the first commit after it is 953a789, 12:49:55).
# Moves BEFORE this commit get no forward: the site was invite-only, so no outside address could have been linked.
BASE = "b9308fa04ca102888bd6c8594d0859b87a895d7e"
START, END = "# forwards:start", "# forwards:end"
EXCLUDE = ("characters/a-z/",)        # generated pagination; see WHAT IT REFUSES, 2
STATUS = 301                          # a moved page is moved for good; the Worker's own canonicalization uses 308
MAX_RULES = 20000                     # hook c424: the Worker's map is one hash lookup per 404; Pages (2,000 rules) cannot serve this tree anyway
RENAME_LIMIT = "-l50000"              # hook c424: past git's default 1,000 it reports no inexact rename at all
LOOKUP = os.path.join(W, "tools", "coordinator-2026-09-03", "privacy-lookup.py")
RETIRED = os.path.join(W, "desk", "retired-ids.tsv")
NO_FORWARD_REASON = re.compile(r"#no-forward-rename|\btakedown\b", re.I)
TAG = "forward-moved-pages"
STEM_DIRS = ("characters/", "units/", "promotions/")     # hook c524: where a file name is a page's identity
ENTITY_PAGE = re.compile(r"^(characters|units)/([^/]+)\.html$")
PAGINATION_LANDING = "characters/a-z/index.html"       # hook c524: a gone range name forwards to the register's landing
ALIASES = "data/aliases.json"
LISTING_PAGE = re.compile(r"^rps/([^/]+)/[0-9]+\.html$")    # hook c678: a numbered page of a generated RP listing

# ---- c528 (hook c528, lane WDFANDOM1, 2026-10-28; GAVELS D775): A WITHDRAWN PAGE FORWARDS TO ITS WING'S PLACARD.
# See the header's HOOK c528 paragraph. Read, never written: the APPLIED waves' delta/data/pages-withdraw.json and
# <kind>-retire.json under the workshop's fwrestling-census waves folder. Any unreadable file is skipped (no forward from it).
C528_RULINGS = re.compile(r"^\s*D775\b")       # the rulings whose withdrawals forward (a reason opens with one)
C528_WAVES = os.path.join(W, "fwrestling-census", "waves")
C528_PAGE = re.compile(r"^/promotions/([a-z0-9][a-z0-9-]*)/(?:archive|rp|news)/[A-Za-z0-9][A-Za-z0-9._-]*\.html$")
C528_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
C528_KINDS = ("characters", "units", "titles", "awards")   # the retired kinds with an entity page of their own


def c528_withdrawn_forwards(gone, tree):
    """hook c528: {gone tree path: promotions/<wing>/index.html} for the pages withdrawn, and the entity pages of the
    records retired, under a forwarding ruling by an APPLIED wave; only a gone page whose placard is in the tree."""
    out = {}
    try:
        names = sorted(os.listdir(C528_WAVES))
    except OSError:
        return out
    for name in names:
        wd = os.path.join(C528_WAVES, name)
        if not name.startswith("wave-") or not os.path.isfile(os.path.join(wd, "APPLIED")):
            continue
        dd = os.path.join(wd, "delta", "data")
        try:
            with open(os.path.join(dd, "pages-withdraw.json"), encoding="utf-8") as fh:
                rows = json.load(fh)
        except (OSError, ValueError):
            continue
        wings, mine = set(), {}
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict) or not C528_RULINGS.match(str(r.get("reason") or "")):
                continue
            m = C528_PAGE.match(str(r.get("page") or ""))
            if not m or m.group(1) != r.get("wing"):
                continue
            wings.add(m.group(1))
            mine[r["page"][1:]] = "promotions/%s/index.html" % m.group(1)
        if len(wings) == 1:    # the wave's retired records forward to the one wing it withdrew
            placard = "promotions/%s/index.html" % next(iter(wings))
            for kind in C528_KINDS:
                try:
                    with open(os.path.join(dd, kind + "-retire.json"), encoding="utf-8") as fh:
                        rr = json.load(fh)
                except (OSError, ValueError):
                    continue
                for r in rr if isinstance(rr, list) else []:
                    if (isinstance(r, dict) and C528_ID.match(str(r.get("id") or ""))
                            and C528_RULINGS.match(str(r.get("reason") or ""))):
                        mine["%s/%s.html" % (kind, r["id"])] = placard
        for old, placard in mine.items():
            if old in gone and old not in tree and placard in tree:
                out[old] = placard
    return out
# ---- end c528 (a withdrawn page forwards to its wing's placard)
# ---- c628 (hook c628, lane C628HOOK1, 2026-11-11; GAVELS 913). A WITHDRAWN DUPLICATE FORWARDS TO ITS SURVIVOR.
# See the header's HOOK c628 paragraph. Read, never written: delta/data/pages-withdraw.json of the applied waves.
C628_TO = re.compile(r"^/(?:[A-Za-z0-9][A-Za-z0-9._-]*/)*[A-Za-z0-9][A-Za-z0-9._-]*\.html$")


def c628_forwards(tree, pairs):
    """hook c628: ({gone tree path: survivor tree path}, [refusal, ...]) from every forward_to on a pages-withdraw.json
    row of an applied wave (its APPLIED, or the file's own .APPLIED stamp from window A3). A row whose page is still in
    the tree is not withdrawn yet and waits. A refusal names the wave and the row, never an address."""
    rows, withdrawn = [], set()
    try:
        names = sorted(os.listdir(C528_WAVES))
    except OSError:
        return {}, []
    for name in names:
        f = os.path.join(C528_WAVES, name, "delta", "data", "pages-withdraw.json")
        if not name.startswith("wave-") or not os.path.isfile(f):
            continue
        if not (os.path.isfile(os.path.join(C528_WAVES, name, "APPLIED")) or os.path.isfile(f + ".APPLIED")):
            continue
        try:
            with open(f, encoding="utf-8") as fh:
                rr = json.load(fh)
        except (OSError, ValueError):
            continue
        for i, r in enumerate(rr if isinstance(rr, list) else []):
            if not isinstance(r, dict):
                continue
            p = str(r.get("page") or "")
            if p.startswith("/"):
                withdrawn.add(p[1:])
            if "forward_to" in r:
                rows.append(("%s pages-withdraw.json row %d" % (name, i), p, r.get("forward_to")))
    out, errs = {}, []
    if not rows:
        return out, errs
    outside = c622_outside()
    live = {}
    for o, n in pairs:
        if n in tree:
            live.setdefault(o, set()).add(n)
    for where, p, t in rows:
        if not isinstance(t, str) or not C628_TO.match(t) or not p.startswith("/"):
            errs.append(where + ": forward_to is not a /<path>.html page path")
            continue
        old, new = p[1:], t[1:]
        if old in tree:
            continue    # not withdrawn from the tree yet: nothing to forward
        if new == old:
            errs.append(where + ": forward_to names the withdrawn page itself")
        elif new in withdrawn:
            errs.append(where + ": forward_to names a page an applied wave withdraws (the target is itself withdrawn)")
        elif new not in tree or not os.path.isfile(os.path.join(M, new)):
            errs.append(where + ": forward_to names no page of the tree")
        elif served(old) in outside or (old in out and out[old] != new) or (live.get(old, set()) - {new}):
            errs.append(where + ": another rule already forwards the withdrawn address")
        elif served(new) in outside:
            errs.append(where + ": forward_to is itself forwarded by a rule outside the block")
        else:
            out[old] = new
    return out, errs
# ---- end c628 (a withdrawn duplicate forwards to its survivor)
RP_SCOPE = re.compile(r"^promotions/([a-z0-9][a-z0-9-]*)/rp/(.*)$", re.S)   # hook c527: the gate's rp/ -> archive/ scope alias
WRITTEN_INTO = ("_redirects", "worker/redirects.json")   # hook c527: the files a forward line is written into


def git(*args):
    return subprocess.run(["git", "-C", M, "-c", "core.quotePath=false", *args],
                          capture_output=True, check=True).stdout.decode("utf-8", "replace")


def served(path):
    """The address the Worker serves a tree path at (worker/index.mjs resolvePath): foo/index.html -> /foo/, foo.html -> /foo."""
    if path.endswith("/index.html"):
        return "/" + path[: -len("index.html")]
    if path.endswith(".html"):
        return "/" + path[: -len(".html")]
    return None


def scope_parts(scopes):
    """hook c527: a row's scope parts read through the gate's alias rule (privacy-check.mjs scopeParts, land-check.py
    _c426_scope_alias): characters/<rest> also names units/<rest> (not the a-z register); promotions/<wing>/rp/<rest>
    also names promotions/<wing>/archive/<rest>. privacy-lookup's load_rows() has already dropped a leading '/'."""
    out = []
    for p in scopes:
        out.append(p)
        if p.startswith("characters/") and not p[len("characters/"):].startswith("a-z"):
            out.append("units/" + p[len("characters/"):])
        m = RP_SCOPE.match(p)
        if m:
            out.append("promotions/%s/archive/%s" % (m.group(1), m.group(2)))
    return out


def privacy_guard():
    """privacy-lookup.py by import: a predicate over a forward. No term is read out of it and none is printed.
    hook c527 (D776): refuses on a takedown-library match, or on an ACTIVE DENY row that matches AND applies to the page;
    returns "takedown", "deny" or None. hook c791: the imported module is returned beside the predicate, so the
    digest below can read the paths the guard's verdict depends on from the module itself, never from a path
    written out here."""
    spec = importlib.util.spec_from_file_location("_pl_forward", LOOKUP)
    pl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pl)
    rows = [r for r in pl.ledger() if r.denies]   # the gate's own deny reading (hook c346); allow/inert rows never block
    parts = {id(r): scope_parts(r.scopes) for r in rows}

    def matches(r, s, sl, d, dl):
        if r.key in sl and r.re.search(s):
            return True
        if r.flexw and r.flex is not None and pl.flex_matches(r.flex, r.flexr[0], r.flexr[1], s):
            return True
        if d is not None and ((r.key in dl and r.re.search(d))
                              or (r.flexw and r.flex is not None and pl.flex_matches(r.flex, r.flexr[0], r.flexr[1], d))):
            return True
        return False

    def unsafe(o, n, old, new):
        pages = (old, new) + WRITTEN_INTO
        for p in (o, n):
            for s in (p, re.sub(r"[-_/]+", " ", p)):
                if pl.lib_hit(s):
                    return "takedown"
                sl = s.lower()
                d = pl.decode_text(s) if "&" in s else None
                dl = d.lower() if d is not None else None
                for r in (c909_candidates(sl, dl) if c909_on else rows):
                    if not matches(r, s, sl, d, dl):
                        continue
                    if not r.scopes or any(x.startswith(q) for q in parts[id(r)] for x in pages):
                        return "deny"
        return None

    # ---- c909 (hook c909, lane CYCLEFAST1, 2026-11-22; the Janitor: "Never throttle, cap or hold the upstream
    # stage. Speed up the slow stage."). THE GUARD ASKS ONLY THE ROWS THAT CAN MATCH. Measured over cycles 886-895:
    # this fixer was the preflight's largest step (mean 524 s, peak 781 s), and hook c791's remembered verdicts
    # helped in ONE run of ten, because every landing moves the ledger digest and voids them all; then the loop above
    # asks all ~7,700 pairs x 4 strings x every deny row afresh. A row can only match() a string when its own
    # prefilter passes: r.key is a substring of the lowercased string, or (the wrapped form) the term's FIRST letter/
    # digit run is a run of that string (flex_matches() returns [] otherwise), the same two tests on the decoded form.
    # So the rows are indexed ONCE by key and by first run, and each string asks only the rows those indexes name --
    # every substring of the string looked up at every key length the ledger has -- in ledger order, through the SAME
    # matches() and the SAME scope test. The set of rows that match is the set the whole loop finds, so every verdict,
    # every count and every byte of _redirects is the one the loop gives. One reading is stricter on purpose:
    # privacy-lookup's flex_index() caches ONE text keyed by (id(text), len(text)), and a freed string's id can be
    # reused by the next string of the same length, so its index can be stale; c909 clears that cache before each
    # string (fail closed: a stale index can only hide a wrapped match, never invent one, since rx.match re-reads the
    # text). KILL SWITCH: WORKSHOP_ROOT/ops-scratch/C909-OFF (any file) or C909_OFF=1 in the environment -> the whole loop.
    c909_on = not (os.environ.get("C909_OFF") == "1" or os.path.exists(os.path.join(W, "ops-scratch", "C909-OFF")))
    C909_P = 4
    c909_order = {id(r): i for i, r in enumerate(rows)}
    c909_key, c909_run, c909_always = {}, {}, []
    for r in rows:
        k = r.key
        if not isinstance(k, str):
            c909_always.append(r)    # a key of another type: never indexed, always asked
        elif k == "":
            c909_always.append(r)    # "" is in every string
        else:
            c909_key.setdefault(k[:C909_P], []).append(r)    # by its first C909_P characters (all of a shorter key)
        if r.flexw and r.flex is not None:
            runs = r.flexr[0] if r.flexr else None
            if runs:
                c909_run.setdefault(runs[0], []).append(r)
    c909_lens = sorted(set(len(k) for k in c909_key))    # every index length, C909_P at most

    def c909_rows_for(t, got):
        # a superset of the rows whose key is in t: a key that occurs in t has its first C909_P characters (or the
        # whole key, when shorter) at some offset of t; matches() then asks each row its own whole test.
        n = len(t)
        for ln in c909_lens:
            if ln > n:
                break
            for i in range(n - ln + 1):
                hit = c909_key.get(t[i:i + ln])
                if hit:
                    for r in hit:
                        got[id(r)] = r
        for mt in pl.FLEX_RUN.finditer(t):
            hit = c909_run.get(mt.group(0))
            if hit:
                for r in hit:
                    got[id(r)] = r

    def c909_candidates(sl, dl):
        pl._FLEX_IX[0] = None    # see above: no stale flex index carries over from another string
        got = {id(r): r for r in c909_always}
        c909_rows_for(sl, got)
        if dl is not None:
            c909_rows_for(dl, got)
        return sorted(got.values(), key=lambda r: c909_order[id(r)])
    # ---- end c909 (the guard asks only the rows that can match)

    return unsafe, pl


# ---- c791 (hook c791, lane FWDMOVE2, 2026-11-18). THE PRIVACY GUARD IS ASKED ABOUT THE PAIRS IT HAS NOT CLEARED.
# See the header's HOOK c791 paragraph. Read and written: the file below, in the workshop, never the museum.
# WHAT IS WRITTEN: the pairs the guard CLEARED, and a digest of the bytes its verdict depends on. A refused pair is
# never written, by address or by count; it is absent, which is what a pair the guard has never seen is, so it is
# judged again. Nothing is read out of the ledger or a library here and nothing is printed from one.
PRIV_FILE = os.path.join(W, "ops-scratch", "forward-moved-privacy.json")
C791_SCHEMA = 1


def _c791_digest(pl):
    """A digest of every byte the guard's verdict depends on: this file, privacy-lookup.py, the redaction ledger,
    every pending ledger fragment and every takedown library module, by their bytes and their file names. The paths
    come from the imported module itself. None when one of them cannot be read: then nothing is remembered and
    every pair is judged."""
    h = hashlib.md5()
    h.update(("c791 schema %d\n" % C791_SCHEMA).encode())
    try:
        paths = [os.path.abspath(__file__), LOOKUP, pl.MAIN]
        paths += sorted(glob.glob(os.path.join(pl.PENDING, "*.tsv")))
        # every takedown file beside the lookup, WHATEVER its extension: the libraries are takedown-*-lib.py and
        # each reads its own takedown-*-overrides*.json, so the pattern is the name, never the suffix.
        paths += sorted(p for p in glob.glob(os.path.join(os.path.dirname(os.path.abspath(LOOKUP)), "takedown-*"))
                        if os.path.isfile(p))
    except (AttributeError, OSError, TypeError):
        return None
    for p in paths:
        try:
            h.update(("%s\n%s\n" % (os.path.basename(p), _c755_md5(p))).encode("utf-8", "replace"))
        except OSError:
            return None
    return h.hexdigest()


def _c791_cleared(digest):
    """(the pairs this digest's own run already cleared: {"old\\tnew"}, the time they were last ALL judged).
    Empty, and a fresh judging time, when the file is absent, unreadable, of another schema or digest, or a week
    old -- in every one of which every pair is judged again."""
    if not digest:
        return set(), time.time()
    try:
        with open(PRIV_FILE, encoding="utf-8") as fh:
            m = json.load(fh)
    except (OSError, ValueError):
        return set(), time.time()
    if not isinstance(m, dict) or m.get("schema") != C791_SCHEMA or m.get("digest") != digest:
        return set(), time.time()
    if not (isinstance(m.get("full"), (int, float)) and time.time() - m["full"] <= C755_FULL_EVERY):
        return set(), time.time()    # a verdict stands for a week at most, whatever the digest says
    s = m.get("safe")
    return (set(x for x in s if isinstance(x, str)) if isinstance(s, list) else set()), m["full"]


def _c791_save(digest, cleared, full_at):
    """Write the cleared pairs by rename, so a reader never sees half of them. A failure is not an error: the next
    run finds nothing usable and judges every pair."""
    if not digest:
        return
    tmp = PRIV_FILE + ".%d.new" % os.getpid()
    try:
        os.makedirs(os.path.dirname(PRIV_FILE), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(dict(schema=C791_SCHEMA, written=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                           digest=digest, full=full_at, safe=sorted(cleared)), fh)
        os.replace(tmp, PRIV_FILE)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
# ---- end c791 (the privacy guard is asked about the pairs it has not cleared)


def no_forward_ids():
    """Stems of ids retired with no forward (a takedown, CURATION v123). The reason column is read, never printed."""
    out = set()
    try:
        with open(RETIRED, encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("#"):
                    continue
                f = line.rstrip("\n").split("\t")
                if len(f) >= 2 and f[0] and NO_FORWARD_REASON.search(f[1]):
                    out.add(f[0])
    except OSError:
        return None    # unreadable: fail closed in main()
    return out


def read_aliases():
    """hook c524: data/aliases.json's {from: to} (the tree's own copy); {} when the file is absent, None when unreadable."""
    p = os.path.join(M, ALIASES)
    if not os.path.exists(p):
        return {}
    try:
        with open(p, encoding="utf-8") as fh:
            rows = json.load(fh).get("aliases", [])
        return {r["from"]: r["to"] for r in rows if isinstance(r, dict) and r.get("from") and r.get("to")}
    except (OSError, ValueError, AttributeError):
        return None


def rename_diffs():
    """hook c424: (BASE -> working tree, HEAD -> working tree, against) for *.html, through ONE temporary index;
    (BASE -> HEAD, "", "HEAD") when that cannot run."""
    tmp = None
    try:
        gitdir = git("rev-parse", "--absolute-git-dir").strip()
        fd, tmp = tempfile.mkstemp(prefix="forward-moved-pages-index-", dir=os.environ.get("SCRATCH_ROOT") or None)
        os.close(fd)
        live = os.path.join(gitdir, "index")
        if os.path.exists(live):
            shutil.copyfile(live, tmp)
        else:
            os.remove(tmp)
        env = dict(os.environ, GIT_INDEX_FILE=tmp)
        run = lambda *a: subprocess.run(["git", "-C", M, "-c", "core.quotePath=false", *a], env=env,
                                        capture_output=True, check=True).stdout.decode("utf-8", "replace")
        if not os.path.exists(tmp):
            run("read-tree", "HEAD")
        run("add", "-A", "--", "*.html")
        whole = run("diff", "--cached", "-M", RENAME_LIMIT, "--diff-filter=R", "--name-status", BASE, "--", "*.html")
        recent = run("diff", "--cached", "-M", RENAME_LIMIT, "--diff-filter=R", "--name-status", "HEAD", "--", "*.html")
        tree = run("ls-files", "--", "*.html")    # hook c524: the tree's pages, from the same temporary index
        return whole, recent, "working tree", tree
    except (subprocess.CalledProcessError, OSError):
        return (git("diff", "-M", RENAME_LIMIT, "--diff-filter=R", "--name-status", BASE, "HEAD", "--", "*.html"), "", "HEAD",
                git("ls-tree", "-r", "--name-only", "HEAD"))    # ls-tree takes no glob: filtered below
    finally:
        if tmp:
            try: os.remove(tmp)
            except OSError: pass


def renames(text):
    out = []
    for line in text.splitlines():
        f = line.split("\t")
        if len(f) >= 3 and f[0].startswith("R"):
            out.append((f[1], f[2]))
    return out


# ---- c755 (hook c755, lane FWDMOVE1, 2026-11-17). THE RENAME DETECTION RUNS OVER THE PATHS THAT CHANGED.
# See the header's HOOK c755 paragraph. Read and written: the manifest below, in the workshop, never the museum.
MANIFEST = os.path.join(W, "ops-scratch", "forward-moved-manifest.json")
C755_SCHEMA = 1
C755_FULL_EVERY = 7 * 24 * 3600      # GAVELS 2026-11-17: cycles check only what changed; the whole tree once a WEEK


def _c755_md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _c755_manifest():
    """The manifest, or None when it is absent, unreadable or not an object (then: a full pass)."""
    try:
        with open(MANIFEST, encoding="utf-8") as fh:
            m = json.load(fh)
    except (OSError, ValueError):
        return None
    return m if isinstance(m, dict) else None


def _c755_save(m):
    """Write the manifest by rename, so a reader never sees half of it. A failure is not fatal: the next run
    finds no usable manifest and takes the full pass."""
    tmp = MANIFEST + ".%d.new" % os.getpid()
    try:
        os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(m, fh)
        os.replace(tmp, MANIFEST)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _c755_blobs(text):
    """{path: (mode, blob)} for the .html entries of `git ls-tree -r <tree>` or `git ls-files -s`."""
    out = {}
    for line in text.splitlines():
        head, _tab, path = line.partition("\t")
        f = head.split()
        if len(f) >= 3 and path.endswith(".html"):
            out[path] = (f[0], f[2] if f[1] == "blob" else f[1])
    return out


def _c755_scored(text):
    """[(score, old, new)] from a rename diff's --name-status ("R095<TAB>old<TAB>new"); a bare R is 100."""
    out = []
    for line in text.splitlines():
        f = line.split("\t")
        if len(f) >= 3 and f[0].startswith("R"):
            s = f[0][1:]
            out.append((int(s) if s.isdigit() else 100, f[1], f[2]))
    return out


def _c755_assign(cands):
    """diffcore-rename's own assignment over the candidate pairs: best score first, then the destination, then
    the source; a source and a destination are each used once."""
    used_s, used_d, out = set(), set(), []
    for _s, o, n in sorted(cands, key=lambda c: (-c[0], c[2], c[1])):
        if o in used_s or n in used_d:
            continue
        used_s.add(o)
        used_d.add(n)
        out.append((o, n))
    return out


def _c755_detect(scratch, src, dst):
    """git's own rename detection over EXACTLY these sources and destinations. Two trees are written -- one
    holding the sources at their BASE blobs, one the destinations at the working tree's blobs -- and diffed.
    The path sets are disjoint by construction, so every source is a delete and every destination an add, which
    is what they are in the whole-tree diff too: the rename queue, and so the pairing, is git's own.
    [(score, old, new)]; [] when either side is empty."""
    if not src or not dst:
        return []
    shas = []
    for i, items in enumerate((src, dst)):
        ii = os.path.join(scratch, "forward-moved-pages-c755-%d-%d.info" % (os.getpid(), i))
        idx = ii + ".index"
        try:
            with open(ii, "w", encoding="utf-8") as fh:
                for p in sorted(items):
                    fh.write("%s %s\t%s\n" % (items[p][0], items[p][1], p))
            if os.path.exists(idx):
                os.remove(idx)
            env = dict(os.environ, GIT_INDEX_FILE=idx)
            with open(ii, encoding="utf-8") as fh:
                subprocess.run(["git", "-C", M, "update-index", "--index-info"], env=env, stdin=fh,
                               capture_output=True, check=True)
            shas.append(subprocess.run(["git", "-C", M, "write-tree"], env=env,
                                       capture_output=True, check=True).stdout.decode().strip())
        finally:
            for f in (ii, idx):
                try:
                    os.remove(f)
                except OSError:
                    pass
    return _c755_scored(git("diff-tree", "-r", "-M", RENAME_LIMIT, "--diff-filter=R", "--name-status", *shas))


def _c755_ties(scratch, src, dst, pairs, blob):
    """A FORWARD CHOSEN AMONG TIED BEST SCORES IS A GUESS (the coordinator, 2026-11-18, under GAVELS D954 'A
    MOVED-PAGE FORWARD IS NEVER A SIMILARITY GUESS' and its reason that a wrong 301 is worse than a 404). Such a
    pairing is refused exactly as hook c671 refuses a cross-home one: the old address 404s.
    The test is git's own, twice over the same pools with the settled side taken out: a source whose best score is
    matched by a SECOND destination, and a destination whose best score is matched by a SECOND source. An EXACT
    rename (one and the same blob at both ends) is never a guess, whatever else ties it, and is never refused.
    [(score, old, new)] -> {(old, new)} to refuse."""
    won_o = set(o for _s, o, _n in pairs)
    won_n = set(n for _s, _o, n in pairs)
    best_o, best_n = {}, {}
    for s, o, _n in _c755_detect(scratch, src, dict((p, dst[p]) for p in dst if p not in won_n)):
        best_o[o] = max(best_o.get(o, 0), s)
    for s, _o, n in _c755_detect(scratch, dict((p, src[p]) for p in src if p not in won_o), dst):
        best_n[n] = max(best_n.get(n, 0), s)
    out = set()
    for s, o, n in pairs:
        if blob.get(o) is not None and blob.get(o) == blob.get(n):
            continue    # an exact rename: one blob, no similarity, no guess
        if best_o.get(o) == s or best_n.get(n) == s:
            out.add((o, n))
    return out


def _c755_log(rng):
    return git("log", "-M", RENAME_LIMIT, "--diff-filter=R", "--name-status", "--format=", "--reverse", rng,
               "--", "*.html")


def _c755_adds(rng):
    return set(x for x in git("log", "--diff-filter=A", "--name-only", "--format=", rng, "--", "*.html").splitlines() if x)


def _c755_records():
    """hook c424's three records of what moved and hook c524's two sets, read through the manifest: everything a
    pinned BASE or an immutable commit decides is remembered, and the rename detection runs over the sources and
    destinations that CHANGED. None when git or the index cannot be read (the caller falls back to BASE..HEAD,
    exactly as hook c424 did)."""
    tmp = None
    scratch = os.environ.get("SCRATCH_ROOT") or tempfile.gettempdir()
    try:
        gitdir = git("rev-parse", "--absolute-git-dir").strip()
        head = git("rev-parse", "HEAD").strip()
        fd, tmp = tempfile.mkstemp(prefix="forward-moved-pages-index-", dir=os.environ.get("SCRATCH_ROOT") or None)
        os.close(fd)
        live = os.path.join(gitdir, "index")
        if os.path.exists(live):
            shutil.copyfile(live, tmp)
        else:
            os.remove(tmp)
        env = dict(os.environ, GIT_INDEX_FILE=tmp)
        run = lambda *a: subprocess.run(["git", "-C", M, "-c", "core.quotePath=false", *a], env=env,
                                        capture_output=True, check=True).stdout.decode("utf-8", "replace")
        if not os.path.exists(tmp):
            run("read-tree", "HEAD")
        run("add", "-A", "--", "*.html")
        tree_text = run("ls-files", "--", "*.html")
        recent = renames(run("diff", "--cached", "-M", RENAME_LIMIT, "--diff-filter=R", "--name-status", "HEAD",
                             "--", "*.html"))
        base_blobs = _c755_blobs(git("ls-tree", "-r", BASE))
        cur = _c755_blobs(run("ls-files", "-s", "--", "*.html"))
        src = {p: base_blobs[p] for p in set(base_blobs) - set(cur)}    # at BASE, gone from the tree
        dst = {p: cur[p] for p in set(cur) - set(base_blobs)}           # in the tree, not at BASE
        blob = {p: src[p][1] for p in src}                              # for the tie guard: exact renames stay
        blob.update({p: dst[p][1] for p in dst})
        pin =dict(schema=C755_SCHEMA, root=os.path.realpath(M), base=BASE, git=git("version").strip(),
                   code=_c755_md5(os.path.abspath(__file__)))
        m, why = _c755_manifest(), None
        if m is None:
            why = "no usable manifest"
        else:
            for k, v in pin.items():
                if m.get(k) != v:
                    why = "the manifest was written for another %s" % k
                    break
            if why is None and not all(k in m for k in ("head", "log", "born", "src", "dst", "cands", "tie", "full")):
                why = "the manifest is incomplete"
            if why is None and not (isinstance(m["full"], (int, float)) and time.time() - m["full"] <= C755_FULL_EVERY):
                why = "a whole-tree pass is due"
            if why is None and m["head"] != head:
                try:
                    git("merge-base", "--is-ancestor", m["head"], head)
                    if git("rev-list", "--merges", m["head"] + ".." + head).strip():
                        why = "the history since the manifest's HEAD is not linear"
                except (subprocess.CalledProcessError, OSError):
                    why = "HEAD is not a descendant of the manifest's"
        if why is None:
            rng = m["head"] + ".." + head
            log = [tuple(x) for x in m["log"]] + (renames(_c755_log(rng)) if m["head"] != head else [])
            born = set(m["born"]) | (_c755_adds(rng) if m["head"] != head else set())
            cands = [tuple(x) for x in m["cands"]]
            tie = set(tuple(x) for x in m["tie"])    # a pairing refused as a tie stays refused while both ends live
            if set(src) == set(m["src"]) and set(dst) == set(m["dst"]):
                how = "no page added or deleted since"
            else:
                how = "%d source(s) and %d destination(s) changed" % (len(set(src) ^ set(m["src"])),
                                                                      len(set(dst) ^ set(m["dst"])))
                # Every destination whose pairing can have moved: the ones born since, and the ones a remembered
                # pair holds (so git itself re-settles the competition between them, and a stale pair is dropped).
                keep = {p: dst[p] for p in (set(dst) - set(m["dst"])) | {n for _s, _o, n in cands if n in dst}}
                cands = _c755_detect(scratch, src, keep)
                tie |= _c755_ties(scratch, src, keep, cands, blob)
                new_src = {p: src[p] for p in set(src) - set(m["src"])}
                if new_src:
                    more = _c755_detect(scratch, new_src, dst)
                    tie |= _c755_ties(scratch, new_src, dst, more, blob)
                    cands = cands + more
            whole = _c755_assign([c for c in cands if c[1] in src and c[2] in dst])
            tie = set(t for t in tie if t[0] in src and t[1] in dst)
            full_at = m["full"]
        else:
            log = renames(_c755_log(BASE + ".." + head))
            born = _c755_adds(BASE + ".." + head)
            # the whole-tree pass, the one command hook c424 wrote, read with its scores
            cands = _c755_scored(run("diff", "--cached", "-M", RENAME_LIMIT, "--diff-filter=R", "--name-status",
                                     BASE, "--", "*.html"))
            whole = [(o, n) for _s, o, n in cands]
            tie = _c755_ties(scratch, src, dst, cands, blob)
            how, full_at = "whole tree: " + why, time.time()
        _c755_save(dict(pin, written=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), head=head, full=full_at,
                        log=[list(x) for x in log], born=sorted(born), src=sorted(src), dst=sorted(dst),
                        cands=[list(c) for c in cands], tie=sorted([list(t) for t in tie])))
        return dict(whole=whole, log=log, recent=recent, tree_text=tree_text, at_base=set(base_blobs),
                    born=born, how=how, tie=tie)
    except (subprocess.CalledProcessError, OSError, ValueError, TypeError):
        return None
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass


def records():
    """What moved, through the manifest (hook c755); on any git failure the BASE..HEAD reading hook c424 fell
    back to, with every record read whole."""
    out = _c755_records()
    if out is not None:
        return out
    whole, recent, _against, tree_text = rename_diffs()
    # The tie guard needs the scores and the two pools; this reading is hook c424's text alone, so it carries none
    # and refuses nothing. It is reached only when git itself failed, where no forward is trustworthy anyway.
    return dict(whole=renames(whole), log=renames(_c755_log(BASE + "..HEAD")), recent=renames(recent), tie=set(),
                tree_text=tree_text, born=_c755_adds(BASE + "..HEAD"), how="whole tree: git could not be read",
                at_base=set(x for x in git("ls-tree", "-r", "--name-only", BASE).splitlines() if x.endswith(".html")))
# ---- end c755 (the rename detection runs over the paths that changed)


def rules():
    # hook c424: three records of what moved, in time order, each later step overriding an earlier one for the same old
    # path: the whole-tree diff BASE -> tree (the summary that catches a delete-then-add across commits), every
    # committed rename since BASE in order (git log; this is what remembers a page BORN after the opening and moved
    # later, which the whole-tree diff sees only as an add), and HEAD -> tree (a move made this window, not yet
    # committed). Chains collapse to their last address.
    rec = records()    # hook c755: the same three records, read through the manifest
    # hook c755's tie guard: a pairing the rename detection chose among TIED best scores is a guess, not a move, so
    # it is dropped here, before the chains collapse -- the old address 404s (the coordinator 2026-11-18, under D954).
    tie = rec.get("tie") or set()
    c755_whole = [(o, n) for o, n in rec["whole"] if (o, n) not in tie]
    n_tie = len(rec["whole"]) - len(c755_whole)
    tree_text, moved = rec["tree_text"], c755_whole + rec["log"] + rec["recent"]
    step = {}
    for old, new in moved:
        step[old] = new
    pairs = []
    for old in step:
        new, seen = step[old], {old}
        while new in step and new not in seen:
            seen.add(new)
            new = step[new]
        pairs.append((old, new))
    # hook c524: the gone pages no rename above places -- the same file name elsewhere, an aliased id, a pagination name
    tree = set(x for x in tree_text.splitlines() if x.endswith(".html"))
    at_base = rec["at_base"]    # the pages at BASE (hook c755 remembers them: BASE is pinned)
    born = set(rec["born"])
    born |= set(step.values())    # a page born as a rename target (an A-Z range re-cut) is no "A" in the log
    born |= set(n for _o, n in moved)    # hook c678: every target, not the last one per old name
    gone = (at_base | born) - tree
    homes, gone_names = {}, {}
    for p in tree:
        if p.startswith(STEM_DIRS) and not p.startswith(EXCLUDE):
            homes.setdefault(os.path.basename(p), []).append(p)
    for p in gone:
        if p.startswith(STEM_DIRS) and not p.startswith(EXCLUDE):
            gone_names[os.path.basename(p)] = gone_names.get(os.path.basename(p), 0) + 1
    aliases = read_aliases()
    if aliases is None:
        return None, {"aliases": True}

    def home(p):
        """hook c524: where a gone page lives now, by its file name or its id's alias; None when neither says."""
        name = os.path.basename(p)
        if p.startswith(STEM_DIRS) and not p.startswith(EXCLUDE) and gone_names.get(name) == 1:
            h = [x for x in homes.get(name, ()) if os.path.dirname(x) != os.path.dirname(p)]
            if len(h) == 1 and h[0] not in at_base:
                return h[0], "stem"
        m = ENTITY_PAGE.match(p)
        if m and m.group(2) in aliases:
            i, seen = m.group(2), set()
            while i in aliases and i not in seen:
                seen.add(i)
                i = aliases[i]
            for d in ("characters", "units"):
                t = "%s/%s.html" % (d, i)
                if t in tree and t != p:
                    return t, "alias"
        return None, None

    placed = set(step)
    kind = {}
    for i, (old, new) in enumerate(pairs):
        if new not in tree and old in gone:
            h, k = home(new)
            if not h:
                h, k = home(old)
            if h:
                pairs[i] = (old, h)
                kind[(old, h)] = k
    landing = PAGINATION_LANDING if PAGINATION_LANDING in tree else None
    for old in sorted(gone):
        if old.startswith(EXCLUDE):    # every gone range name, renamed by git's pairing or not
            if landing and old != landing:
                pairs.append((old, landing))
                kind[(old, landing)] = "pagination"
            continue
        if old in placed:
            continue
        lm = LISTING_PAGE.match(old)    # hook c678: a gone numbered page of a listing forwards to the listing's index
        if lm and "rps/%s/index.html" % lm.group(1) in tree:
            pairs.append((old, "rps/%s/index.html" % lm.group(1)))
            kind[(old, "rps/%s/index.html" % lm.group(1))] = "listing"
            continue
        h, k = home(old)
        if h:
            pairs.append((old, h))
            kind[(old, h)] = k
    # hook c528: a page withdrawn under a forwarding ruling goes to its wing's placard (it wins over a guessed home)
    wf = c528_withdrawn_forwards(gone, tree)
    for i, (old, new) in enumerate(pairs):
        t = wf.get(old) or (wf.get(new) if new not in tree else None)
        if t:
            pairs[i] = (old, t)
            kind[(old, t)] = "withdrawn"
    have = set(o for o, _n in pairs)
    for old in sorted(wf):
        if old not in have:
            pairs.append((old, wf[old]))
            kind[(old, wf[old])] = "withdrawn"
    # hook c628: a withdrawn page whose pages-withdraw.json row names forward_to goes to that survivor page, whatever
    # the reason; a refusal stops the fixer (nothing written). A rename into a withdrawn page follows it there.
    c628, c628_err = c628_forwards(tree, pairs)
    if c628_err:
        return None, {"c628": c628_err}
    if c628:
        pairs = [(o, c628[n] if n in c628 else n) for o, n in pairs if o not in c628] + sorted(c628.items())
    unsafe, pl = privacy_guard()
    # hook c791: the pairs this ledger's own digest already cleared; a pair that is not there is judged, and so is
    # every pair when one byte of a privacy input moved, when the file cannot be read, or once a week.
    c791_digest = _c791_digest(pl)
    c791_prev, c791_full = _c791_cleared(c791_digest)
    c791_now = set()
    stop = no_forward_ids()
    if stop is None:
        return None, {}
    counts = dict(seen=len(pairs), privacy=0, deny=0, takedown=0, retired=0, excluded=0, deadend=0, stem=0, alias=0,
                  pagination=0, withdrawn=0, guess=0, listing=0, tie=n_tie, priv_cleared=0, priv_judged=0)
    c622_out = c622_outside()    # hook c622: the rules outside this fixer's markers (header, HOOK c622)
    out = {}
    for old, new in pairs:
        o, n = served(old), served(new)
        if not o or not n:
            counts["deadend"] += 1
            continue
        if (old.startswith(EXCLUDE) or new.startswith(EXCLUDE)) and kind.get((old, new)) != "pagination":
            counts["excluded"] += 1
            continue
        if o in c622_out:    # hook c622 (ii): an outside rule already forwards this address; it wins
            counts["c622_held"] = counts.get("c622_held", 0) + 1
            continue
        if n in c622_out:    # hook c622 (i): the target is forwarded outside the block; collapse through it, one hop
            c622_t = c622_out[n]
            c622_tp = c622_page(c622_t)
            if c622_tp is None or c622_t == o:
                counts["deadend"] += 1
                continue
            if (old, new) in kind:
                kind[(old, c622_tp)] = kind[(old, new)]
            n, new = c622_t, c622_tp
            counts["c622_collapsed"] = counts.get("c622_collapsed", 0) + 1
        if os.path.exists(os.path.join(M, old)) or not os.path.exists(os.path.join(M, new)):
            counts["deadend"] += 1
            continue
        stem = os.path.basename(old)[: -len(".html")]
        if stem in stop or os.path.basename(os.path.dirname(old)) in stop:
            counts["retired"] += 1
            continue
        # hook c527 (D776): an in-scope active deny or a takedown library, nothing else. hook c791: asked of the
        # guard unless this exact pair was CLEARED under this exact digest of the ledger and the libraries.
        c791_key = old + "\t" + new
        if c791_key in c791_prev:
            why = None
            counts["priv_cleared"] += 1
        else:
            why = unsafe(o, n, old, new)
            counts["priv_judged"] += 1
        if not why:
            c791_now.add(c791_key)
        if why:
            counts["privacy"] += 1
            counts[why] += 1
            continue
        if (old, new) not in kind and _c671_is_guess(old, new):    # hook c671: a similarity guess, not a move
            counts["guess"] += 1
            continue
        if o != n:
            out[o] = n
            if (old, new) in kind:
                counts[kind[(old, new)]] += 1
    counts["rules"] = len(out)
    counts["c628"] = sum(1 for o, n in c628.items() if out.get(served(o)) == served(n))    # hook c628
    _c791_save(c791_digest, c791_now, c791_full)    # hook c791: the pairs the guard cleared, and nothing else
    return out, counts


# ---- c622 (hook c622, lane C622HOOK1, 2026-11-10). THE RULES OUTSIDE THE BLOCK WIN, AND ARE COLLAPSED THROUGH.
# See the header's HOOK c622 paragraph. Read, never written: museum/_redirects outside the forwards markers.
def c622_outside():
    """hook c622: {source: target} of every rule in _redirects OUTSIDE this fixer's markers (the first rule for a
    source, as the bake keeps it); {} when the file is unreadable or carries none."""
    try:
        with open(os.path.join(M, "_redirects"), encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return {}
    if START in text and END in text:
        head, rest = text.split(START, 1)
        text = head + "\n" + rest.split(END, 1)[1]
    out = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        f = s.split()
        if len(f) >= 2 and f[0].startswith("/"):
            out.setdefault(f[0], f[1])
    return out


def c622_page(addr):
    """hook c622: the tree page an outside rule's target serves (the Worker's order: exact, <p>.html, <p>/index.html;
    a query or a fragment ignored); None when it names no page of the tree (an outside site, a missing page)."""
    p = re.split(r"[?#]", addr, 1)[0]
    if not p.startswith("/") or p.startswith("//"):
        return None
    p = p.lstrip("/")
    cands = (p + "index.html",) if p == "" or p.endswith("/") else (p, p + ".html", p + "/index.html")
    for c in cands:
        if c.endswith(".html") and os.path.isfile(os.path.join(M, c)):
            return c
    return None
# ---- end c622 (the rules outside the block win, and are collapsed through)


# ---- c671 (hook c671, lane GSCVAL1, 2026-11-15; card gsc-validation-failed-1115). A GIT RENAME PAIRING THAT
# SHARES NEITHER ITS DIRECTORY NOR ITS FILE NAME IS A SIMILARITY GUESS, NOT A MOVE.
# Search Console's "Not found (404)" drilldown of 2026-11-11 showed addresses this fixer forwards landing on
# unrelated pages: /promotions/bawf-1997a/archive/question-for-you-long-term-fed-heads-1997-06-29 to a
# roleplay-god front page, /figures/carly-colon-real to a pwsx-2008 holdings page, 46 in all at the tree this
# hook was cut against. The cause is git's INEXACT rename detection, which the fixer needs (hook c424 raises
# -l to 50000 precisely so it runs): board and fan-post pages are template-heavy, so two wholly unrelated ones
# clear the similarity threshold, and `git diff -M` pairs a page deleted in one wing with a page added in
# another. The same reasoning the header already applies to generated pagination (WHAT IT REFUSES, 2: "a
# forward from one range name to another is a guess") applies here, and a wrong 301 is worse than a 404: it
# hands a reader, and Google, the wrong text under the old address.
# THE TEST, in two halves, and why it refuses nothing it cannot be sure of.
#   (1) Every move the museum actually makes keeps one of the two halves of an address: the file name
#       (characters/X -> units/X, promotions/W/rp/X -> promotions/W/archive/X, the 6,209 same-name moves in
#       the block) or the directory (a slug correction inside one folder, 284 of them). A pairing that keeps
#       NEITHER is suspect.
#   (2) It is refused only when it ALSO leaves the record's HOME: characters/ and units/ are one home,
#       because the UNITPATH move refiles an entity between them and may correct its id in the same step
#       (/characters/international-terrorists-pcw -> /units/international-terrorists-nticw-2000 is a real
#       move, and the first cut of this guard wrongly refused it); promotions/<wing>/ is a home per wing;
#       every other top folder is its own home. A page never moves from one fed's wing to another's, nor
#       from a wing to a collection, a figure or an award record, by being renamed.
#       At the tree this hook was cut against, half (1) alone catches 107 rules and half (2) keeps 6 of them,
#       of which 4 are plainly real refiles; the 101 refused cross a wing (43), or go to collections (28),
#       figures (12), an entity page (11), awards (4), rps (1) or shows (1).
# The test is applied ONLY to a pairing that came from the rename records -- a rule the records above DID
# place carries a `kind` ("stem", "alias", "pagination", "withdrawn"), and those four are judged by hooks
# c524/c528/c628's own rules, not by this one. Counted as `guess`, never printed by address.
def _c671_home(path):
    """The record's home: the folder a rename can never carry a page out of."""
    parts = path.strip("/").split("/")
    kind = parts[0] if parts else ""
    if kind in ("characters", "units"):
        return "entity"
    if kind == "promotions" and len(parts) > 1:
        return "promotions/" + parts[1]
    return kind


def _c671_is_guess(old, new):
    """True when neither the directory nor the file name is shared AND the two addresses differ in home."""
    od, of = os.path.split(old)
    nd, nf = os.path.split(new)
    if of.endswith(".html"):
        of = of[: -len(".html")]
    if nf.endswith(".html"):
        nf = nf[: -len(".html")]
    if of == "index":
        od, of = os.path.split(od)
    if nf == "index":
        nd, nf = os.path.split(nd)
    if od == nd or of == nf:
        return False
    return _c671_home(old) != _c671_home(new)


def write_block(out):
    """Rewrite _redirects between the markers, adding them if the file has none. Returns True when the file changed."""
    p = os.path.join(M, "_redirects")
    with open(p, encoding="utf-8") as fh:
        text = fh.read()
    body = "\n".join("%s %s %d" % (o, out[o], STATUS) for o in sorted(out))
    block = START + "\n" + (body + "\n" if body else "") + END
    if START in text and END in text:
        head, rest = text.split(START, 1)
        _, tail = rest.split(END, 1)
        new = head + block + tail
    else:
        new = text.rstrip("\n") + "\n\n" + block + "\n"
    if new == text:
        return False
    tmp = p + ".%d.new" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(new)
    os.replace(tmp, p)
    return True


def main():
    try:
        top = git("rev-parse", "--show-toplevel").strip()
    except (subprocess.CalledProcessError, OSError):
        print("%s: no git work tree at MUSEUM_ROOT; nothing to do" % TAG)
        return 0
    if os.path.realpath(top) != os.path.realpath(M):
        print("%s: MUSEUM_ROOT is not the top of its git work tree; nothing to do" % TAG)
        return 0
    if not os.path.exists(os.path.join(M, "_redirects")):
        print("%s: no _redirects at MUSEUM_ROOT; nothing to do" % TAG)
        return 0
    try:
        git("cat-file", "-e", BASE + "^{commit}")
    except (subprocess.CalledProcessError, OSError):
        print("%s: the gate-opening base commit is not in this repository; nothing written" % TAG)
        return 1
    try:
        out, counts = rules()
    except (subprocess.CalledProcessError, OSError, ImportError, SystemExit) as e:
        print("%s: could not read the moves or the privacy lookup (%s); nothing written" % (TAG, type(e).__name__))
        return 1
    if out is None and counts.get("c628"):    # hook c628: a refused forward_to stops the fixer; nothing written
        for c628_e in counts["c628"]:
            print("%s: hook c628: %s; nothing written" % (TAG, c628_e))
        return 1
    if out is None and counts.get("aliases"):
        print("%s: data/aliases.json is unreadable; nothing written" % TAG)
        return 1
    if out is None:
        print("%s: the id-rename record is unreadable; refusing to write a forward without it" % TAG)
        return 1
    if len(out) > MAX_RULES:
        print("%s: %d forwards is past the %d the platform budgets; nothing written" % (TAG, len(out), MAX_RULES))
        return 1
    changed = write_block(out)
    print("%s: %d forward(s) in _redirects%s — %d move(s) since the gate opened, refused: %d withheld-name "
          "(%d in-scope deny, %d takedown library), %d retired-no-forward, %d generated pagination, %d not a live move; "
          "placed by name %d, by alias %d, range names to the A-Z landing %d, withdrawn pages to their wing's placard %d (hook c528)"
          % (TAG, counts["rules"], " (rewritten)" if changed else " (unchanged)", counts["seen"],
             counts["privacy"], counts["deny"], counts["takedown"], counts["retired"], counts["excluded"], counts["deadend"],
             counts["stem"], counts["alias"], counts["pagination"], counts["withdrawn"]))
    if counts.get("guess"):    # hook c671: only when it refused something
        print("%s: hook c671: %d git rename pairing(s) refused as a similarity guess "
              "(neither the directory nor the file name shared)" % (TAG, counts["guess"]))
    if counts.get("tie"):    # hook c755: only when it refused something
        print("%s: hook c755: %d git rename pairing(s) refused as a tie "
              "(the best score is shared, so the pairing is a guess)" % (TAG, counts["tie"]))
    if counts.get("priv_cleared"):    # hook c791: only when a verdict was taken from the cleared file
        print("%s: hook c791: %d pair(s) cleared by the privacy guard under this ledger's own digest already; "
              "%d judged afresh" % (TAG, counts["priv_cleared"], counts["priv_judged"]))
    if counts.get("listing"):    # hook c678: only when a gone listing page is forwarded
        print("%s: hook c678: %d gone numbered listing page(s) forwarded to their listing's index" % (TAG, counts["listing"]))
    if counts.get("c622_held") or counts.get("c622_collapsed"):    # hook c622: only when either is not zero
        print("%s: hook c622: %d derived forward(s) held by an outside rule, %d collapsed through one"
              % (TAG, counts.get("c622_held", 0), counts.get("c622_collapsed", 0)))
    if counts.get("c628"):    # hook c628: only when a forward_to rule is written
        print("%s: hook c628: %d withdrawn page(s) forwarded to the survivor their wave names (forward_to)" % (TAG, counts["c628"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
