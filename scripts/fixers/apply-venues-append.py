#!/usr/bin/env python3
"""apply-venues-append.py <venues-append*.json | places-append*.json> [--check] — the venues registries' applier (hook c325, 2026-10-12).

Hook c321 minted data/venues.json and data/places.json EMPTY and put their law in scripts/registry-validate.mjs section 8g;
nothing could land a row into either (apply-delta.py never reads them). This is the smallest applier for both, the Essays
register's (apply-essays-append.py) shape, chosen by the delta file's name:

  delta/data/venues-append*.json   -> data/venues.json   (window A3 runs the places file FIRST: a venue's `place` must resolve)
  delta/data/places-append*.json   -> data/places.json

  * Every row is judged first; ONE bad row refuses the WHOLE file (exit 1, nothing written, no APPLIED stamp), so a row the
    gate would red never lands. The judgement is section 8g's HARD rules (the gate stays the authority; this is the landing
    guard): the id slug, type, kind enum, name, the cited-or-absent coordinates, a QID on real rows only, scope on a
    fictional or unidentified venue (resolving to wing ids) and on no real one, a venue's `place` resolving, aka shape, and a
    field nobody documented (the validator only warns; a landing guard is the stricter place for a drafting slip).
    The kind enums, coordinate sources and licences are READ out of scripts/registry-validate.mjs (never a second copy of a
    list); if they cannot be read, c321 is not installed and the file is refused.
  * APPEND-ONLY BY ID. A NEW id is appended whole. A row whose id is already on file and reads the same is left alone
    (idempotent: a second run changes 0). A row whose id is on file and reads DIFFERENTLY is REFUSED, loudly, naming the
    id: a change to a row already on file is a correction made by hand on a ruling, never an append. An id may not sit in
    both registries (one global id namespace), nor twice in one file.
  * Written in the file's OWN indent, found by round trip at write time (a file that does not round-trip is refused, never
    reflowed), atomically (tmp + os.replace, mode kept). MUSEUM_ROOT is honoured.
  * --check judges and prints PROBLEM lines (rc 1 if any), writing nothing. In --check a venues file may name places the
    SAME wave's places-append*.json adds (land-check runs before the window, which lands places first).
Envelope: a bare list of rows, or {"venues": [...]} / {"places": [...]}. The window writes <file>.APPLIED beside it on rc 0."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import glob, json, re, sys

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
CHECK = "--check" in sys.argv
if len(ARGS) != 1:
    sys.exit("usage: apply-venues-append.py <venues-append*.json | places-append*.json> [--check]")
P = ARGS[0]
BASE = _os.path.basename(P)
if BASE.startswith("venues-append") and BASE.endswith(".json"):
    KIND, KEY, LABEL = "venue", "venues", "VENUES"
elif BASE.startswith("places-append") and BASE.endswith(".json"):
    KIND, KEY, LABEL = "place", "places", "PLACES"
else:
    sys.exit("usage: apply-venues-append.py <venues-append*.json | places-append*.json> [--check]")
M = f"{_ROOT}/data/{KEY}.json"
OTHER_KEY = "places" if KEY == "venues" else "venues"
VALIDATE = f"{_ROOT}/scripts/registry-validate.mjs"

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
QID = re.compile(r"^Q\d+$")
YEAR = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
VENUE_ALLOWED = {"id", "type", "kind", "name", "aka", "place", "wikidata", "coords", "scope", "provenance_notes", "notes"}
PLACE_ALLOWED = {"id", "type", "kind", "name", "region", "country", "geonames_id", "coords", "provenance_notes", "notes"}
COORD_ALLOWED = {"lat", "lon", "source", "licence", "attribution"}


def refuse(msg):
    print(f"{KEY}: REFUSED; {msg}; nothing written")
    sys.exit(1)


def _vocab():
    """The 8g vocabularies, read out of the validator (c321's section 8g); absent = c321 is not installed."""
    try:
        t = open(VALIDATE, encoding="utf-8").read()
    except OSError:
        refuse("scripts/registry-validate.mjs is not readable, so the venues rules cannot be read")
    out = {}
    for name in ("VENUE_KINDS", "PLACE_KINDS", "COORD_LICENCES", "COORD_SOURCES"):
        m = re.search(r"^\s*const " + name + r" = new Set\(\[([^\]]*)\]\)", t, re.M)
        if not m:
            refuse(f"{name} not found in scripts/registry-validate.mjs (hook c321's section 8g is not installed)")
        out[name] = set(re.findall(r'"([^"]+)"', m.group(1)))
        if not out[name]:
            refuse(f"{name} is empty in scripts/registry-validate.mjs")
    return out


def _rows_of(path, key, required):
    try:
        d = json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        if required:
            refuse(f"data/{key}.json is absent (hook c321 creates it)")
        return []
    rows = d.get(key) if isinstance(d, dict) else None
    if not isinstance(rows, list):
        if required:
            refuse(f"data/{key}.json is not {{..., \"{key}\": [...]}}")
        return []
    return rows


def _ids(rows):
    return {r.get("id") for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)}


def _wave_rows(key):
    """--check only: the rows the SAME wave's <key>-append*.json adds (the window lands places before venues)."""
    out = []
    for f in sorted(glob.glob(_os.path.join(_os.path.dirname(_os.path.abspath(P)), f"{key}-append*.json"))):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        d = d.get(key) if isinstance(d, dict) else d
        out += [r for r in d if isinstance(r, dict)] if isinstance(d, list) else []
    return out


def coord_problems(at, c, V):
    out = []
    if not isinstance(c, dict):
        return [f"{at}: coords is {{lat, lon, source, licence}}"]
    for k, lim in (("lat", 90), ("lon", 180)):
        n = c.get(k)
        if isinstance(n, bool) or not isinstance(n, (int, float)) or n != n or n in (float("inf"), float("-inf")):
            out.append(f"{at}: coords.{k} must be a number")
        elif n < -lim or n > lim:
            out.append(f"{at}: coords.{k} is outside the range of a coordinate")
    if not isinstance(c.get("source"), str) or not c["source"].strip():
        out.append(f"{at}: coords needs a \"source\" (nothing is geocoded by guess)")
    elif c["source"] not in V["COORD_SOURCES"]:
        out.append(f"{at}: coords.source is not one of {'|'.join(sorted(V['COORD_SOURCES']))}")
    if not isinstance(c.get("licence"), str) or not c["licence"].strip():
        out.append(f"{at}: coords needs a \"licence\"")
    elif c["licence"] not in V["COORD_LICENCES"]:
        out.append(f"{at}: coords.licence is not one of {' or '.join(sorted(V['COORD_LICENCES']))}")
    for k in sorted(set(c) - COORD_ALLOWED):
        out.append(f"{at}: coords field {k!r} is not one the coordinate shape names")
    return out


def problems_of(r, V, place_ids, wing_ids):
    if not isinstance(r, dict):
        return ["a row that is not an object"]
    out = []
    rid = r.get("id")
    at = f"row {rid!r}"
    if not isinstance(rid, str) or not SLUG.match(rid):
        out.append(f"{at}: id must be a lowercase slug")
    if r.get("type") != KIND:
        out.append(f"{at}: type must be \"{KIND}\"")
    kinds = V["VENUE_KINDS"] if KIND == "venue" else V["PLACE_KINDS"]
    kind = r.get("kind")
    if kind not in kinds:
        out.append(f"{at}: kind must be {'|'.join(sorted(kinds))}")
    if not isinstance(r.get("name"), str) or not r["name"].strip():
        out.append(f"{at}: needs a non-empty \"name\"")
    for k in sorted(set(r) - (VENUE_ALLOWED if KIND == "venue" else PLACE_ALLOWED)):
        out.append(f"{at}: field {k!r} is not one the {KIND} row shape names")
    if r.get("provenance_notes") is not None and not isinstance(r["provenance_notes"], list):
        out.append(f"{at}: provenance_notes is an array")
    if r.get("notes") is not None and not isinstance(r["notes"], str):
        out.append(f"{at}: notes is a string")
    if "coords" in r:
        if kind == "fictional":
            out.append(f"{at}: a fictional {KIND} carries NO coordinates")
        else:
            out += coord_problems(at, r["coords"], V)
    if KIND == "place":
        if r.get("region") is not None and (not isinstance(r["region"], str) or not r["region"].strip()):
            out.append(f"{at}: region is a non-empty string when present")
        if r.get("country") is not None and not re.fullmatch(r"[A-Z]{2}", str(r["country"])):
            out.append(f"{at}: country is an ISO 3166-1 alpha-2 code or null")
        g = r.get("geonames_id")
        if g is not None and (isinstance(g, bool) or not isinstance(g, int) or g <= 0):
            out.append(f"{at}: geonames_id is GeoNames' own positive integer id when present")
        if kind == "fictional" and g is not None:
            out.append(f"{at}: a fictional place has no GeoNames id")
        return out
    # --- venues only ---
    aka = r.get("aka")
    if aka is not None:
        if not isinstance(aka, list):
            out.append(f"{at}: aka is an array of {{name, era?}}")
        else:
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
    if "place" in r and (not isinstance(r["place"], str) or r["place"] not in place_ids):
        out.append(f"{at}: place does not resolve to a data/places.json id")
    if "wikidata" in r:
        if not isinstance(r["wikidata"], str) or not QID.match(r["wikidata"]):
            out.append(f"{at}: wikidata must be a QID (Q followed by digits)")
        if kind != "real":
            out.append(f"{at}: only a kind \"real\" row carries wikidata")
    sc = r.get("scope")
    if sc is not None and not isinstance(sc, (str, list)):
        out.append(f"{at}: scope is a wing id, a list of wing ids, or null")
    else:
        lst = [] if sc is None else [sc] if isinstance(sc, str) else sc
        seen = set()
        for w in lst:
            if not isinstance(w, str) or w not in wing_ids:
                out.append(f"{at}: scope names a wing id that does not resolve to a data/promotions.json wing")
            if w in seen:
                out.append(f"{at}: scope names a wing twice")
            seen.add(w)
        if kind == "real" and lst:
            out.append(f"{at}: a real building is ONE row across every fed, so it carries no scope")
        elif kind in ("fictional", "unidentified") and not lst:
            out.append(f"{at}: a {kind} venue is scoped to the wing(s) whose cards staged it (scope)")
    return out


def own_indent(raw, d):
    """The file's own indent, found by round trip; None when the text does not round-trip at any of 1, 2, 4."""
    for ind in (2, 1, 4):
        if json.dumps(d, ensure_ascii=False, indent=ind) + "\n" == raw:
            return ind
    return None


V = _vocab()
raw = open(M, encoding="utf-8").read() if _os.path.exists(M) else refuse(f"data/{KEY}.json is absent (hook c321 creates it)")
d = json.loads(raw)
rows = d.get(KEY) if isinstance(d, dict) else None
if not isinstance(rows, list):
    refuse(f"data/{KEY}.json is not {{..., \"{KEY}\": [...]}}")
by = {r.get("id"): r for r in rows if isinstance(r, dict)}
other = _rows_of(f"{_ROOT}/data/{OTHER_KEY}.json", OTHER_KEY, False)
if CHECK:
    other = other + _wave_rows(OTHER_KEY)
other_ids = _ids(other)

if KIND == "venue":
    place_rows = _rows_of(f"{_ROOT}/data/places.json", "places", False) + (_wave_rows("places") if CHECK else [])
    place_ids = _ids(place_rows)
else:
    place_ids = set()
try:
    pj = json.load(open(f"{_ROOT}/data/promotions.json", encoding="utf-8"))
    pr = pj.get("promotions") if isinstance(pj, dict) else pj
    wing_ids = _ids(pr if isinstance(pr, list) else [])
except Exception:
    wing_ids = set()
    if KIND == "venue":
        refuse("data/promotions.json is not readable, so a venue's scope cannot be judged")

try:
    new = json.load(open(P, encoding="utf-8"))
except Exception as e:
    refuse(f"{BASE} does not parse ({type(e).__name__})")
new = new.get(KEY) if isinstance(new, dict) else new
if not isinstance(new, list):
    refuse(f"{BASE} is neither a list of rows nor {{\"{KEY}\": [...]}}")

probs, seen = [], set()
for r in new:
    probs += problems_of(r, V, place_ids, wing_ids)
    rid = r.get("id") if isinstance(r, dict) else None
    if rid in seen:
        probs.append(f"row {rid!r}: twice in the file")
    seen.add(rid)
    if rid in by and by[rid] != r:
        probs.append(f"row {rid!r}: already on file and reads differently; a change to a row on file is a correction "
                     "made by hand on a ruling, never an append")
    if rid in other_ids:
        probs.append(f"row {rid!r}: the id is already used in the {OTHER_KEY} registry (one id namespace)")
if probs:
    for p in probs:
        print("PROBLEM: " + p)
    print(f"{KEY}: REFUSED, {len(probs)} problem(s) in {BASE}; nothing written")
    sys.exit(1)

added = [r for r in new if r["id"] not in by]
if CHECK:
    print(f"{LABEL} {len(added)} to add, {len(new) - len(added)} already on file ({BASE}; --check, nothing written)")
    sys.exit(0)
if added:
    ind = own_indent(raw, d)
    if ind is None:
        refuse(f"data/{KEY}.json does not round-trip at indent 1, 2 or 4, so it cannot be rewritten in its own indent")
    rows.extend(dict(r) for r in added)
    tmp = M + ".tmp"
    open(tmp, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=ind) + "\n")
    try:
        _os.chmod(tmp, _os.stat(M).st_mode & 0o7777)
    except OSError:
        pass
    _os.replace(tmp, M)
print(f"{KEY}: {len(added)} added, {len(new) - len(added)} already on file ({BASE})")
