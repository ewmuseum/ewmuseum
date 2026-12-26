#!/usr/bin/env python3
"""apply-shows-merge.py <wave dir> [--check] -- ONE NIGHT, ONE RECORD: the show-merge applier.

THE RULING (the workshop's GAVELS.md, 2026-12-19, MULTI-PART SHOWS READ AS ONE PAGE (OPTION A), the Janitor verbatim:
"I liked the mock up of the multi part show. Let's go with option a"): "the nights filed as two or more show records
differing only by a part number ... are merged to one record a night."

WHY IT EXISTS. merge-batch.py folds CHARACTERS and UNITS, driven by an `identity` row graded presumed-same; a show
row has no `identity` field, so a show had no fold, no survivor rule and no forward of its own. apply-wing-merge.py
folds wings. apply-venues-retire.py (hook c580) retires a venue twin into its survivor from ONE {id, into} row and
writes the forward itself: this file is that shape for shows. Before it, a show could be retired only by a
hand-written <kind>-retire.json (apply-shard-paths.py) whose forward was a SECOND, unlinked file -- and nothing
refused a retire that shipped without one, so every reference to the retired id was left dangling.

THE FILE is delta/data/shows-merge.json, ONE bare name. Envelope: a bare list of rows, or {"merge": [...]}.
Row shape:
  * id      the show row that is merged away (live, in its own wing's data/shards/<wing>/shows.json);
  * into    the surviving show row (live, or minted by the SAME wave's shows-append-*.json, which the window lands
            first); never `id` itself, never an id already retired (an aliases.json `from`), never an id this file
            merges away (NO CHAINS OF FORWARDS);
  * reason  a non-empty string: the reading the merge rests on, in plain words (what the pages or the museum's own
            note say ties the two to one night);
  * part / part_of  optional integers: the retired document's own part number, which orders the evidence the kept
            row gains. Absent means the night was not numbered (a document accessioned twice, two rows on one page,
            a night posted as separate unnumbered segments): the file's own order is then the order.
  * dates_differ  optional non-empty string, REQUIRED where the two rows carry different dates: the reading that
            says why (the one real class is a posting split across the dates its parts were posted on).

WHAT ONE ROW DOES, IN THIS ORDER, IN ONE RUN. The three writes are ONE act: the validation below is all-or-nothing
for the WHOLE file, so a run either does all of it or writes nothing at all.
  1. RE-POINT FIRST, while the retired row is still live. Every reference that names `id` reads `into`:
     data/shards/<wing>/reigns.json `event` and `event_declined.show`; data/rp-catalog.json `show_id`; and ANY other
     string in data/shards/*/*.json or data/*.json that equals `id` (a sweep, counted by its own JSON path, so a
     reference nobody listed is still moved). A show row's OWN `id` is never re-pointed: that row is about to be
     removed. THE BUILT MONOLITHS AND THE INSTRUMENT INDEXES ARE NOT WRITTEN -- data/<kind>.json and data/*-index
     are rebuilt from the shards by build:data at the next preflight, as for every shard applier.
     WHY FIRST: while the row is live every reference is valid; once the sweep is done no reference names `id` at
     all, so the retire in step 3 can never strand one. There is no moment at which a reference points at nothing.
  2. FOLD onto the kept row, in its own shard:
     * EVIDENCE: the retired row's `page` is appended to the kept row's `evidence[]` as {source, note}, in PART
       ORDER, and the retired row's own evidence entries after it. The pages themselves do not move: under Option A
       the part pages STAY as the collected documents, so no served address changes and no forward of an ADDRESS is
       needed (CURATION v142 {#forward-moved-pages} governs a page that moves; none does here).
     * MATCHES: appended after the kept row's own, `order` renumbered 1..n in part order. A match the two rows BOTH
       carry (same entrants, same stipulation) is DROPPED, not doubled: the kept row's own match stands.
     * APPEARANCES: unioned on (who, kind, subtype, capacity, source). A `billed` row keeps its own source.
     * NAME, DATE, VENUE, CITY and NOTES on the kept row are NOT touched: they are the wave's own shows-corrections
       rows, which the window has already landed when this runs (L-WILLLAND reads them against live). This applier
       changes no served free text.
  3. FORWARD, THEN RETIRE, in that order and never the other:
     * data/aliases.json gains {from: id, to: into, note: reason} -- THE FORWARD, the registry's one escape hatch
       (CODEX 9.13 {#slugs-are-identifiers}: a slug never changes; CODEX 9.14: "A merged or retired id is redirected
       in data/aliases.json and every reference repoints. A retirement is executed cleanly or not at all.").
     * then delta/data/shows-retire.json is written, [{id, reason}], and THE HOUSE TOOL IS CALLED on the wave:
       python3 -I <fixers>/apply-shard-paths.py <wave> --fail-on-skip. That tool, and only that tool, removes the
       shard row and records the retired id in the workshop ledger it alone writes. This file never reads, opens or
       names that ledger: it reads the tool's exit code and its printed counts.
     WHY THE FORWARD GOES FIRST: killed between the two, the state is "a live row that already has its forward" --
     harmless, and the next run is idempotent over it. The other order's failure state is "a retired row with no
     forward", which is the dangling state this file exists to make impossible.
  4. ONE WINDOW, NO STATE IN BETWEEN. All of it happens inside window.sh's A3 appliers, in this one process, after
     A3's own shard appends, registry corrections and the *-corrections-*/*-retire/*-delete loop (so a kept row this
     wave mints or corrects is already live) and before the wing merge and A4. repoint-retired.py's later pass
     (preflight ORDER.txt and window.sh B4) finds nothing left to do, because step 1 already did it; it stays the
     backstop for anything a hand retire left behind.

WHAT THE SWEEP DOES NOT MOVE, said plainly: it matches WHOLE STRINGS only. An id that stands INSIDE FREE TEXT --
another show's `notes`, a caption, a match `finish` sentence, an evidence `note` -- is NOT moved, and nothing checks
it: not this tool, not the landing check, not the gate. A longer id that merely begins with a retired one, and a
page path that contains it, are left alone for the same reason, which is what makes the sweep safe to run over
every shard. Where a night's own prose names the record that goes, that is a correction row for the wave to write.

WHAT REFUSES THE WHOLE FILE (exit 1, nothing written, no APPLIED stamp; the window writes <file>.APPLIED on rc 0):
  * a row whose `id` is not a live show row; `into` that is not live AT APPLY TIME (--check alone accepts an
    `into` this wave mints, because the window lands the appends before this block: R1);
  * `into` equal to `id`, already retired, or itself merged away by this file (no chains);
  * an empty or missing `reason`;
  * the two rows on DIFFERENT wings (a night is one wing's), or on different dates without `dates_differ`;
  * A DIFFERING RESULT ON ONE MATCH, read over EVERY PAIR among the kept row and all of that night's going rows,
    not only against the kept one (R3): the same entrants and stipulation with a different `winner_side`,
    `winner`, `result`, `method`, `winners` or `losers`. THAT IS NOT THIS FILE'S TO RECONCILE: the night is
    refused by naming both records and held out for a reading;
  * `evidence` in a shape this tool will not reshape (R2, and ev_entries()' own note);
  * a delta that ALREADY carries a shows-retire.json naming an id this merge file does not (R4), or an id this
    file merges that is already gone with no forward, which means a hand retire landed first;
  * a target that does not sit inside MUSEUM_ROOT's own real tree (a symlink tree is never written through).

ROUND 2 (2026-12-20), after independent verifier SHOWMERGEV1 failed round 1: R1 (a minted-but-absent `into` was
accepted in apply mode, the fold skipped and the row retired anyway), R2 (string `evidence` folded character by
character -- 36 junk entries on a real night), R3 (a differing result between two rows that BOTH go went unseen),
R4 (an existing shows-retire.json was clobbered, and a hand retire of the same id could land first) and the two
minor points are each fixed above and marked with their number. What the verifier's own runs passed in round 1 and
this round does not change: one row in, forward before retire, all-or-nothing validation, 0 dangling across 18
kill points, idempotence, and the kept id never changing.

AND ONE FAULT ROUND 2'S OWN CRASH WALK FOUND, in round 2's own new code: the retire file was written with a plain
open(path, "w"), which TRUNCATES before it writes, so a kill between the two (kill point K4) left a ZERO-BYTE
shows-retire.json. Every invariant still held -- the forward was already on file, nothing dangled, no reference
moved -- but R4's new no-clobber guard then read that empty file, could not parse it, and refused EVERY re-run:
the batch could not converge without a hand fix. Both halves are closed: write_wave_json() writes it atomically
(temp, fsync, one os.replace), and read_wave_rows() reads an EMPTY file as absent, because a zero-byte delta file
is what a crash leaves and never what a hand writes. A non-empty file that will not parse still refuses.
IDEMPOTENT: a row whose `id` is already gone from the shards with aliases.json forwarding it to `into` and no
reference naming it is "already merged" and changes 0. A run that stopped part way re-points what is left, writes
what is missing and goes on.
--check judges and prints PROBLEM lines (rc 1 if any) and writes NOTHING, not even the retire file; there `into` may
be a row the same wave appends. MUSEUM_ROOT, WORKSHOP_ROOT and SCRATCH_ROOT are honoured, so a lane proves this on a
scratch copy of the shards and never on the live tree."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
# The house tool this file calls (apply-shard-paths.py) sits BESIDE it in museum/scripts/fixers; that is the
# production answer and needs no configuration. FIXERS_DIR overrides it for one case only: a lane proving a STAGED
# copy of this file, which by definition does not sit beside its siblings. The override is in the house's own
# path-config doctrine (ops/config.env: "All overridable by environment; no absolute path to any one machine lives
# in any script"), and the proof's manifest carries a GUARD row pinning the live bytes of the tool it reaches.
_FIXERS = _os.environ.get('FIXERS_DIR') or _os.path.dirname(_os.path.abspath(__file__))
import glob
import json
import subprocess
import sys

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
CHECK = "--check" in sys.argv
if len(ARGS) != 1:
    sys.exit("usage: apply-shows-merge.py <wave dir> [--check]")
W = _os.path.abspath(ARGS[0])
D = f"{W}/delta/data"
P = f"{D}/shows-merge.json"
AP = f"{_ROOT}/data/aliases.json"
TAG = "shows-merge"
KINDS = ("characters", "units", "titles", "reigns", "shows", "rps", "awards")
MONO = {k + ".json" for k in KINDS}


def refuse(msg):
    print(f"{TAG}: REFUSED; {msg}; nothing written")
    sys.exit(1)


def own_indent(raw, d):
    nl = "\n" if raw.endswith("\n") else ""
    for ind in (2, 1, 4):
        if json.dumps(d, ensure_ascii=False, indent=ind) + nl == raw:
            return ind, nl
    return None, nl


def inside_root(path):
    root = _os.path.realpath(_ROOT)
    d = _os.path.realpath(_os.path.dirname(path))
    return d == root or d.startswith(root + _os.sep)


def write_atomic(path, obj, ind, nl):
    if not inside_root(path):
        refuse(f"{path} does not sit inside MUSEUM_ROOT's own tree (a symlinked directory); never written through")
    tmp = path + ".shmtmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=ind) + nl)
    try:
        _os.chmod(tmp, _os.stat(path).st_mode & 0o7777)
    except OSError:
        pass
    _os.replace(tmp, path)


def write_wave_json(path, obj):
    """A file in the WAVE's own delta, written atomically. write_atomic() above refuses a path outside
    MUSEUM_ROOT, which the delta is, so this is its sibling for the one file this applier writes there.
    ATOMIC ON PURPOSE (lane SHOWMERGE2 round 2, found by this lane's own crash walk at kill point K4): a plain
    open(path, "w") truncates before it writes, so a kill between the two left a ZERO-BYTE shows-retire.json.
    Every invariant still held -- the forward was already on file and nothing dangled -- but the next run read
    that empty file, could not parse it, and refused: the batch could not converge without a hand fix. A temp
    file and one os.replace() close the window; read_wave_rows() below is the belt to its braces."""
    tmp = path + ".shmtmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
        fh.flush()
        _os.fsync(fh.fileno())
    _os.replace(tmp, path)


def read_wave_rows(path):
    """(rows, problem). An EMPTY file is read as ABSENT, never as a bad hand file: a zero-byte or whitespace-only
    delta file is what a crash leaves, not what a hand writes. A non-empty file that will not parse still
    refuses, because that may be a hand file somebody mangled and this applier must not overwrite it."""
    try:
        raw = open(path, encoding="utf-8").read()
    except OSError as e:
        return None, f"delta/data/{_os.path.basename(path)} cannot be read: {e}"
    if not raw.strip():
        return [], None
    try:
        d = json.loads(raw)
    except Exception:
        return None, (f"delta/data/{_os.path.basename(path)} stands in this delta and does not parse as JSON; "
                      f"this applier will not overwrite a file it cannot read")
    rows = d if isinstance(d, list) else (d.get("retire") if isinstance(d, dict) else None)
    if not isinstance(rows, list):
        return None, (f"delta/data/{_os.path.basename(path)} stands in this delta and does not read as a list of "
                      f"rows")
    return [x for x in rows if isinstance(x, dict)], None


def read_json(path, must_write=True):
    """Read a registry file. THE ROUND-TRIP IS DEMANDED ONLY OF A FILE THIS RUN WOULD WRITE: the sweep in step 1
    reads every data/*.json, and one of them (data/site-config.json, found by lane SHOWMERGE2's own proof) is not
    written at indent 1, 2 or 4, so demanding it of every file read would refuse every merge over an unrelated
    file's formatting. A file that must be written and does not round-trip refuses the run by name, because writing
    it would reformat the whole file."""
    raw = open(path, encoding="utf-8").read()
    d = json.loads(raw)
    ind, nl = own_indent(raw, d)
    if ind is None and must_write:
        refuse(f"{_os.path.relpath(path, _ROOT)} does not round-trip at indent 1, 2 or 4")
    return d, ind, nl


def rows_of(d, key):
    if isinstance(d, list):
        return d
    if isinstance(d, dict) and isinstance(d.get(key), list):
        return d[key]
    return None


def datekey(r):
    dt = (r or {}).get("date")
    return (dt.get("date") if isinstance(dt, dict) else str(dt)) if dt is not None else ""


def msig(m):
    """A match's identity for the duplicate test: who fought, and how the fed staged it."""
    if not isinstance(m, dict):
        return None
    who = []
    if isinstance(m.get("sides"), list):
        for s in m["sides"]:
            who.append(tuple(sorted(x for x in (s or []) if isinstance(x, str))))
    elif isinstance(m.get("participants"), list):
        who = [tuple(sorted(x for x in m["participants"] if isinstance(x, str)))]
    return (tuple(sorted(who)), str(m.get("stipulation") or ""))


def outcome(m):
    return tuple(json.dumps(m.get(k), sort_keys=True) if k in m else None
                 for k in ("winner_side", "winner", "result", "method", "winners", "losers"))


def asig(a):
    if not isinstance(a, dict):
        return json.dumps(a, sort_keys=True)
    return (a.get("who"), a.get("kind"), a.get("subtype"), a.get("capacity"), a.get("source"))


def ev_entries(row, rid):
    """R2 (verifier SHOWMERGEV1, night N0040): `evidence` IS NOT ALWAYS A LIST OF OBJECTS, so it is never iterated
    blind -- a 324-character string folded character by character gave one kept row 36 single-character entries.
    THE SHAPES, counted over the live shards before this was written (20,554 show rows, 8,080 carrying evidence):
    the outer value is a list 8,067 times and a bare STRING 13 times; an entry inside a list is an object 16,295
    times, always with exactly the two keys `source` and `note`, and a bare string 8 times; 21 strings in all, the
    longest 357 characters. So: an object entry is carried AS IT STANDS; a string -- the outer value or an entry --
    is carried as ONE entry in the house form, {source: the row's own page, note: the string}, because that page is
    where the receipt was read; a row whose string evidence has NO page to attribute it to is refused rather than
    reshaped, and so is any other shape. The refusal is raised in validation, not here."""
    ev = row.get("evidence")
    if ev is None:
        return []
    page = row.get("page")
    if isinstance(ev, str):
        return [{"source": page, "note": ev}] if page else []
    out = []
    for e in ev:
        if isinstance(e, dict):
            out.append(e)
        elif isinstance(e, str) and page:
            out.append({"source": page, "note": e})
    return out


def ev_problem(row, rid):
    """The shapes ev_entries() refuses, judged before the first write."""
    ev = row.get("evidence")
    if ev is None or isinstance(ev, list) and all(isinstance(e, (dict, str)) for e in ev):
        if isinstance(ev, list) and any(isinstance(e, str) for e in ev) and not row.get("page"):
            return (f"{rid}: an entry of its `evidence` is a bare string and the row has no `page` to attribute it "
                    f"to; this tool will not invent a source -- give the entry the house {{source, note}} shape "
                    f"first")
        return None
    if isinstance(ev, str):
        return None if row.get("page") else (
            f"{rid}: its `evidence` is a bare string and the row has no `page` to attribute it to; this tool will "
            f"not invent a source -- give it the house {{source, note}} shape first")
    return (f"{rid}: its `evidence` is a {type(ev).__name__}, which is neither a list nor a string; this tool "
            f"carries only the shapes the live shards hold")


# ------------------------------------------------------------------ the wave's own file
if not _os.path.exists(P):
    print(f"{TAG}: no delta/data/shows-merge.json in {_os.path.basename(W)}; nothing to do")
    sys.exit(0)
merge = rows_of(json.loads(open(P, encoding="utf-8").read()), "merge")
if merge is None:
    refuse("shows-merge.json is a bare list of rows, or {\"merge\": [...]}")

# ------------------------------------------------------------------ the live registry, held once, written once
FILES = {}                       # path -> [object, indent, newline, dirty]
for kind in KINDS:
    for p in sorted(glob.glob(f"{_ROOT}/data/shards/*/{kind}.json")):
        d, ind, nl = read_json(p)
        FILES[p] = [d, ind, nl, False]
# data/*.json is swept ONE FILE AT A TIME in step 1, not held: documents.json alone is tens of megabytes and
# holding the whole of data/ beside the shards would cost gigabytes on a box that runs this inside a landing window.
LOOSE = [p for p in sorted(glob.glob(f"{_ROOT}/data/*.json"))
         if _os.path.basename(p) not in MONO and not _os.path.basename(p).endswith("-index.json")
         and _os.path.basename(p) != "aliases.json"]

SHOWSHARD = {p for p in FILES if p.endswith("/shows.json") and "/data/shards/" in p}
where = {}
for p in SHOWSHARD:
    for r in FILES[p][0] if isinstance(FILES[p][0], list) else []:
        if isinstance(r, dict) and isinstance(r.get("id"), str):
            where[r["id"]] = p


def live(i):
    p = where.get(i)
    if not p:
        return None
    for r in FILES[p][0]:
        if isinstance(r, dict) and r.get("id") == i:
            return r
    return None


minted = set()
for f in sorted(glob.glob(f"{D}/shows-append-*.json")) + sorted(glob.glob(f"{D}/shards/*/shows.json")):
    try:
        for r in (rows_of(json.loads(open(f, encoding="utf-8").read()), "shows") or []):
            if isinstance(r, dict) and isinstance(r.get("id"), str):
                minted.add(r["id"])
    except Exception:
        pass

adoc, aind, anl = read_json(AP)
alias_rows = rows_of(adoc, "aliases")
if alias_rows is None:
    refuse("data/aliases.json is not the shape this tool knows")
alias_to = {a.get("from"): a.get("to") for a in alias_rows if isinstance(a, dict)}
alias_from = set(alias_to)

# ------------------------------------------------------------------ validate: all or nothing
probs = []
going = {str(r.get("id")) for r in merge if isinstance(r, dict) and r.get("id")}
seen = set()
groups = {}                      # kept id -> the ids of that night's going rows, for the result guard

# R4 (verifier SHOWMERGEV1, built cases C4 and C6): A shows-retire.json ALREADY IN THE DELTA IS NEVER CLOBBERED.
# The old code wrote that file from scratch at step 3b, so a hand-written retire row in the same batch was lost
# (C4); and worse, the window's own *-retire loop (window.sh A3, before this applier) lands a hand row naming an id
# this file also merges, so the row is gone by the time this applier reads live, the merge then refuses with "no
# live show row", and the id is left retired with NO FORWARD and its references dangling (C6). Both are refused
# here, before the first write: a wave writes its nights EITHER as shows-merge.json rows OR as a hand retire, never
# as both.
RETF = f"{D}/shows-retire.json"
RET_OWN = []                     # rows already in that file, kept and merged into, never clobbered
if _os.path.exists(RETF):
    _hand, _hand_prob = read_wave_rows(RETF)
    if _hand_prob:
        probs.append(_hand_prob)
    else:
        RET_OWN = _hand
        _foreign = sorted({str(x.get("id")) for x in RET_OWN if x.get("id") and str(x["id"]) not in going})
        if _foreign:
            probs.append(f"delta/data/shows-retire.json already stands in this delta and retires "
                         f"{len(_foreign)} id(s) this merge file does not name, the first being {_foreign[0]}. "
                         f"This applier writes that file and merges into it, but it will not carry a hand "
                         f"retire it cannot forward: give that id its own aliases-additions row, or write it as "
                         f"a shows-merge row")
for n, r in enumerate(merge, 1):
    at = f"row {n}"
    if not isinstance(r, dict):
        probs.append(f"{at}: not an object")
        continue
    i, into, why = r.get("id"), r.get("into"), r.get("reason")
    if not isinstance(i, str) or not i:
        probs.append(f"{at}: needs a string id")
        continue
    at = f"row {n} ({i})"
    if i in seen:
        probs.append(f"{at}: the same id is merged away twice in this file")
        continue
    seen.add(i)
    if not isinstance(why, str) or not why.strip():
        probs.append(f"{at}: needs a non-empty reason, in plain words")
    if not isinstance(into, str) or not into:
        probs.append(f"{at}: needs a string into")
        continue
    if into == i:
        probs.append(f"{at}: into is the row itself")
        continue
    if into in going:
        probs.append(f"{at}: into is an id this same file merges away -- no chains of forwards; point both "
                     f"at the record that is kept")
        continue
    if into in alias_from:
        probs.append(f"{at}: into is itself retired (data/aliases.json forwards it to {alias_to.get(into)!r}); "
                     f"name the surviving record")
        continue
    a, b = live(i), live(into)
    if a is None:
        if alias_to.get(i) == into:
            continue             # already merged: idempotent, nothing to judge
        # R4's second half (verifier SHOWMERGEV1, built case C6): the row is GONE and has no forward to `into`.
        # The window's own *-retire loop runs before this block, so a hand retire naming this id landed first and
        # left it dangling. Say exactly that, rather than the bare "no live show row" the old code printed.
        if i in alias_from:
            probs.append(f"{at}: this id is already retired and data/aliases.json forwards it to "
                         f"{alias_to.get(i)!r}, not to {into!r}")
        elif any(isinstance(x, dict) and str(x.get("id")) == i for x in RET_OWN):
            probs.append(f"{at}: this id is ALREADY GONE from the shards WITH NO FORWARD, and this delta's own "
                         f"shows-retire.json names it: a hand retire landed first (the window's *-retire loop "
                         f"runs before this applier). Nothing here can forward it now -- the id must be restored "
                         f"or forwarded by hand before this merge can run")
        else:
            probs.append(f"{at}: no live show row carries this id, and nothing forwards it")
        continue
    if b is None:
        # R1 (verifier SHOWMERGEV1, built case C3): in APPLY mode `into` must be LIVE. A kept row the wave only
        # MINTS is accepted by --check -- which the window runs before it lands this wave's shows-append-*.json --
        # and is live by the time the applier itself runs, because window.sh A3 lands the appends first and the
        # merge block sits after them. Accepting a minted-but-absent `into` in apply mode skipped the fold and
        # retired the row anyway: the forward then pointed at an id that did not exist and the night's matches and
        # appearances were lost.
        if CHECK and into in minted:
            continue
        probs.append(f"{at}: into {into!r} is not a live show row"
                     + (" (this wave mints it; the window lands its shows-append first, so it is live when this "
                        "applier runs -- if it is not, the append did not land and the merge must wait)"
                        if into in minted else " and is not minted by this wave"))
        continue
    if a.get("promotion") != b.get("promotion"):
        probs.append(f"{at}: the two rows are on different wings ({a.get('promotion')!r} and "
                     f"{b.get('promotion')!r}); a night is one wing's")
        continue
    if datekey(a) != datekey(b) and not (isinstance(r.get("dates_differ"), str) and r["dates_differ"].strip()):
        probs.append(f"{at}: the two rows carry different dates ({datekey(a)!r} and {datekey(b)!r}); a posting "
                     f"split across its parts' own posting dates says so with \"dates_differ\": \"<the "
                     f"reading>\", and the kept row keeps the first part's date")
        continue
    for _r, _rid in ((a, i), (b, into)):
        _ep = ev_problem(_r, _rid)
        if _ep:
            probs.append(f"{at}: {_ep}")
    groups.setdefault(into, []).append(i)

# R3 (verifier SHOWMERGEV1, built case C2): THE RESULT GUARD READS EVERY PAIR, not only each gone row against the
# kept one. Two rows that BOTH go can carry one match with different winners; the old guard never compared them, so
# one result was kept and the other dropped without a word. Every pair among the kept row and all of that night's
# going rows is compared, in file order, and a difference refuses the night by naming both rows.
for into, gs in sorted(groups.items()):
    members = [into] + gs
    sigs = {}
    for mid in members:
        r = live(mid)
        if r is None:
            continue
        for m in (r.get("matches") or []):
            s = msig(m)
            if not s:
                continue
            if s in sigs:
                other, om = sigs[s]
                if outcome(m) != outcome(om):
                    probs.append(f"night kept as {into}: records {other} and {mid} carry ONE match (same entrants, "
                                 f"same stipulation) with a DIFFERING RESULT. This tool does not reconcile a "
                                 f"result: hold the night out and have it read")
            else:
                sigs[s] = (mid, m)

if probs:
    for p_ in probs:
        print(f"PROBLEM {TAG}: {p_}")
    if CHECK:
        print(f"{TAG}: --check, {len(probs)} problem(s), nothing written")
        sys.exit(1)
    refuse(f"{len(probs)} bad row(s)")
if CHECK:
    print(f"{TAG}: --check, {len(merge)} row(s) check out against live; nothing written")
    sys.exit(0)

todo = [r for r in merge if live(str(r["id"])) is not None]
order = sorted(todo, key=lambda r: (r.get("part") if isinstance(r.get("part"), int) else 99,
                                    todo.index(r)))
FWD = {str(r["id"]): str(r["into"]) for r in order}
if not FWD:
    # Minor (verifier SHOWMERGEV1): a re-run with every row already gone used to return here WITHOUT calling the
    # house tool, so an id that went in a run killed before step 3b could be missing from the record that tool
    # keeps. Every row is forwarded by now (validation proved it above), so nothing dangles; but the retire file
    # is written and the house tool called all the same, so the record is complete. It is idempotent there: "a
    # retire of an absent id is skipped".
    _ret_rows = [x for x in RET_OWN if isinstance(x, dict)]
    _ret_have = {str(x.get("id")) for x in _ret_rows if x.get("id")}
    for r in merge:
        if str(r["id"]) not in _ret_have:
            _ret_rows.append({"id": str(r["id"]), "reason": str(r.get("reason", "")).strip()})
            _ret_have.add(str(r["id"]))
    write_wave_json(RETF, _ret_rows)
    pr0 = subprocess.run([sys.executable, "-I", f"{_FIXERS}/apply-shard-paths.py", W, "--fail-on-skip"],
                         capture_output=True, text=True, env=dict(_os.environ))
    for ln in (pr0.stdout or "").splitlines():
        print(f"    {ln}")
    print(f"{TAG}: every row is already merged; 0 changed (the retired-id record was re-offered to the house tool, "
          f"which exited {pr0.returncode})")
    sys.exit(0 if pr0.returncode == 0 else 1)

# ------------------------------------------------------------------ 1. RE-POINT FIRST, in place
moved = {}


def walk(x, path, own_id_key=False):
    """Replace, IN PLACE, every string equal to a merged-away id. A show row's own `id` is left alone."""
    if isinstance(x, dict):
        for k, v in list(x.items()):
            if own_id_key and k == "id":
                continue
            if isinstance(v, str):
                if v in FWD:
                    x[k] = FWD[v]
                    key = path + "." + k
                    moved[key] = moved.get(key, 0) + 1
            else:
                walk(v, path + "." + k)
    elif isinstance(x, list):
        for n, v in enumerate(x):
            if isinstance(v, str):
                if v in FWD:
                    x[n] = FWD[v]
                    key = path + "[]"
                    moved[key] = moved.get(key, 0) + 1
            else:
                walk(v, path + "[]")


for p, box in FILES.items():
    before = sum(moved.values())
    rel = _os.path.relpath(p, _ROOT)
    if p in SHOWSHARD and isinstance(box[0], list):
        for r in box[0]:
            walk(r, rel + "[]", own_id_key=True)
    else:
        walk(box[0], rel)
    if sum(moved.values()) != before:
        box[3] = True
# the loose data/*.json, one at a time, read -> walk -> write if changed -> released. Only a file this run really
# changes has to round-trip (read_json's own note).
for p in LOOSE:
    before = sum(moved.values())
    d, ind, nl = read_json(p, must_write=False)
    walk(d, _os.path.relpath(p, _ROOT))
    if sum(moved.values()) != before:
        if ind is None:
            refuse(f"{_os.path.relpath(p, _ROOT)} carries a reference to a merged-away id but does not round-trip "
                   f"at indent 1, 2 or 4; writing it would reformat the whole file")
        write_atomic(p, d, ind, nl)
    del d
print(f"{TAG}: step 1 re-pointed {sum(moved.values())} reference(s) at {len(moved)} field path(s)"
      + ("; " + "; ".join(f"{k}={v}" for k, v in sorted(moved.items())[:12]) if moved else ""))

chain = 0
for a in alias_rows:
    if isinstance(a, dict) and a.get("to") in FWD:
        a["to"] = FWD[a["to"]]
        chain += 1
print(f"{TAG}: step 1 re-pointed {chain} earlier forward(s) that pointed into a record merged away now")

# ------------------------------------------------------------------ 2. FOLD onto the kept row
folded = {"evidence": 0, "matches": 0, "matches_dropped": 0, "appearances": 0}
for r in order:
    i, into = str(r["id"]), str(r["into"])
    a, b = live(i), live(into)
    if a is None or b is None:
        continue
    ev = ev_entries(b, into)
    if a.get("page"):
        note = (f"Part {r['part']} of {r['part_of']}, as posted." if r.get("part") and r.get("part_of")
                else (f"Part {r['part']}, as posted." if r.get("part") else "As posted."))
        if not any(isinstance(e, dict) and e.get("source") == a["page"] for e in ev):
            ev.append({"source": a["page"], "note": note})
            folded["evidence"] += 1
    for e in ev_entries(a, i):
        if e not in ev:
            ev.append(e)
            folded["evidence"] += 1
    if ev:
        b["evidence"] = ev
    bysig = {}
    for m in (b.get("matches") or []):
        s = msig(m)
        if s:
            bysig[s] = m
    ms = list(b.get("matches") or [])
    for m in (a.get("matches") or []):
        s = msig(m)
        if s and s in bysig:
            folded["matches_dropped"] += 1
            continue
        ms.append(m)
        if s:
            bysig[s] = m
        folded["matches"] += 1
    for k, m in enumerate(ms, 1):
        if isinstance(m, dict) and "order" in m:
            m["order"] = k
    if ms:
        b["matches"] = ms
    have = {asig(x) for x in (b.get("appearances") or [])}
    aps = list(b.get("appearances") or [])
    for x in (a.get("appearances") or []):
        if asig(x) not in have:
            aps.append(x)
            have.add(asig(x))
            folded["appearances"] += 1
    if aps:
        b["appearances"] = aps
    FILES[where[i]][3] = True
    FILES[where[into]][3] = True
print(f"{TAG}: step 2 folded onto the kept rows: {folded}")

# every file this run touched, written once, atomically, in its own indent
wrote = 0
for p, box in FILES.items():
    if box[3]:
        write_atomic(p, box[0], box[1], box[2])
        wrote += 1
print(f"{TAG}: step 1+2 wrote {wrote} registry file(s)")

# ------------------------------------------------------------------ 3a. FORWARD
added = 0
for r in order:
    i, into = str(r["id"]), str(r["into"])
    if i in alias_from:
        continue
    alias_rows.append({"from": i, "to": into, "note": str(r.get("reason", "")).strip()})
    added += 1
write_atomic(AP, adoc, aind, anl)
print(f"{TAG}: step 3a wrote {added} forward(s) into data/aliases.json, and {chain} re-pointed earlier forward(s)")

# ------------------------------------------------------------------ 3b. RETIRE, by the house tool
# R4: MERGE INTO the retire file, never clobber it. Rows already there keep their place and their own reason; a
# row of this run is appended only where its id is not there yet.
_ret_rows = [x for x in RET_OWN if isinstance(x, dict)]
_ret_have = {str(x.get("id")) for x in _ret_rows if x.get("id")}
for r in order:
    if str(r["id"]) not in _ret_have:
        _ret_rows.append({"id": str(r["id"]), "reason": str(r.get("reason", "")).strip()})
        _ret_have.add(str(r["id"]))
write_wave_json(RETF, _ret_rows)
cmd = [sys.executable, "-I", f"{_FIXERS}/apply-shard-paths.py", W, "--fail-on-skip"]
print(f"{TAG}: step 3b calling the house tool that records a retired id: apply-shard-paths.py")
pr = subprocess.run(cmd, capture_output=True, text=True, env=dict(_os.environ))
for ln in (pr.stdout or "").splitlines():
    print(f"    {ln}")
for ln in (pr.stderr or "").splitlines()[:6]:
    print(f"    ! {ln}")
if pr.returncode != 0:
    # The old wording said the rows were "still live", which is false after a partial retire (the verifier's P5
    # killed the house tool with 1 of 3 rows removed). Say what is actually true, which is the thing that matters:
    # every forward is already on file, so whichever rows went are forwarded and nothing dangles either way.
    _still = sum(1 for r in order if live(str(r["id"])) is not None)
    print(f"{TAG}: the house retire tool exited {pr.returncode}. {added} forward(s) were already written before it "
          f"was called, so every id it removed is forwarded and nothing dangles; {_still} of {len(order)} row(s) "
          f"are still live. Re-run this applier, which is idempotent, once that is fixed")
    sys.exit(1)
print(f"{TAG}: {len(order)} night record(s) merged away, {added} forward(s) written, "
      f"{sum(moved.values()) + chain} reference(s) re-pointed")
