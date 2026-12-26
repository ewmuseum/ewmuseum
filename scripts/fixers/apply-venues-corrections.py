#!/usr/bin/env python3
"""apply-venues-corrections.py <venues-corrections.json> [--check] -- the venues registry's CORRECTIONS applier (hook c439, 2026-10-21;
board card venue-aka-corrections-applier).

apply-venues-append.py (hook c325) is append-only by id and REFUSES any change to a venue row on file, and no corrections applier
existed, so a name a card prints for a building already on file (Time Warner Cable Arena = charlotte-bobcats-arena, Xcel Center =
xcel-energy-center) could not be added as an aka, and the next card printing it stayed unmapped (fix-venue-ids.py matches a
printed venue to a row's name or aka, by equality only).

The file is delta/data/venues-corrections.json, ONE bare name (a name with a -<x> suffix belongs to the *-corrections-* readers,
apply-shard-paths.py and apply-characters-corrections.py, which would not know a venue). Row shape, the other *-corrections
appliers' old/new contract: {id, field, old, new, evidence}.
  * id    a data/venues.json row on file;
  * field "aka" or "notes" (nothing else of a venue row is corrected here: its id, name, kind, place, coordinates and QID are
          rulings made by hand);
  * old   the live value, byte for byte (an absent key reads as null, and null and [] are the same "no aka yet"); a row whose
          live value is neither `old` nor already `new` is a stale premise and REFUSES the file (a correction whose premise
          changed is a ruling to re-take, not a write to force);
  * new   for aka, the WHOLE new list of {name, era?} (the append applier's shape rules), which must keep every `old` entry
          unchanged and may only ADD; its names may not repeat inside the list nor equal (normalised the way fix-venue-ids.py
          does) another venue's name or aka, or this row's own name: a name alone is never an identity. For notes, a non-empty
          string;
  * evidence  a non-empty string: the card or reading the correction rests on.
  * IDEMPOTENT: a row whose live value already equals `new` is left alone (a second run changes 0).
  * ONE bad row refuses the WHOLE file (exit 1, nothing written, no APPLIED stamp), the append applier's way; the window writes
    <file>.APPLIED on rc 0.
  * Written in the file's OWN indent, found by round trip at write time (a file that does not round-trip is refused), by an atomic
    rename. MUSEUM_ROOT is honoured.
  * --check judges and prints PROBLEM lines (rc 1 if any), writing nothing. In --check a row may name a venue the SAME wave's
    venues-append*.json adds (the window lands the append first).
Envelope: a bare list of rows, or {"corrections": [...]}."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import glob, json, re, sys

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
CHECK = "--check" in sys.argv
USAGE = "usage: apply-venues-corrections.py <venues-corrections.json> [--check]"
if len(ARGS) != 1 or _os.path.basename(ARGS[0]) != "venues-corrections.json":
    sys.exit(USAGE)
P = ARGS[0]
BASE = _os.path.basename(P)
M = f"{_ROOT}/data/venues.json"
FIELDS = ("aka", "notes")
YEAR = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


def refuse(msg):
    print(f"venues-corrections: REFUSED; {msg}; nothing written")
    sys.exit(1)


def norm(s):
    """fix-venue-ids.py's norm(): the way a printed name is compared to a row's name or aka."""
    s = (s or '').strip().lower().replace('&', ' and ')
    s = re.sub(r'[^a-z0-9]+', ' ', s).strip()
    return re.sub(r'^the ', '', s)


def own_indent(raw, d):
    for ind in (2, 1, 4):
        if json.dumps(d, ensure_ascii=False, indent=ind) + "\n" == raw:
            return ind
    return None


def aka_shape(at, aka):
    out = []
    if not isinstance(aka, list) or not aka:
        return [f"{at}: new aka is a non-empty array of {{name, era?}}"]
    for j, a in enumerate(aka):
        if not isinstance(a, dict) or not isinstance(a.get("name"), str) or not a["name"].strip():
            out.append(f"{at}: aka[{j}] is {{name, era?}} with a non-empty name")
            continue
        for k in sorted(set(a) - {"name", "era"}):
            out.append(f"{at}: aka[{j}] field {k!r} is not one of name|era")
        era = a.get("era")
        if era is not None:
            if not isinstance(era, dict):
                out.append(f"{at}: aka[{j}].era is {{from?, to?}}")
            else:
                for k in ("from", "to"):
                    if era.get(k) is not None and not YEAR.match(str(era[k])):
                        out.append(f"{at}: aka[{j}].era.{k} is YYYY, YYYY-MM or YYYY-MM-DD")
                for k in sorted(set(era) - {"from", "to"}):
                    out.append(f"{at}: aka[{j}].era field {k!r} is not one of from|to")
    return out


raw = open(M, encoding="utf-8").read() if _os.path.exists(M) else refuse("data/venues.json is absent (hook c321 creates it)")
d = json.loads(raw)
rows = d.get("venues") if isinstance(d, dict) else None
if not isinstance(rows, list):
    refuse("data/venues.json is not {..., \"venues\": [...]}")
by = {r.get("id"): r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)}
if CHECK:   # the same wave's venues-append*.json lands first in the window
    for f in sorted(glob.glob(_os.path.join(_os.path.dirname(_os.path.abspath(P)), "venues-append*.json"))):
        try:
            a = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        a = a.get("venues") if isinstance(a, dict) else a
        for r in a if isinstance(a, list) else []:
            if isinstance(r, dict) and isinstance(r.get("id"), str) and r["id"] not in by:
                by[r["id"]] = r

try:
    new = json.load(open(P, encoding="utf-8"))
except Exception as e:
    refuse(f"{BASE} does not parse ({type(e).__name__})")
new = new.get("corrections") if isinstance(new, dict) else new
if not isinstance(new, list) or not new:
    refuse(f"{BASE} is neither a non-empty list of rows nor {{\"corrections\": [...]}}")

# every name and aka on file (normalised) -> the venue ids that carry it, for the identity guard
names = {}
for vid, v in by.items():
    for n in [v.get("name")] + [a.get("name") for a in (v.get("aka") or []) if isinstance(a, dict)]:
        if norm(n):
            names.setdefault(norm(n), set()).add(vid)

probs, seen, todo, already = [], set(), [], 0
for r in new:
    if not isinstance(r, dict):
        probs.append("a row that is not an object")
        continue
    rid, fld = r.get("id"), r.get("field")
    at = f"row {rid!r} {fld!r}"
    if not isinstance(rid, str) or rid not in by:
        probs.append(f"{at}: id is not a venue row on file")
        continue
    if fld not in FIELDS:
        probs.append(f"{at}: field must be {' or '.join(FIELDS)} (nothing else of a venue row is corrected here)")
        continue
    if "old" not in r or "new" not in r:
        probs.append(f"{at}: needs old and new")
        continue
    if not isinstance(r.get("evidence"), str) or not r["evidence"].strip():
        probs.append(f"{at}: needs a non-empty \"evidence\" (the card or reading the correction rests on)")
        continue
    for k in sorted(set(r) - {"id", "field", "old", "new", "evidence"}):
        probs.append(f"{at}: field {k!r} is not one of id|field|old|new|evidence")
    if (rid, fld) in seen:
        probs.append(f"{at}: twice in the file")
    seen.add((rid, fld))
    live, old, nw = by[rid].get(fld), r["old"], r["new"]
    empty = (None, [])
    if live == nw:
        already += 1
        continue
    if not (live == old or (live in empty and old in empty)):
        probs.append(f"{at}: the live value is not `old` (nor already `new`); a stale premise is a ruling to re-take, not a write to force")
        continue
    if fld == "notes":
        if not isinstance(nw, str) or not nw.strip():
            probs.append(f"{at}: new notes is a non-empty string")
            continue
    else:
        bad = aka_shape(at, nw)
        if not bad:
            keep = [] if live is None else live
            if nw[:len(keep)] != keep:
                bad.append(f"{at}: new aka must keep every live aka entry, unchanged and first (a correction here only ADDS)")
            own = norm(by[rid].get("name"))
            ns = [norm(a["name"]) for a in nw]
            for a, n in zip(nw, ns):
                if ns.count(n) > 1:
                    bad.append(f"{at}: aka {a['name']!r} appears twice in the list")
            for a, n in zip(nw[len(keep):], ns[len(keep):]):
                owners = names.get(n, set())
                if n == own or rid in owners:
                    bad.append(f"{at}: aka {a['name']!r} is already the name or an aka of this row")
                elif owners:
                    bad.append(f"{at}: aka {a['name']!r} is already the name or an aka of {', '.join(sorted(owners))}; a name alone is never an identity")
        if bad:
            probs += bad
            continue
    todo.append((rid, fld, nw))

if probs:
    for p in probs:
        print("PROBLEM: " + p)
    print(f"venues-corrections: REFUSED, {len(probs)} problem(s) in {BASE}; nothing written")
    sys.exit(1)

if CHECK:
    print(f"VENUES-CORRECTIONS {len(todo)} to apply, {already} already on file ({BASE}; --check, nothing written)")
    sys.exit(0)
if todo:
    ind = own_indent(raw, d)
    if ind is None:
        refuse("data/venues.json does not round-trip at indent 1, 2 or 4, so it cannot be rewritten in its own indent")
    live_by = {r.get("id"): r for r in rows if isinstance(r, dict)}
    for rid, fld, nw in todo:
        live_by[rid][fld] = json.loads(json.dumps(nw))
    tmp = M + ".c439tmp"
    open(tmp, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=ind) + "\n")
    try:
        _os.chmod(tmp, _os.stat(M).st_mode & 0o7777)
    except OSError:
        pass
    _os.replace(tmp, M)
print(f"venues-corrections: {len(todo)} applied, {already} already on file ({BASE})")
