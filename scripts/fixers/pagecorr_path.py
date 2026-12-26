#!/usr/bin/env python3
"""THE ONE GUARD ON A PAGE-CORRECTION ROW'S `page` VALUE (lane PAGECORRPATH1, 2026-12-19; ROUND 2
after verifier PAGECORRPATHV1).

WHY. A page-corrections row's `page` value was joined to the museum root with no test that it is a
served page and no test for "..": museum/scripts/fixers/apply-page-corrections.py line 14, and the
landing check's L-PAGECORR, which only asked that the page exist and that `old` occur once. A row
could therefore rewrite ANY file the landing run can write (OWNSITEV1's finding C1) -- and, as
verifier PAGECORRPATHV1 then showed (its F1), the READ side is a second hole of its own: a row
naming any file, with probe rows whose `new` equals their `old`, turns the landing check's own
problem lines into a byte-exact substring ORACLE, from which that file's whole content can be
recovered without the file ever being opened by the attacker. A READ IS THE LEAK. So every program
that opens -- or stats, or prints -- a path built from a row's `page` value asks this module first,
and SKIPS a refused row before any open, read, stat or print of that path.

ONE COPY. Every program imports THIS module. No program keeps its own copy of the test. Workshop
tools load it by path out of MUSEUM_ROOT, exactly as apply-corrections.py loads gate_detect.

THE RULE. A `page` value is accepted only when ALL of these hold.
  SHAPE (string only, no disk):
    * a non-empty str, at most MAX_LEN characters;
    * equal to its own NFKC normalisation (so no decomposed or look-alike form);
    * every character in [A-Za-z0-9._/-]: that refuses NUL, a backslash, a control character, a
      space, a tilde, a percent-escape, a quote and every non-ASCII character, so no Unicode
      look-alike of "." or "/" can reach the join;
    * AT MOST ONE leading "/", and no trailing "/". THE ONE RELAXATION OF THE BRIEF'S LIST, AND WHY
      (measured, proof/CORPUS.txt): 732 of the 2,765 page-correction rows that LANDED in the last
      30 days -- 19 lanes' waves -- spell the page "/promotions/<wing>/...". Both readers strip
      that slash before they join (the applier's own .lstrip('/'), land-check's), so it is a
      spelling of the same served page and not an escape: "/etc/passwd" still fails the served-root
      test and "/../archive/x" still fails the ".." test. A SECOND slash ("//") is refused as an
      empty segment. The guard hands the caller the canonical relative form (page_rel), so NO
      CALLER DOES ITS OWN lstrip -- the strip happens once, here, after the value has been judged;
    * no empty segment, no "." segment, no ".." segment anywhere;
    * no segment ending in "." and none beginning with "-";
    * at least two segments, the FIRST one of PAGE_ROOTS, and the last ending in ".html" exactly
      (lower case: ".HTML" is refused) and not bare ".html".
  ON DISK (following links), IN EVERY MODE:
    * the WHOLE joined path is resolved with os.path.realpath, which resolves the existing prefix
      and any dangling link, and the result must lie inside realpath(museum root) AND inside
      realpath(museum root)/<first segment>. A link anywhere along the path -- dangling, or in any
      parent -- that leaves the served folder is refused whether or not the page exists yet
      (verifier PAGECORRPATHV1's condition C2: round 1 resolved only the first folder while its
      docstring claimed more, and three link cases passed in the must_exist=False mode).
  WHEN THE CALLER IS ABOUT TO OPEN OR WRITE (must_exist=True):
    * the resolved path is an existing regular file (a directory, a FIFO and a page that is not
      there are all refused);
    * st_nlink == 1. A hard link cannot be seen by realpath, so a page hard-linked to a file
      outside the served folder would be written through (verifier's F2/C3). The live tree holds no
      hard-linked .html under any served root, and neither a row nor a delta can make one
      (apply-delta copies by content), so this costs nothing and closes the case.
  must_exist=False is for the readers that may lawfully meet a page an unlanded elder still
  delivers (the landing check, the builders' end check, the First L. pass). It drops ONLY the three
  tests above; the shape and the whole-path resolution are required of every row in every mode.

PAGE_ROOTS, AND WHY IT IS NARROWER THAN THE DELTA-PATH LAW'S LIST (verifier's F4). The delta-path
law (apply-delta.py's _unhandled line, land-check's L-DELTAPATH) says which TOP-LEVEL FOLDERS A
DELTA MAY CARRY AT ALL -- data/ for the registry's JSON, galleries/ for memorial images,
promotions/ epitaphs/ memorials/ for pages. It is not a list of page folders, and a page
CORRECTION corrects a served .html document. Measured today (proof/ROOTS.txt): promotions/ holds
113,259 .html, memorials/ 41, epitaphs/ is not in the tree yet, data/ 0 and galleries/ 0; and all
57,707 page-correction rows in every open and applied batch name promotions/. So PAGE_ROOTS is the
delta law's three PAGE folders and not its five: data/ and galleries/ are refused, because a page
correction is not how a delta writes them (it carries those files itself). epitaphs/ is kept
although it holds nothing today: the law names it beside memorials/ as a page folder, and the first
epitaph correction must not be refused for being the first.
THE LIST IS READ FROM ONE PLACE. Round 1 was a THIRD hand copy of the delta-path list. roots_check()
now reads the law's own list out of apply-delta.py AND out of land-check.py at start-up and refuses
to run if the three disagree, so they cannot drift apart unnoticed.

A ROW THAT FAILS IS REFUSED WITH THE WHOLE FILE, at the check and at the apply: never skipped
silently, never "fixed up". refusal_line() names the row's ordinal and the reason and NEVER the
path's text beyond its first folder, and never a byte of any file.
"""
import json
import os
import re
import unicodedata

# The delta-path law's own list, asserted against the law's two copies by roots_check().
DELTA_ROOTS = ("data", "promotions", "epitaphs", "memorials", "galleries")
# The folders of that list under which a SERVED .html page lives. See the docstring.
PAGE_ROOTS = ("promotions", "epitaphs", "memorials")

_CHARS = re.compile(r"^[A-Za-z0-9._/-]+$")
_HEAD = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
_LIST_RE = re.compile(r"not in \(\s*((?:\"[a-z]+\"|'[a-z]+')(?:\s*,\s*(?:\"[a-z]+\"|'[a-z]+'))*)\s*,?\s*\)")

MAX_LEN = 512

_ROOTS_CACHE = {}


def _literal_list(text, anchor):
    """The first `not in ("a", "b", ...)` tuple of lower-case string literals that follows an
    occurrence of `anchor` in `text`, as a tuple. The anchor matters: both files carry other
    `not in (...)` tests of their own (land-check's nearest is `not in ("hold", "mask")`), and a
    guard that read the wrong one would report drift that is not there."""
    at = 0
    while True:
        i = text.find(anchor, at)
        if i < 0:
            return None
        m = _LIST_RE.search(text, i, i + 4000)
        if m:
            return tuple(x.strip().strip("\"'") for x in m.group(1).split(","))
        at = i + len(anchor)


def roots_check(museum):
    """None when this module's DELTA_ROOTS equals the delta-path law's own two copies, else the
    reason they have drifted. Cached per museum root. FAIL CLOSED: a copy that cannot be read is a
    reason, not a pass -- a guard that cannot see the law it derives from does not run."""
    if museum in _ROOTS_CACHE:
        return _ROOTS_CACHE[museum]
    why = None
    for rel, what, anchor in (
            (os.path.join("scripts", "ops", "apply-delta.py"), "apply-delta.py", "_unhandled = sorted("),
            (os.path.join("scripts", "ops", "land-check.py"), "land-check's L-DELTAPATH",
             "# ---- L-DRAFT / L-DELTAPATH")):
        p = os.path.join(museum, rel)
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                got = _literal_list(fh.read(), anchor)
        except OSError as e:
            why = "the delta-path law's copy in %s could not be read (%s)" % (what, type(e).__name__)
            break
        if got is None:
            why = "the delta-path law's list could not be found in %s" % what
            break
        if tuple(got) != DELTA_ROOTS:
            why = ("the delta-path law's list in %s has drifted from this guard's copy "
                   "(%d folder(s) there, %d here)" % (what, len(got), len(DELTA_ROOTS)))
            break
    if why is None and not set(PAGE_ROOTS) <= set(DELTA_ROOTS):
        why = "PAGE_ROOTS is not a subset of the delta-path law's list"
    _ROOTS_CACHE[museum] = why
    return why


def page_rel(value):
    """The canonical RELATIVE form of a value shape_reason() has cleared: exactly one optional
    leading "/" removed, and nothing else changed. Every caller joins THIS to the museum root; no
    caller strips anything of its own."""
    return value[1:] if isinstance(value, str) and value.startswith("/") else value


def shape_reason(value):
    """None when the value's SHAPE is lawful, else a short reason naming no part of the path."""
    if not isinstance(value, str):
        return "`page` is not a string"
    if not value:
        return "`page` is empty"
    if len(value) > MAX_LEN:
        return "`page` is longer than %d characters" % MAX_LEN
    if value != unicodedata.normalize("NFKC", value):
        return "`page` is not in normal form (a look-alike or decomposed character)"
    if not _CHARS.match(value):
        return ("`page` carries a character a served page path never has (only A-Z a-z 0-9 . _ - / "
                "are accepted; no space, backslash, tilde, percent-escape, control character or "
                "non-ASCII character)")
    if value.endswith("/"):
        return "`page` ends in / (it names a folder, not a page)"
    segs = page_rel(value).split("/")
    for s in segs:
        if s == "":
            return "`page` carries an empty segment (a doubled slash)"
        if s == ".":
            return "`page` carries a '.' segment"
        if s == "..":
            return "`page` carries a '..' segment"
        if s.endswith("."):
            return "`page` carries a segment ending in '.'"
        if s.startswith("-"):
            return "`page` carries a segment beginning with '-'"
    if len(segs) < 2:
        return "`page` is a single segment, not a page under a served folder"
    if segs[0] not in PAGE_ROOTS:
        return ("`page`'s first folder is not one a served page lives under ("
                + " ".join(PAGE_ROOTS) + ")")
    if not segs[-1].endswith(".html"):
        return "`page` does not name a .html page (a page-correction corrects a served document)"
    if segs[-1] == ".html":
        return "`page`'s last segment is bare '.html'"
    return None


def resolve_reason(value, root, must_exist=True):
    """None when the value RESOLVES ON DISK inside the same served folder, else a short reason.
    Call only on a value shape_reason() has already cleared. `root` is the museum root.
    THE WHOLE PATH IS RESOLVED IN EVERY MODE (condition C2): realpath resolves the existing prefix
    and any dangling link, so a link that leaves the served folder is refused whether or not the
    page is there yet. must_exist adds the regular-file and hard-link tests."""
    rel = page_rel(value)
    segs = rel.split("/")
    try:
        rroot = os.path.realpath(root)
        rserved = os.path.realpath(os.path.join(root, segs[0]))
        rpath = os.path.realpath(os.path.join(root, rel))
    except OSError as e:
        return "`page` could not be resolved on disk (%s)" % type(e).__name__
    if not rserved.startswith(rroot + os.sep):
        return "`page`'s own served folder does not resolve inside the museum root"
    if not rpath.startswith(rserved + os.sep):
        return ("`page` resolves OUTSIDE its own served folder (a link along the path leaves the "
                "served root)")
    # ROUND 4, CONDITION M3 (verifier PAGECORRPATHV1's R3-7). The regular-file and one-link tests
    # apply WHENEVER THE PATH EXISTS, in every mode -- not only when the caller is about to write.
    # Round 3 dropped them with must_exist, so a planted FIFO at a served page's path would have
    # HUNG the landing check's read of it, and a planted hard link would have been read. Neither is
    # reachable from a row or a delta (the museum tree must already hold the thing), but the reader
    # has no reason to accept either. must_exist now adds only "it must be there at all".
    _exists = os.path.exists(rpath)
    if not _exists:
        return "`page` names no file the museum serves" if must_exist else None
    try:
        st = os.stat(rpath)
    except OSError as e:
        return "`page` could not be read on disk (%s)" % type(e).__name__
    if not os.path.isfile(rpath):
        return "`page` does not name a regular file (a folder, a pipe, or not a plain file)"
    if st.st_nlink > 1:
        return ("`page` names a file with more than one hard link, which can reach outside the "
                "served folder where no link is visible; it is never written through")
    return None


def page_reason(value, root=None, must_exist=True):
    """None when the row's `page` value is accepted, else the reason it is refused.

    root=None tests the SHAPE only (for a caller with no museum root to hand; it must not open
    anything on that answer alone). must_exist=False is the readers' mode: the shape and the
    whole-path resolution still hold, the existence, regular-file and hard-link tests do not."""
    r = shape_reason(value)
    if r is not None or root is None:
        return r
    r = roots_check(root)
    if r is not None:
        return r
    return resolve_reason(value, root, must_exist)


def first_folder(value):
    """The value's first folder, for a refusal line. Never more of the path than that."""
    if not isinstance(value, str) or not value:
        return "?"
    head = page_rel(value).split("/", 1)[0]
    return head if _HEAD.match(head) else "?"


def refusal_line(ordinal, value, reason):
    """The one refusal wording. The row's ordinal and the reason; of the path, its first folder and
    nothing more. No byte of any file is ever named here."""
    return "row %s (first folder %s): %s" % (ordinal, first_folder(value), reason)


def check_rows(rows, root=None, must_exist=True):
    """[(ordinal, value, reason)] for every row of a page-corrections file that is refused.
    An empty list means every row is accepted. Rows are judged in file order; `rows` is the parsed
    list exactly as the applier reads it."""
    out = []
    if not isinstance(rows, list):
        return [(0, "", "the corrections file is not a list of rows")]
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            out.append((i, "", "the row is not an object"))
            continue
        if r.get("__pcp_dup_page__"):
            out.append((i, "", "the row carries the key `page` more than once; which one the "
                               "applier would open is not a thing to guess at"))
            continue
        v = r.get("page")
        why = page_reason(v, root, must_exist)
        if why is not None:
            out.append((i, v if isinstance(v, str) else "", why))
    return out


def _pairs(pairs):
    """A row object's pairs, marking a `page` key given more than once (condition: a duplicated
    page key is refused, never resolved to json's last-wins value)."""
    d = {}
    dup = False
    for k, v in pairs:
        if k in d:
            if k == "page":
                dup = True
        d[k] = v
    if dup:
        d["__pcp_dup_page__"] = True
    return d


def load_rows(path):
    """(rows, reason). The ONE reader of a page-corrections file: json with the duplicate-key hook.
    An unreadable or unparseable file is a REASON, never an exception -- a caller must be able to
    refuse cleanly instead of crashing (the applier's exit 3)."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh, object_pairs_hook=_pairs), None
    except Exception as e:
        return None, ("the corrections file could not be read as JSON (%s)" % type(e).__name__)


def check_file(path, root=None, must_exist=True):
    """(refusals, rows read) for one page-corrections file. An unreadable or unparseable file is
    one refusal: nothing is guessed at."""
    rows, why = load_rows(path)
    if why is not None:
        return [(0, "", why)], 0
    n = len(rows) if isinstance(rows, list) else 0
    return check_rows(rows, root, must_exist), n


# ===================================================================================================
# THE SECOND GUARD: A BATCH'S DELTA CARRIES PLAIN FILES AND PLAIN FOLDERS, AND NOTHING ELSE
# (lane PAGECORRPATH1 round 3, 2026-12-19; the coordinator, after this lane named it).
#
# WHY. apply-delta.py copies each delta page with shutil.copy2 and NO test that the SOURCE is a
# plain file (its galleries arm does test islink; the pages arm does not). copy2 FOLLOWS a symbolic
# link, so a link inside a batch's delta would land its TARGET'S CONTENT on the public site -- the
# worst of the three holes in what it could publish, because it publishes rather than overwrites.
# Nothing has done it: the coordinator scanned every batch on 2026-12-19 (6,654 batches with a
# delta, 234 open, 103,957 files: 0 symbolic links, 0 hard-linked files, 0 odd entries).
# os.walk(D) does not DESCEND into a linked folder, but a linked FILE is listed and copied, and the
# delta FOLDER ITSELF may be a link (os.path.isdir follows links, and os.walk walks a linked top).
#
# THE RULE. Every entry under delta/, the delta folder itself included, must be -- BY LSTAT, which
# does not follow links -- either a plain directory or a plain regular file with exactly one hard
# link, and its real path must lie inside that batch's own delta folder. A symbolic link to a file
# or to a folder, a hard-linked file, a device, a FIFO, a socket, a door, or an entry that cannot
# be lstat'd REFUSES THE WHOLE BATCH, before any byte of any delta file is read or copied. The
# refusal names the entry's ORDINAL in the walk and its KIND, and never a name, a target path or a
# byte of content.
_KINDS = ((0o120000, "a symbolic link"), (0o010000, "a FIFO"), (0o020000, "a character device"),
          (0o060000, "a block device"), (0o140000, "a socket"))


def _kind_of(mode):
    import stat as _st
    if _st.S_ISDIR(mode):
        return "a directory"
    if _st.S_ISREG(mode):
        return "a regular file"
    for bits, name in _KINDS:
        if (mode & 0o170000) == bits:
            return name
    return "an entry of an unknown kind"


# ROUND 4 (verifier PAGECORRPATHV1's R3-3, R3-4, R3-5; conditions L2, M1, M2). THREE WIDENINGS.
#  L2  THE WALK COVERS THE WHOLE BATCH FOLDER, not only delta/. The batch's own non-delta files are
#      read by the landing check, the First L. pass and the end checks, and privacy-fragment.tsv is
#      FOLDED INTO THE MAIN LEDGER at landing. The verifier planted links at privacy-fragment.tsv
#      and holdings/FIRSTL-OWED.tsv: two laws printed the target's third column verbatim, and the
#      First L. pass crashed with the target's SECOND COLUMN in the message. delta/ alone was never
#      the boundary; the batch folder is.
#  M1  A BATCH WHOSE FOLDER IS ITSELF A LINK, OR SITS UNDER ONE, IS REFUSED. Round 3 lstat'd only
#      the delta folder and compared entries against realpath(delta), so a link at or above the
#      batch level was followed and the verifier's D5 LANDED the dummy. The batch folder's real
#      path must equal its own path under its parent.
#  M2  AN UNREADABLE FILE OR FOLDER IS REFUSED BEFORE THE FIRST COPY. Round 3 accepted a mode-000
#      page: the applier copied part of the batch and then crashed, leaving the museum CHANGED
#      (the verifier's D8b). A batch that cannot be read whole is not applied in part.
# THE TWO EXEMPTIONS, MEASURED AND NAMED, AND NARROWED IN ROUND 5 (verifier PAGECORRPATHV1's
# round-4 FAIL). Real batches hold 548 symbolic links and 22 hard-linked files today and every one
# is machinery's own: the links inside folders named .end-checks-scratch (the builders' end checks
# make those symlink farms themselves, they point at other batches, and nothing in the landing
# pipeline reads them), and the 22 top-level CONTINUE.json.* files, the job board's atomic-claim
# links. Widening with no exemption at all would refuse 548 lawful batches. But round 4 wrote both
# exemptions too wide and REOPENED A HOLE THE INSTALLED GUARD HAD CLOSED:
#  P2-a  SKIPPING A FOLDER OF THAT NAME AT ANY DEPTH SKIPPED IT UNDER delta/ TOO. A link at
#        delta/promotions/<wing>/archive/.end-checks-scratch/x.html went unjudged, and round 4's
#        apply-delta then walked in and copied the link's TARGET into the museum -- pages,
#        memorials and shard folders alike, exit 0 with the dummy landed, where the applier
#        installed today refuses all three with exit 4. The exemption is NEVER needed under
#        delta/: of the 256 such folders in real batches, 250 are at the batch top and 6 are
#        directly under build/, holdings/ or scratch/, and NONE is under delta/. So it is now
#        allowed in EXACTLY those places and nowhere else; under delta/, a real folder of that
#        name is walked and judged like any other. "Under build/, holdings/ or scratch/" means the
#        FIRST component of the path below the batch is one of those, at any depth beneath it:
#        measured, the build/ farms sit a level further down, inside a dated .holdings-prev-<stamp>
#        folder the rebuild makes, and a rule that asked for the farm to be a DIRECT child refused
#        2 real landed batches. What is never exempt is the first component being delta/.
#  P2-b  A TOP-LEVEL CLAIM COULD BE HARD-LINKED TO ANY FILE ON THE FILESYSTEM. The applier does not
#        read claims, but the landing check's privacy scan does, and it printed the outside file's
#        deny-term fingerprint -- a read-before-refusal oracle. A claim is now accepted only when
#        EVERY ONE of its links sits in the same batch top: its st_nlink must equal the number of
#        top-level CONTINUE.json* entries of that batch sharing its inode. All 60 claims in real
#        batches, the 22 hard-linked among them, pair only with another claim of their own batch.
_SCRATCH_DIRNAME = ".end-checks-scratch"
# the only parents under which a machinery scratch farm is exempt: the batch top (""), and these
_SCRATCH_PARENTS = ("build", "holdings", "scratch")
_CLAIM_PREFIX = "CONTINUE.json."


_CLAIM_CACHE = {}


def _claim_siblings(batch_dir, st):
    """How many TOP-LEVEL CONTINUE.json* entries of this batch share this file's inode (P2-b).
    A lawful claim's every hard link is one of those, so its st_nlink equals this count; a claim
    linked to anything outside the batch top has a higher st_nlink and is refused. Counted once
    per batch per run and cached: the top level is listed, nothing is opened."""
    key = batch_dir
    counts = _CLAIM_CACHE.get(key)
    if counts is None:
        counts = {}
        try:
            for nm in os.listdir(batch_dir):
                if not nm.startswith("CONTINUE.json"):
                    continue
                try:
                    s2 = os.lstat(os.path.join(batch_dir, nm))
                except OSError:
                    continue
                import stat as _st2
                if _st2.S_ISREG(s2.st_mode):
                    counts[(s2.st_dev, s2.st_ino)] = counts.get((s2.st_dev, s2.st_ino), 0) + 1
        except OSError:
            counts = {}
        _CLAIM_CACHE[key] = counts
    return counts.get((st.st_dev, st.st_ino), 0)


def batch_refusals(batch_dir, limit=200, subdir=None):
    """[(ordinal, kind, reason)] for every entry of a BATCH FOLDER that is not a plain file or a
    plain folder of that batch. An empty list means the batch is plain throughout. Reads no file's
    CONTENT: lstat, listdir and os.access only. `subdir` narrows the walk to one folder under the
    batch (the applier passes "delta"), while the batch folder itself is still judged.
    `limit` caps how many refusals are collected, not how many entries are walked -- one refusal
    already refuses the batch. The ordinal is the entry's place in the walk; the kind is its kind;
    neither the name nor the target nor a byte of content is ever returned."""
    import stat as _st
    out = []
    n = 0
    batch_dir = batch_dir.rstrip(os.sep) or os.sep
    # ---- M1: the batch folder itself, and the path that reaches it
    try:
        st = os.lstat(batch_dir)
    except OSError as e:
        return [(0, "unreadable", "the batch folder could not be read (%s)" % type(e).__name__)]
    if _st.S_ISLNK(st.st_mode):
        return [(0, "a symbolic link",
                 "the batch folder itself is a link; everything under it would be read and "
                 "published from somewhere else")]
    if not _st.S_ISDIR(st.st_mode):
        return [(0, _kind_of(st.st_mode),
                 "the batch folder itself is not a plain directory; nothing under it is read")]
    try:
        rbatch = os.path.realpath(batch_dir)
        parent, base = os.path.split(batch_dir)
        rwant = os.path.join(os.path.realpath(parent or "."), base)
    except OSError as e:
        return [(0, "unreadable", "the batch folder could not be resolved (%s)" % type(e).__name__)]
    if rbatch != rwant:
        return [(0, "a directory",
                 "the batch folder sits under a link: its real path is not its own path under the "
                 "batches root, so what is read is not what the path names")]
    if not os.access(batch_dir, os.R_OK | os.X_OK):
        return [(0, "a directory", "the batch folder cannot be read and searched")]
    root = os.path.join(batch_dir, subdir) if subdir else batch_dir
    if subdir:
        try:
            rst = os.lstat(root)
        except OSError as e:
            return [(0, "unreadable", "the batch's %s folder could not be read (%s)"
                     % (subdir, type(e).__name__))]
        if not _st.S_ISDIR(rst.st_mode):
            return [(0, _kind_of(rst.st_mode),
                     "the batch's %s is not a plain directory; nothing under it is read" % subdir)]
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            names = sorted(os.listdir(d))
        except OSError as e:
            n += 1
            out.append((n, "unreadable", "a folder of the batch could not be listed (%s)"
                        % type(e).__name__))
            if len(out) >= limit:
                return out
            continue
        for name in names:
            p = os.path.join(d, name)
            n += 1
            try:
                est = os.lstat(p)
            except OSError as e:
                out.append((n, "unreadable",
                            "the entry could not be read without following it (%s)" % type(e).__name__))
                if len(out) >= limit:
                    return out
                continue
            kind = _kind_of(est.st_mode)
            if _st.S_ISDIR(est.st_mode):
                # P2-a: the machinery scratch farm is exempt ONLY at the batch top and directly
                # under build/, holdings/ or scratch/ -- never under delta/, and never deeper.
                if name == _SCRATCH_DIRNAME:
                    _rel = os.path.relpath(d, batch_dir)
                    _top = "" if _rel == "." else _rel.split(os.sep)[0]
                    if _top == "" or _top in _SCRATCH_PARENTS:
                        continue
                    # anywhere else (delta/ above all) it is a folder of the batch like any other
                try:
                    rp = os.path.realpath(p)
                except OSError as e:
                    out.append((n, kind, "the entry could not be resolved (%s)" % type(e).__name__))
                    if len(out) >= limit:
                        return out
                    continue
                if not rp.startswith(rbatch + os.sep):
                    out.append((n, kind, "the entry resolves outside this batch's own folder"))
                elif not os.access(p, os.R_OK | os.X_OK):
                    out.append((n, kind, "the folder cannot be read and searched, so the batch "
                                         "cannot be judged or applied whole"))
                else:
                    stack.append(p)
                if len(out) >= limit:
                    return out
                continue
            if not _st.S_ISREG(est.st_mode):
                out.append((n, kind, "a batch carries plain files and plain folders only; this "
                                     "entry is neither, and following it would read or publish "
                                     "something the batch does not hold"))
                if len(out) >= limit:
                    return out
                continue
            # P2-b: a top-level claim file may be hard-linked, but ONLY to its own siblings. Its
            # link count must equal the number of top-level CONTINUE.json* entries of this batch
            # that share its inode; a claim linked to anything else -- any file on the filesystem
            # -- is refused, because the landing check's privacy scan reads claims and printed an
            # outside file's deny-term fingerprint through one.
            claim = (d == batch_dir and name.startswith(_CLAIM_PREFIX)
                     and est.st_nlink == _claim_siblings(batch_dir, est))
            if est.st_nlink > 1 and not claim:
                out.append((n, kind, "the file has more than one hard link, so what it holds is "
                                     "also reachable where no link is visible; a batch carries "
                                     "files of its own"))
                if len(out) >= limit:
                    return out
                continue
            try:
                rp = os.path.realpath(p)
            except OSError as e:
                out.append((n, kind, "the entry could not be resolved (%s)" % type(e).__name__))
                if len(out) >= limit:
                    return out
                continue
            if not rp.startswith(rbatch + os.sep):
                out.append((n, kind, "the entry resolves outside this batch's own folder"))
            elif not os.access(p, os.R_OK):
                out.append((n, kind, "the file cannot be read, so the batch cannot be judged or "
                                     "applied whole; it is never applied in part"))
            if len(out) >= limit:
                return out
    return out


def delta_refusals(delta_dir, limit=200):
    """The delta-only form, kept for a caller that holds the delta path rather than the batch's.
    It judges the batch folder above it too (condition M1): a link at or above the batch level was
    followed in round 3, and the verifier's case landed the dummy through it."""
    d = delta_dir.rstrip(os.sep)
    parent, base = os.path.split(d)
    if base == "delta" and parent:
        return batch_refusals(parent, limit=limit, subdir="delta")
    return batch_refusals(d, limit=limit)


def delta_refusal_line(ordinal, kind, reason):
    """The one wording for an entry refusal. The entry's ordinal and kind; never its name, never a
    target path, never a byte of what it points at."""
    return "batch entry %s (%s): %s" % (ordinal, kind, reason)


batch_refusal_line = delta_refusal_line


def delta_ok(delta_dir):
    """True when a batch's delta (and the batch folder above it) is plain throughout. The cheap
    test a reader calls before it opens or copies anything."""
    return not delta_refusals(delta_dir, limit=1)


def batch_ok(batch_dir):
    """True when a WHOLE batch folder is plain throughout."""
    return not batch_refusals(batch_dir, limit=1)


def refused_ordinals(path, root=None, must_exist=True):
    """The set of row ordinals of `path` the guard refuses, plus True when the WHOLE FILE is
    refused (it will not parse, or it is not a list of rows). A reader that holds this set must
    open NOTHING named by those rows -- and nothing at all when the whole file is refused: a read
    is the leak (verifier PAGECORRPATHV1's F1)."""
    bad, _n = check_file(path, root, must_exist)
    whole = any(i == 0 and v == "" and r.startswith("the corrections file") for i, v, r in bad)
    return {i for i, _v, _r in bad}, whole
