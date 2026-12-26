#!/usr/bin/env python3
"""samename-review-list.py --window LABEL --applied "wave-a wave-b"   (window step B0, D998 a; lane SAMELAND1, round 9, 2026-11-26)

THE RULING IN ITS SMALL FORM (the coordinator's decision of round 9, one word undoes it: SAMENAME_LETTHROUGH=0): NOTHING IS WRITTEN ON
ANY RECORD. land-check.py's identity guard lets a same-name pair through when the other record is in another wing, the match is on the
name alone and the gate would pass, and writes the pair to a per-wave HAND-OVER file outside the wave dir:
    SAMENAME_HANDOVER_DIR (default WORKSHOP/ops-scratch/samename-letthrough)/<wave dir name>.tsv
    tab separated, header: wave  new_id  kind  new_wing  other_id  other_wing  label  form
This step appends one row per pair to the workshop review list (NOT museum data, never read by the build or the gate):
    SAMENAME_REVIEW_LIST (default WORKSHOP/desk/samename-review.tsv)
    header: date  window  wave  new_id  other_id  new_wing  other_wing  name  state
    wave = sha1[:8] of the wave dir name; name = sha1[:8] of the shared name (lower case, trimmed); state = "unread"
and writes NOTHING else, anywhere: no shard, no record, no museum file. The list is appended by a temp copy and an os.replace (mv); a pair
already on the list (same new id and other id) is not added again. A hand-over file is acted on only for a wave this window applied
(--applied "names") or whose wave dir carries the APPLIED marker (R8-3: a file left behind by a failed run is claimed by the next run).
A claimed file moves to <dir>/applied/ and is processed from there; when its pairs are on the list it moves to <dir>/done/ (mv, never rm,
a name that exists is never overwritten, two files for one wave merge their rows).
A failed claim or a failed list write prints ONE fixed line (no id, no name) and exits 4; the hand-over file stays for the next run.
EXIT: 0 ok (nothing to do counts); 3 a malformed row skipped (counted); 4 a claim or the list write failed (files kept for the next run).
SAMENAME_LETTHROUGH=0 -> does nothing, prints nothing. Prints counts only.
"""
import datetime, glob, hashlib, os, re, shutil, sys

ROOT = os.environ.get("MUSEUM_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKSHOP = os.environ.get("WORKSHOP_ROOT") or os.path.join(os.path.dirname(ROOT), "archive")
SCRATCH = os.environ.get("SCRATCH_ROOT") or os.path.join(WORKSHOP, "ops-scratch")
HAND = os.environ.get("SAMENAME_HANDOVER_DIR") or os.path.join(SCRATCH, "samename-letthrough")
LIST = os.environ.get("SAMENAME_REVIEW_LIST") or os.path.join(WORKSHOP, "desk", "samename-review.tsv")
HEAD = "wave\tnew_id\tkind\tnew_wing\tother_id\tother_wing\tlabel\tform"
LHEAD = "date\twindow\twave\tnew_id\tother_id\tnew_wing\tother_wing\tname\tstate"
SAFE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
AP = os.path.join(HAND, "applied")
DONE = os.path.join(HAND, "done")
STAMP = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")

if os.environ.get("SAMENAME_LETTHROUGH", "1") == "0":
    sys.exit(0)
window = ""
if "--window" in sys.argv[1:]:
    i = sys.argv.index("--window")
    window = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
applied = set()
if "--applied" in sys.argv[1:]:
    i = sys.argv.index("--applied")
    applied = {x for x in re.split(r"[\s,]+", sys.argv[i + 1] if i + 1 < len(sys.argv) else "") if x}
if not os.path.isdir(HAND):
    sys.exit(0)


def sha8(t): return hashlib.sha1(t.encode("utf-8")).hexdigest()[:8]


def uniq(path):                              # a name that exists is never overwritten
    if not os.path.exists(path):
        return path
    k = 1
    while os.path.exists("%s.%d" % (path, k)):
        k += 1
    return "%s.%d" % (path, k)


def trees():                                 # the wave tree dirs, as land-check.py reads them (WAVE_TREES env, else ops/config.env)
    t = os.environ.get("WAVE_TREES")
    if t is None:
        try:
            m = re.search(r'WAVE_TREES="\$\{WAVE_TREES:-(.*?)\}"', open(os.path.join(ROOT, "ops", "config.env"), encoding="utf-8").read(), re.S)
            t = m.group(1) if m else ""
        except Exception:
            t = ""
    return [os.path.join(WORKSHOP, x.strip()) for x in t.split("\n") if x.strip()]


def marked(name):
    return any(os.path.exists(os.path.join(td, name, "APPLIED")) for td in trees())


def claim(f):
    """mv a main-dir file into applied/. A file already waiting there is never overwritten: rows of both are merged (deduped) by temp +
    replace, both originals are kept whole in done/."""
    os.makedirs(AP, exist_ok=True)
    tgt = os.path.join(AP, os.path.basename(f))
    if not os.path.exists(tgt):
        os.replace(f, tgt)
        return
    a = open(tgt, encoding="utf-8").read().split("\n"); b = open(f, encoding="utf-8").read().split("\n")
    seen = set(); out = [HEAD]
    for ln in a + b:
        if ln.strip() and ln != HEAD and ln not in seen:
            seen.add(ln); out.append(ln)
    os.makedirs(DONE, exist_ok=True)
    shutil.copy2(tgt, uniq(os.path.join(DONE, os.path.basename(f) + "." + STAMP + ".waiting")))
    t = tgt + "." + str(os.getpid()) + ".tmp"
    open(t, "w", encoding="utf-8").write("\n".join(out) + "\n")
    os.replace(t, tgt)
    os.replace(f, uniq(os.path.join(DONE, os.path.basename(f) + "." + STAMP + ".claimed")))


nclaim_err = 0
for f in sorted(glob.glob(os.path.join(HAND, "*.tsv"))):
    nm = os.path.basename(f)[:-4]
    if nm in applied or marked(nm):
        try:
            claim(f)
        except Exception:
            nclaim_err += 1
if nclaim_err:
    print("samename-review-list: %d hand-over file(s) could not be claimed into applied/; they stay where they are and the next run retries them" % nclaim_err)
files = sorted(glob.glob(os.path.join(AP, "*.tsv"))) if os.path.isdir(AP) else []
if not files:
    sys.exit(4 if nclaim_err else 0)

N = {"files": len(files), "rows": 0, "malformed": 0, "listed": 0, "dup": 0, "moved": 0}
pairs = []                                   # (file, list row tuple)
for f in files:
    try:
        lines = open(f, encoding="utf-8").read().split("\n")
    except Exception:
        nclaim_err += 1
        continue
    if not lines or lines[0] != HEAD:
        N["malformed"] += 1
        pairs.append((f, None))
        continue
    for ln in lines[1:]:
        if not ln.strip():
            continue
        c = ln.split("\t")
        N["rows"] += 1
        if (len(c) != 8 or not all(c[i].strip() for i in (0, 1, 2, 3, 4, 5, 7)) or c[2] not in ("characters", "units")
                or c[7] not in ("c109", "c134") or not SAFE.match(c[3]) or not SAFE.match(c[5]) or c[1] == c[4] or c[3] == c[5]):
            N["malformed"] += 1
            continue
        pairs.append((f, (datetime.date.today().isoformat(), window, sha8(c[0]), c[1], c[4], c[3], c[5], sha8(c[6].strip().lower()), "unread")))

# ---- the list: pairs already on it are not added again; one append by temp copy + replace
have = set()
old = ""
try:
    if os.path.isfile(LIST):
        old = open(LIST, encoding="utf-8").read()
        for ln in old.split("\n")[1:]:
            c = ln.split("\t")
            if len(c) >= 5:
                have.add((c[3], c[4]))
except Exception:
    print("samename-review-list: the review list could not be read; nothing written, the hand-over files stay for the next run")
    sys.exit(4)
new = []
for f, r in pairs:
    if r is None:
        continue
    if (r[3], r[4]) in have:
        N["dup"] += 1
        continue
    have.add((r[3], r[4])); new.append(r)
if new:
    try:
        os.makedirs(os.path.dirname(LIST), exist_ok=True)
        body = old if old.strip() else LHEAD + "\n"
        if not body.endswith("\n"):
            body += "\n"
        t = LIST + "." + str(os.getpid()) + ".tmp"
        with open(t, "w", encoding="utf-8") as h:
            h.write(body + "".join("\t".join(x) + "\n" for x in new))
        os.replace(t, LIST)
        N["listed"] = len(new)
    except Exception:
        print("samename-review-list: the review list could not be written; nothing was written, the hand-over files stay for the next run")
        sys.exit(4)

# ---- every pair is on the list: the files move to done/ (mv, never rm)
for f in files:
    try:
        os.makedirs(DONE, exist_ok=True)
        os.replace(f, uniq(os.path.join(DONE, os.path.basename(f) + "." + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))))
        N["moved"] += 1
    except Exception:
        nclaim_err += 1
print("samename-review-list: %d hand-over file(s), %d row(s): %d listed, %d already on the list, %d malformed skipped, %d file(s) set aside" %
      (N["files"], N["rows"], N["listed"], N["dup"], N["malformed"], N["moved"]))
sys.exit(4 if nclaim_err else (3 if N["malformed"] else 0))
