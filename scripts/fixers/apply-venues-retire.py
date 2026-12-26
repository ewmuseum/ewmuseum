#!/usr/bin/env python3
"""apply-venues-retire.py <venues-retire.json> [--check] -- the venues registry's RETIRE applier (hook c580, 2026-11-03;
board card venue-retire-machinery-1103, found by lane VENUES68).

apply-venues-append.py (hook c325) is append-only, apply-venues-corrections.py (hook c439) edits only aka/notes and refuses an
aka equal to another venue's name, and apply-aliases-additions.py forwards only character/unit/show/title ids, so a venue
TWIN (one building minted twice, alltel-arena and simmons-bank-arena-north-little-rock) could be neither retired nor
forwarded. docs/SCHEMA.md venues.json: "ONE ROW PER REAL BUILDING: a sponsor rename is an aka[] entry ... never a second row".

The file is delta/data/venues-retire.json, ONE bare name. Envelope: a bare list of rows, or {"retire": [...]}. Row shape:
  * id     the venue row to retire (on file in data/venues.json);
  * into   the surviving venue row (on file, or appended by the SAME wave's venues-append*.json, which the window lands
           first); never the id itself, never an id already retired (an aliases.json `from`), never an id this file
           retires;
  * note   a non-empty string: the reading the fold rests on (the card, the building's own history);
  * era    optional {from?, to?} (YYYY, YYYY-MM or YYYY-MM-DD): the era of the retired row's own NAME, carried onto the
           aka entry that name becomes.
What one row does, in this order (each file written whole, in its OWN indent found by round trip, by an atomic rename):
  1. every data/shards/<wing>/shows.json row whose venue_id is `id` reads `into`; a venue_ids[] list has `id` replaced by
     `into` (deduplicated, first place kept), and a list left with ONE id becomes that show's venue_id (SCHEMA: venue_ids
     is for a card naming SEVERAL sites). venue/city (the verbatim staged geography) are never touched. data/shows.json
     (the monolith) is rebuilt from the shards by build:data at the next preflight, as for every shard applier.
  2. data/venues.json: the survivor takes the retired row's name (with `era`) and every aka it carried, appended to its
     aka[] after its own entries, deduplicated against the survivor's own name and akas (normalised as
     fix-venue-ids.py's norm() does, accents folded); a name that is a THIRD venue's name or aka refuses the row ("a name
     alone is never an identity"). Both rows real: the survivor takes the retired row's place / wikidata / coords only
     where it has none; a DIFFERENT place or wikidata on the two refuses the row (two buildings, not one). A fictional or
     unidentified survivor must already be scoped to every wing the retired row was. The survivor's notes gain one
     sentence naming the fold and the row's note (and the retired row's own notes, which would otherwise be lost). The
     retired row is removed.
  3. data/aliases.json gains {from: id, to: into, note}: THE FORWARD. Nothing is served from venues.json (SCHEMA), so a
     venue id has no page and no URL; the forward is for ids, the registry's one escape hatch (#slugs-are-identifiers):
     registry-validate.mjs section 8g names the survivor to any show still carrying the old id, and fix-alias-chains.py
     reads venues as live so the forward is followed, never "repaired".
  * IDEMPOTENT: a row whose id is already gone from venues.json with aliases.json forwarding it to `into`, and no shard
    show still naming it, is "already retired" (a second run changes 0); one whose shards still name it (a run that
    stopped part way) repoints them and writes the rest.
  * ONE bad row refuses the WHOLE file (exit 1, nothing written, no APPLIED stamp); the window writes <file>.APPLIED on rc 0.
  * Every target must sit inside MUSEUM_ROOT itself (its real path): a tree of symlinks to the live museum (land-check's
    c431 trees) is refused, never written through.
  * --check judges and prints PROBLEM lines (rc 1 if any), writing nothing; there `into` may be a venue the same wave's
    venues-append*.json adds. MUSEUM_ROOT is honoured."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import glob, json, re, sys, unicodedata

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
CHECK = "--check" in sys.argv
USAGE = "usage: apply-venues-retire.py <venues-retire.json> [--check]"
if len(ARGS) != 1 or _os.path.basename(ARGS[0]) != "venues-retire.json":
    sys.exit(USAGE)
P = ARGS[0]
BASE = _os.path.basename(P)
VP = f"{_ROOT}/data/venues.json"
AP = f"{_ROOT}/data/aliases.json"
YEAR = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
TAG = "venues-retire"


def refuse(msg):
    print(f"{TAG}: REFUSED; {msg}; nothing written")
    sys.exit(1)


def norm(s):
    """fix-venue-ids.py's norm() (hooks c336, c460): accents folded, then its punctuation-level normalisation."""
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = s.strip().lower().replace('&', ' and ')
    s = re.sub(r'[^a-z0-9]+', ' ', s).strip()
    return re.sub(r'^the ', '', s)


def own_indent(raw, d):
    nl = "\n" if raw.endswith("\n") else ""
    for ind in (2, 1, 4):
        if json.dumps(d, ensure_ascii=False, indent=ind) + nl == raw:
            return ind, nl
    return None, nl


def inside_root(path):
    """the file's directory is really inside MUSEUM_ROOT (never a symlinked directory pointing elsewhere)."""
    root = _os.path.realpath(_ROOT)
    d = _os.path.realpath(_os.path.dirname(path))
    return d == root or d.startswith(root + _os.sep)


def write_atomic(path, obj, ind, nl):
    if not inside_root(path):
        refuse(f"{path} does not sit inside MUSEUM_ROOT's own tree (a symlinked directory); never written through")
    tmp = path + ".c580tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=ind) + nl)
    try:
        _os.chmod(tmp, _os.stat(path).st_mode & 0o7777)
    except OSError:
        pass
    _os.replace(tmp, path)


def era_problems(at, era):
    if not isinstance(era, dict):
        return [f"{at}: era is {{from?, to?}}"]
    out = [f"{at}: era.{k} is YYYY, YYYY-MM or YYYY-MM-DD" for k in ("from", "to") if era.get(k) is not None and not YEAR.match(str(era[k]))]
    out += [f"{at}: era field {k!r} is not one of from|to" for k in sorted(set(era) - {"from", "to"})]
    return out


# ---- the registry, the forwards, the file --------------------------------------------------------------------------------
if not _os.path.exists(VP):
    refuse("data/venues.json is absent")
vraw = open(VP, encoding="utf-8").read()
vd = json.loads(vraw)
rows = vd.get("venues") if isinstance(vd, dict) else None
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
if not _os.path.exists(AP):
    refuse("data/aliases.json is absent")
araw = open(AP, encoding="utf-8").read()
ad = json.loads(araw)
arows = ad.get("aliases") if isinstance(ad, dict) else None
if not isinstance(arows, list):
    refuse("data/aliases.json is not {..., \"aliases\": [...]}")
fwd = {a.get("from"): a.get("to") for a in arows if isinstance(a, dict) and a.get("from")}

try:
    new = json.load(open(P, encoding="utf-8"))
except Exception as e:
    refuse(f"{BASE} does not parse ({type(e).__name__})")
new = new.get("retire") if isinstance(new, dict) else new
if not isinstance(new, list) or not new:
    refuse(f"{BASE} is neither a non-empty list of rows nor {{\"retire\": [...]}}")

# every live name and aka (normalised) -> the venue ids that carry it, for the identity guard
names = {}
for vid, v in by.items():
    for n in [v.get("name")] + [a.get("name") for a in (v.get("aka") or []) if isinstance(a, dict)]:
        if norm(n):
            names.setdefault(norm(n), set()).add(vid)

# the shard shows naming each id (a cheap text test first; only those files are parsed)
shard_files = sorted(glob.glob(f"{_ROOT}/data/shards/*/shows.json"))
_text = {}


def shows_naming(vid):
    hits = []
    needle = json.dumps(vid)
    for f in shard_files:
        t = _text.get(f)
        if t is None:
            t = _text[f] = open(f, encoding="utf-8").read()
        if needle in t:
            hits.append(f)
    return hits


probs, todo, already = [], [], 0
retiring = {r.get("id") for r in new if isinstance(r, dict) and isinstance(r.get("id"), str)}
seen = set()
for r in new:
    if not isinstance(r, dict):
        probs.append("a row that is not an object")
        continue
    rid, into = r.get("id"), r.get("into")
    at = f"row {rid!r} -> {into!r}"
    bad = [f"{at}: field {k!r} is not one of id|into|note|era" for k in sorted(set(r) - {"id", "into", "note", "era"})]
    if not isinstance(rid, str) or not rid or not isinstance(into, str) or not into:
        probs.append(f"{at}: needs id and into (venue ids)")
        continue
    if not isinstance(r.get("note"), str) or not r["note"].strip():
        bad.append(f"{at}: needs a non-empty \"note\" (the reading the fold rests on)")
    if r.get("era") is not None:
        bad += era_problems(at, r["era"])
    if rid in seen:
        bad.append(f"{at}: id twice in the file")
    seen.add(rid)
    if rid == into:
        bad.append(f"{at}: into is the id itself")
    if into in retiring:
        bad.append(f"{at}: into is retired by this same file (a chain; retire both into the final survivor)")
    if into in fwd:
        bad.append(f"{at}: into is itself retired (data/aliases.json forwards it to {fwd[into]!r}); name the survivor")
    elif into not in by:
        bad.append(f"{at}: into is not a venue row on file" + ("" if CHECK else " (nor appended before this file)"))
    if bad:
        probs += bad
        continue
    S = by[into]
    if rid not in by:
        if fwd.get(rid) == into:
            left = shows_naming(rid)
            if not left:
                already += 1
            else:
                todo.append((r, None, left))   # a run that stopped part way: repoint what is left
            continue
        probs.append(f"{at}: id is not a venue row on file" + (f" (it is already retired into {fwd[rid]!r})" if rid in fwd else ""))
        continue
    if rid in fwd:
        probs.append(f"{at}: id is a venue row on file AND an aliases.json `from` (into {fwd[rid]!r}); a twin the registry cannot read twice")
        continue
    V = by[rid]
    # kinds, scope, the one-building fields
    if V.get("kind") == "real" and S.get("kind") == "real":
        for k in ("place", "wikidata"):
            if V.get(k) is not None and S.get(k) is not None and V[k] != S[k]:
                bad.append(f"{at}: the two rows carry different {k} ({V[k]!r} / {S[k]!r}): two buildings, not one -- a ruling, not a fold")
    elif S.get("kind") != "real":
        vs = V.get("scope") or []
        vs = vs if isinstance(vs, list) else [vs]
        ss = S.get("scope") or []
        ss = ss if isinstance(ss, list) else [ss]
        if set(vs) - set(ss):
            bad.append(f"{at}: the survivor is {S.get('kind')} and not scoped to {sorted(set(vs) - set(ss))} (the retired row's wings); a scoped row serves only its own wings")
        if V.get("kind") == "real":
            bad.append(f"{at}: a real building retired into a {S.get('kind')} row; retire the {S.get('kind')} row into the real one")
    # the names the survivor takes
    own = {norm(S.get("name"))} | {norm(a.get("name")) for a in (S.get("aka") or []) if isinstance(a, dict)}
    carry = []
    first = {"name": V.get("name")}
    if r.get("era") is not None:
        first["era"] = r["era"]
    for a in [first] + [dict(a) for a in (V.get("aka") or []) if isinstance(a, dict)]:
        n = norm(a.get("name"))
        if not n or n in own:
            continue
        owners = names.get(n, set()) - {rid, into}
        if owners:
            bad.append(f"{at}: the name {a.get('name')!r} is also the name or an aka of {', '.join(sorted(owners))}; a name alone is never an identity")
            continue
        own.add(n)
        carry.append({k: v for k, v in a.items() if k in ("name", "era")})
    if bad:
        probs += bad
        continue
    todo.append((r, carry, shows_naming(rid)))

if probs:
    for p in probs:
        print("PROBLEM: " + p)
    print(f"{TAG}: REFUSED, {len(probs)} problem(s) in {BASE}; nothing written")
    sys.exit(1)

nshows = 0
plans = []   # (shard file, parsed rows, changed count)
if todo:
    ids = {r["id"]: r["into"] for r, _, _ in todo}
    files = sorted({f for _, _, fs in todo for f in fs})
    for f in files:
        raw = _text.get(f) or open(f, encoding="utf-8").read()
        d = json.loads(raw)
        ind, nl = own_indent(raw, d)
        if ind is None:
            refuse(f"{_os.path.relpath(f, _ROOT)} does not round-trip at indent 1, 2 or 4")
        if not inside_root(f):
            refuse(f"{_os.path.relpath(f, _ROOT)} does not sit inside MUSEUM_ROOT's own tree (a symlinked directory); never written through")
        lst = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list)), [])
        ch = 0
        for i, s in enumerate(lst):
            if not isinstance(s, dict):
                continue
            if s.get("venue_id") in ids:
                s["venue_id"] = ids[s["venue_id"]]
                ch += 1
            vl = s.get("venue_ids")
            if isinstance(vl, list) and any(v in ids for v in vl):
                out = []
                for v in vl:
                    v = ids.get(v, v)
                    if v not in out:
                        out.append(v)
                if len(out) == 1:   # one site left: venue_id, in venue_ids' place
                    lst[i] = {(("venue_id") if k == "venue_ids" else k): (out[0] if k == "venue_ids" else val) for k, val in s.items()}
                else:
                    s["venue_ids"] = out
                ch += 1
        plans.append((f, d, ind, nl, ch))
        nshows += ch

if CHECK:
    print(f"VENUES-RETIRE {len(todo)} to apply, {already} already retired, {nshows} show row(s) to repoint ({BASE}; --check, nothing written)")
    sys.exit(0)
if not todo:
    print(f"{TAG}: 0 retired, {already} already retired ({BASE})")
    sys.exit(0)

vind, vnl = own_indent(vraw, vd)
aind, anl = own_indent(araw, ad)
if vind is None:
    refuse("data/venues.json does not round-trip at indent 1, 2 or 4")
if aind is None:
    refuse("data/aliases.json does not round-trip at indent 1, 2 or 4")
for p in (VP, AP):
    if not inside_root(p):
        refuse(f"{p} does not sit inside MUSEUM_ROOT's own tree (a symlinked directory); never written through")

# 1. the shows
for f, d, ind, nl, ch in plans:
    if ch:
        write_atomic(f, d, ind, nl)
# 2. the registry
live_by = {r.get("id"): r for r in rows if isinstance(r, dict)}
gone = set()
for r, carry, _ in todo:
    if carry is None:
        continue
    V, S = live_by[r["id"]], live_by[r["into"]]
    if carry:
        S["aka"] = list(S.get("aka") or []) + carry
    if V.get("kind") == "real" and S.get("kind") == "real":
        for k in ("place", "wikidata", "coords"):
            if S.get(k) is None and V.get(k) is not None:
                S[k] = V[k]
    line = f"Folded in {r['id']} (venues-retire, hook c580): {r['note'].strip()}"
    if isinstance(V.get("notes"), str) and V["notes"].strip():
        line += f" Its own notes read: {V['notes'].strip()}"
    S["notes"] = (S["notes"].rstrip() + " " + line) if isinstance(S.get("notes"), str) and S["notes"].strip() else line
    gone.add(r["id"])
if gone:
    vd["venues"] = [x for x in rows if not (isinstance(x, dict) and x.get("id") in gone)]
    write_atomic(VP, vd, vind, vnl)
# 3. the forward
addf = [r for r, _, _ in todo if fwd.get(r["id"]) != r["into"]]
for r in addf:
    arows.append({"from": r["id"], "to": r["into"], "note": f"venue retired into {r['into']} (venues-retire.json, hook c580): {r['note'].strip()}"})
if addf:
    write_atomic(AP, ad, aind, anl)
for r, carry, fs in todo:
    print(f"{TAG}: {r['id']} -> {r['into']}" + ("" if carry is None else f" (aka +{len(carry)})") + f"; {len(fs)} shard file(s)")
print(f"{TAG}: {len(gone)} retired, {nshows} show row(s) repointed, {len(addf)} forward(s) written, {already} already retired ({BASE})")
