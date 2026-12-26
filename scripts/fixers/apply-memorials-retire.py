#!/usr/bin/env python3
"""Written by lane PARKSWD1 (2026-11-16, wave-MEMORIAL-WITHDRAW-PARKS-1116); installed by hook c681 (cut by lane
MEMRETHOOK1, RE-CUT by lane MEMRETHOOK2 on the coordinator's ruling of 2026-11-16, GAVELS row 1000). Every line of
code below is PARKSWD1's, byte for byte, but ONE guard: keep.characters is looked for in the character's own WING
SHARD (data/shards/<wing>/characters.json), never in the monolith data/characters.json, which is rebuilt only at
the next preflight -- so a record minted by a recent wave, live in its shard and not yet in the monolith, is seen
(LANE-STANDING, APPLIED MARKERS: "read the shard, not the monolith") and no whole registry (112 MB) is loaded for
an id lookup. This docstring's first paragraph and its last are the hook's.

apply-memorials-retire.py <memorials-retire.json> [--check] -- the memorial register's RETIRE applier.

THE GAP THIS FILLS. apply-memorials-append.py (2026-09-22) appends a new row and merges an existing row's list
fields; nothing takes a row OUT. A memorial withdrawn by a ruling (the Janitor 2026-10-29, carried out by GAVELS
row 1000 of 2026-11-16) therefore had no house path at all. cross-reference.mjs generates memorials/<id>.html per
register row (generateMemorialPage) and, unlike figures/, never sweeps a stale one, so removing the row alone
would leave the page served; this applier removes the row AND sets the page aside, in that order, all or nothing.

THE FILE: delta/data/memorials-retire.json. Envelope: a bare list of rows, or {"retire": [...]}. Row:
  * id            the register row to retire, on file in data/memorials.json;
  * page          "/memorials/<id>.html", the page generated from it and served now;
  * page_sha256   the sha256 of the served file, read at check and at apply time: the guard that the page set
                  aside is the page the lane read (apply-pages-withdraw's own msg_id discipline for a page whose
                  documents.json row carries no identifier -- a memorial page has no documents row at all);
  * forward_to    OPTIONAL, the survivor's path, recorded and PRINTED only: _redirects' hand-written rules are
                  placed by hand (apply-delta.py: "a root page is the coordinator's to place by hand"), and
                  forward-moved-pages.py's own block is built from git's record of what moved;
  * keep          OPTIONAL {characters: [id...], served_docs: [path...]}: what the withdrawal must NOT touch.
                  Every id must still be a record in its own wing's shard (data/shards/<wing>/characters.json,
                  the wing read off the id's own suffix) and every path must still be served, or the row is
                  refused -- a memorial withdrawal that has quietly taken the man's own record with it is a
                  defect, not a withdrawal (CURATION #the-memorial-register is undone, never the wing);
  * ruling, reason  non-empty strings, the workshop record. Never served.

WHAT ONE ROW DOES, all or nothing, in this order:
  1. copies museum/memorials/<id>.html to WORKSHOP/collect-never-serve/memorials/<id>.html and reads the copy
     back byte for byte (a different file already there under that name is never overwritten: the copy takes a
     dated name beside it), and writes the register row itself beside it as <id>.row.json, so the memorial can
     be put back verbatim if the evidence arrives;
  2. removes the page from the museum tree (the chain's `git add -A` stages the removal; r2-sync prunes it);
  3. removes the row from data/memorials.json, in the file's OWN indent, through a temporary file and an atomic
     rename, written only when the bytes change.
  The placard on in-memoriam.html, the "In memoriam" note on a linked character's page and the find-record
  index's "m" row are all generated from data/memorials.json and clear themselves at the next build; nothing
  else is edited here.

WHAT IT REFUSES (nothing written; --check prints each as "PROBLEM: ..." and exits 1):
  * a malformed row, an id with no row in data/memorials.json, a page path that is not /memorials/<id>.html;
  * a served page whose bytes do not hash to page_sha256, or a page that is not in the tree and was not already
    retired by this applier (no workshop copy);
  * a keep.characters id with no record in its wing's shard -- and an id whose wing cannot be told from it, or a
    shard that cannot be read, is the same refusal: the guard fails closed;
  * a keep.served_docs path not served;
  * an id another row of the same file also retires.
  A row already applied (no register row, the page absent, the workshop copy present) is "done" and skipped:
  idempotent, as every window applier is.

WHAT HOOK c681 PUT IN WITH THIS FILE: scripts/ops/window.sh's A3 run loop, which runs this applier on a landed
wave's delta/data/memorials-retire.json directly after the memorials-append loop and stamps <file>.APPLIED, with
the c66 "carried" scope line that keeps a wave carrying an unstamped one in scope (hook c580's two venues-retire
edits are the shape); L-NOAPPLIER's r'^memorials-retire\\.json$' pattern in museum/scripts/ops/land-check.py and its
APPLIER-MAP.md row; the memorials/ stale-page sweep in museum/scripts/cross-reference.mjs (so a retired memorial's
page never survives a build, the figures/ discipline); and the hand-written 301 in museum/_redirects, with
worker/redirects.json rebaked. The window runs this applier; nothing here is owed to a hand.
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
import json, sys, hashlib, shutil, re, time

CHECK = "--check" in sys.argv
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
if len(ARGS) != 1:
    sys.exit("usage: apply-memorials-retire.py <memorials-retire.json> [--check]")
P = ARGS[0]
M = _ROOT
REG = f"{M}/data/memorials.json"
CNS = f"{_WORKSHOP}/collect-never-serve/memorials"

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()

probs = []
def prob(msg):
    probs.append(msg); print(f"PROBLEM: {msg}")

raw = open(REG, encoding="utf-8").read()
reg = json.loads(raw)
rows = reg["memorials"] if isinstance(reg, dict) and "memorials" in reg else reg
by = {r.get("id"): r for r in rows if isinstance(r, dict)}

doc = json.load(open(P, encoding="utf-8"))
todo = doc if isinstance(doc, list) else doc.get("retire", [])
if not isinstance(todo, list) or not todo:
    sys.exit(f"REFUSED: {P} carries no retire rows")

# what is served / on file, for the keep[] guards
docs = json.load(open(f"{M}/data/documents.json", encoding="utf-8"))
dl = docs["documents"] if isinstance(docs, dict) else docs
served = {d.get("page") for d in dl if isinstance(d, dict)}
# a keep.characters id is looked for in its OWN WING'S SHARD, data/shards/<wing>/characters.json: the wing is the
# longest shard directory name the id ends with as "-<wing>" (every shard row's id carries its wing that way). The
# monolith data/characters.json is NEVER read here: it is rebuilt only at the next preflight, so a record minted by
# a recent wave is live in its shard and not yet in it (LANE-STANDING, APPLIED MARKERS: "read the shard, not the
# monolith"), and it is 112 MB read for one id lookup. An unknown wing or an unreadable shard FAILS CLOSED, like
# every other refusal here. (Hook c681's re-cut, lane MEMRETHOOK2, 2026-11-16.)
SHARDS = f"{M}/data/shards"
_wings, _shard = None, {}
def char_on_file(cid):
    """(True|False, wing) when the wing is known, (None, why) when it cannot be told or read."""
    global _wings
    if _wings is None:
        try:
            _wings = sorted((e.name for e in _os.scandir(SHARDS) if e.is_dir()), key=len, reverse=True)
        except OSError:
            _wings = []
    wing = next((w for w in _wings if cid.endswith("-" + w)), None)
    if wing is None:
        return None, f"its wing cannot be told from the id (no {_os.path.basename(SHARDS)}/<wing>/ directory is its suffix)"
    if wing not in _shard:
        sp = f"{SHARDS}/{wing}/characters.json"
        try:
            sh = json.load(open(sp, encoding="utf-8"))
        except (OSError, ValueError) as e:
            return None, f"its wing shard data/shards/{wing}/characters.json cannot be read ({e.__class__.__name__})"
        sl = sh["characters"] if isinstance(sh, dict) and "characters" in sh else sh
        _shard[wing] = {c.get("id") for c in sl if isinstance(c, dict)}
    return (cid in _shard[wing]), wing

seen, plan = set(), []
for r in todo:
    if not isinstance(r, dict) or not r.get("id"):
        prob(f"a malformed row in {_os.path.basename(P)}"); continue
    mid = r["id"]
    if mid in seen:
        prob(f"{mid}: retired twice by the same file"); continue
    seen.add(mid)
    for f in ("ruling", "reason"):
        if not (isinstance(r.get(f), str) and r[f].strip()):
            prob(f"{mid}: {f} is empty (the workshop record of why)")
    page = r.get("page") or f"/memorials/{mid}.html"
    if page != f"/memorials/{mid}.html":
        prob(f"{mid}: page {page!r} is not /memorials/{mid}.html"); continue
    abspage = f"{M}{page}"
    for cid in (r.get("keep") or {}).get("characters", []):
        ok, where = char_on_file(cid)
        if ok is None:
            prob(f"{mid}: keep.characters {cid}: {where} — the man's own record must survive the withdrawal")
        elif not ok:
            prob(f"{mid}: keep.characters {cid} is no longer a record on file (data/shards/{where}/characters.json) — the man's own record must survive the withdrawal")
    for pg in (r.get("keep") or {}).get("served_docs", []):
        if pg not in served or not _os.path.exists(f"{M}{pg}"):
            prob(f"{mid}: keep.served_docs {pg} is not served — this withdrawal takes the memorial claim only")
    cur = by.get(mid)
    copy = f"{CNS}/{mid}.html"
    if cur is None and not _os.path.exists(abspage) and _os.path.exists(copy):
        print(f"memorials-retire: {mid} already retired (row gone, page set aside) — skipped"); continue
    if cur is None:
        prob(f"{mid}: no row in data/memorials.json (and no workshop copy of its page)"); continue
    if not _os.path.isfile(abspage):
        prob(f"{mid}: {page} is not in the museum tree"); continue
    got = sha256(abspage)
    if got != (r.get("page_sha256") or ""):
        prob(f"{mid}: {page} hashes to {got[:12]}…, not the page_sha256 the wave read — the page changed since it was checked")
        continue
    plan.append((mid, cur, abspage, copy, r.get("forward_to")))

if probs:
    print(f"memorials-retire: {len(probs)} problem(s); nothing written")
    sys.exit(1)
if CHECK:
    print(f"memorials-retire: {len(plan)} row(s) ready, 0 problems")
    sys.exit(0)

_os.makedirs(CNS, exist_ok=True)
retired = 0
for mid, cur, abspage, copy, fwd in plan:
    dest = copy
    if _os.path.exists(dest) and sha256(dest) != sha256(abspage):
        dest = f"{CNS}/{mid}.{time.strftime('%Y%m%d%H%M%S')}.html"
    shutil.copy2(abspage, dest)
    if sha256(dest) != sha256(abspage):
        sys.exit(f"REFUSED: the workshop copy of {mid} did not read back byte for byte (nothing else done)")
    with open(f"{CNS}/{mid}.row.json", "w", encoding="utf-8") as fh:
        fh.write(json.dumps(cur, ensure_ascii=False, indent=1) + "\n")
    _os.remove(abspage)
    rows.remove(cur)
    retired += 1
    if fwd:
        print(f"memorials-retire: FORWARD TO PLACE BY HAND in museum/_redirects: /memorials/{mid} {fwd} 301")

if retired:
    m = re.match(r"[\[{][ \t]*\n( +)\S", raw[:256])
    out = json.dumps(reg, ensure_ascii=False, indent=len(m.group(1)) if m else 1) + "\n"
    if out != raw:
        tmp = f"{REG}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(out)
        _os.chmod(tmp, _os.stat(REG).st_mode & 0o7777)
        _os.replace(tmp, REG)
print(f"memorials: {retired} row(s) retired, {retired} page(s) set aside to collect-never-serve/memorials/ ({_os.path.basename(P)})")
