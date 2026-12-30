#!/usr/bin/env python3
"""apply-wing-merge (hook c104, 2026-10-06; the Janitor's D413, GAVELS 2026-10-06 "THE TITLE TEST REFINED"): one wing merges
INTO another. The first standing applier for a wing merge; the only earlier one (cwf-coastal-1997 -> scw-entity-a, 2026-09-07)
was a one-off coordinator script on the live tree.
Usage: apply-wing-merge.py <wave-dir> [--dry | --check]
Hook c293 (2026-10-12, wave-NEW-WING-MERGE-1012): step 4b, the epitaph-authorship row, and --check runs the FULL plan.
Hook c331 (2026-10-13, board card wing-merge-cross-shard): step 1b REWRITES every reference to the merged wing, and
--check scans the applied waves for a row that would replay it.
Reads <wave>/delta/data/wing-merge.json:
  {"from": <wing id that goes>, "into": <wing id that stays>, "from_name": <the going wing's served name, for its stub page>,
   "alias_note": <the aliases.json note>, "stub_lede": <one or two plain sentences for the stub page>,
   "move": {"characters": [...], "units": [...], "shows": [...], "titles": [...], "reigns": [...], "rps": [...], "awards": [...]},
   "affiliations_remove": [{"a": <id>, "b": <id>, "nature": <nature>}],
   "documents": ["/promotions/<from>/archive/<file>.html", ...]}
What it does, in this order, all planned in memory first (any problem REFUSES the wave, nothing written):
  1. every named shard record moves from data/shards/<from>/ to data/shards/<into>/ with its id UNCHANGED (shows, titles, rps
     and awards get promotion=<into>; characters and units must already name <into> first, by the wave's own tenure
     corrections, which window A3 lands before this step; reigns follow their title). Moved ids are never retired:
     fix-lost-records never restores an id live in another shard of its kind.
  1b. every OTHER reference to <from> is rewritten to <into> (hook c331): each promotion-id slot of scripts/fixers/
     wing_ids.py's one table, read against every shard of every wing (a tenure in a THIRD wing's shard, a moved row's own
     `promotion`, a show's also_promotions, an rp's hub venue) and against the source registries that hold one
     (promotions.json identity/provenance relations, frontier, inductions, essays, relationships, review-queue, venues).
     A mapped list entry that would name the row itself, or one the list already holds, is dropped (a show never
     co-hosts with itself); if that empties the list the key is omitted where the schema says absence is normal
     (also_promotions) and the merge is REFUSED otherwise, because an identity assertion or provenance relation whose
     only counterpart the merge dissolves is a claim about the surviving wing and a ruling, not a rewrite. documents.json and affiliations.json stay OUT of it (wing_ids.NOT_REWRITTEN): this applier
     already refuses a merge whose file leaves one of their <from> rows unnamed, and a blanket rewrite would excuse it.
     Cycles 442 AND 443 stopped at preflight because the pre-c331 merge only REFUSED on such a value, never rewrote it.
  2. documents.json: each named page's row gets wing=<into>. The page itself stays where it is (its URL never breaks).
  3. affiliations.json: each named edge, keyed by (a, b, nature), is deleted.
  4. promotion-dates.json: <from>'s row goes; <into> is stamped updated today.
  4b. promotion-epitaph-authorship.json (hook c293): <from>'s row GOES, and is never moved to <into>. The row records who
     wrote the prose inside one wing page's own <!-- epitaph:start/end --> block (CURATION v67(g), the AI-authorship
     flag; stamp-promotion-headers.mjs is its only reader). The merge does not carry <from>'s epitaph anywhere: its index.html
     becomes a stub page with no epitaph block, so the row would describe prose no page serves, and moving it onto <into>
     would claim an authorship for <into>'s own epitaph that nobody filed (apply-epitaph-authorship-append.py's rule: no
     authorship row for prose that is not there). <into>'s row is never written by the merge: if it has one, it stays; if
     it has none, its epitaph (if any) keeps the renderer's default ("ai"), exactly as before the merge. A wave that ships a
     new epitaph for <into> (delta/epitaphs/<into>.html) lands it in window A2, before this step: apply-delta.py files
     <into> as "ai" where it has no row, so authorship then reads one row, <into> = "ai", and none for <from>. A <from> row
     that reads anything but "ai" (a human-written epitaph) is never dropped or moved: the merge refuses, and where those
     words go is the Janitor's ruling.
  5. aliases.json: {from: <from>, to: <into>, note} (the 2026-09-07 precedent's shape); fix-lost-records reads every alias
     `from` as retired too. No retired-ids.tsv row is written: fix-lost-records restores shard RECORDS only, never a
     promotions row, so the wing id needs none, and no record is retired.
  6. promotions.json: <from>'s row is removed.
  7. promotions/<from>/index.html and holdings.html become stub pages that link to <into> and list the named documents,
     so every old URL under /promotions/<from>/ still resolves. No served page is ever deleted.
  8. data/shards/<from>/ is removed once all seven files are empty arrays (a shard directory with no wing row is invalid).
Refuses (exit 2, nothing written) when: the file is malformed; a named id is missing, or sits in a shard other than <from>
or <into>, or in both with different content (a contradictory half-move); <from>'s shard holds a record the file does not
name; a named document row is missing or belongs to a third wing; a documents row of <from> is not named; a named
character/unit does not yet name <into> first; or, after the plan, any source registry file still carries the string <from>
as a value (a tenure, a promotion field, an edge, a provenance relation). A re-run after a full landing is a no-op (exit 0).
--check (land-check's L-WINGMERGE; hook c293): the FULL plan, every check the real run makes up to the write, and writes
nothing: the named ids, the completeness of the <from> shard and its documents rows, the first-tenure rule, the residual scan
(any source registry value still naming <from>), the epitaph-authorship rule, the file indents, the stub pages and the
whitespace check. Land-check runs BEFORE the wave lands, while the merge runs in window A3 AFTER the wave's own corrections,
so --check first PROJECTS, in memory only, the two A3 steps that run before it and change what the plan reads:
<kind>-corrections-*.json path rows (apply-shard-paths.py: a row lands where the live value equals `old` and its anchor
matches) and registry-corrections.json (apply-corrections.py's shapes: an `old`-matched replace, __REMOVE__, a list append
or merge, provenance_notes[i].<key> by record content). A row the real applier would leave (stale `old`) is not projected,
so its residual shows here. Not projected (each lands in its own applier and land-check rule): shard appends, deletes,
retires, and apply-delta's pages. Prints "WING-MERGE <wave>: ..." and "WING-MERGE: n problem(s)" with each problem; exit
1 on any. (The pre-c293 --check stopped after the named-id half, so a merge the residual scan refuses passed land-check.)
--check also scans every APPLIED wave's delta/data files a standing fixer could still read (hook c331, the real cause of
the 442/443 reds: two older applied waves' correction rows still named the merged wing, and preflight's own replaying
fixers wrote it back). A <kind>-corrections-<x>.json row is MAPPED forward by the appliers that replay it
(apply-characters-corrections.py, apply-rps-corrections.py, through wing_ids.map_correction_rows), and counted on the
WING-MERGE-REPLAY line; any other row at a promotion-id slot has no mapper, WOULD replay the merged id, and is a problem
whose ruling is to re-file the row (or stamp the file) before the merge lands. No workshop file is ever written: a museum
applier does not edit a wave.
--dry: the full plan without the projection (the registry as it stands), printed; writes nothing.
Every file is written in its own indent (a file whose bytes its own indent cannot reproduce is refused, never reflowed),
through a temporary name and an atomic rename, after a whitespace check (no trailing blank, no blank line at EOF)."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import glob, html, json, os, re, sys, time
import wing_ids as WI                                        # hook c331: THE table of promotion-id slots (same dir)
def refuse(m):
    print(f"REFUSED: {m} (nothing applied)", file=sys.stderr); sys.exit(2)

KINDS = ("characters", "units", "shows", "titles", "reigns", "rps", "awards")
PROMO_FIELD = ("shows", "titles", "rps", "awards")          # kinds that carry their own `promotion` (shard-lib.mjs shardOf)
# generated by build-data / cross-reference (rebuilt from the sources at the gate) or written by this applier itself
GENERATED = {f"{k}.json" for k in KINDS} | {"wanted.json", "aliases.json", "promotion-dates.json"}
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
CHECK = "--check" in sys.argv; DRY = "--dry" in sys.argv or CHECK
if len(ARGS) != 1: sys.exit("usage: apply-wing-merge.py <wave-dir> [--dry | --check]")
W = ARGS[0].rstrip("/"); WF = f"{W}/delta/data/wing-merge.json"; M = _ROOT; S = f"{M}/data/shards"
if not DRY and (_live_running("scripts/gate\\.sh", _ROOT) or _live_running("^(sh -c )?node scripts/(privacy-check|cross-reference|validate|registry-validate|build-data)", _ROOT)):
    refuse("a gate or a museum build is running")

P = []                                                       # problems
def prob(m): P.append(m)
def check_head():                                             # --check's summary line (land-check prints it)
    return (f"WING-MERGE {os.path.basename(W)}: {FROM} -> {INTO}" + (" (already merged)" if merged_already else "") +
            f"; {sum(1 for x in plan if x[2] == 'move')} record(s) to move, {sum(1 for x in plan if x[2] != 'move')} already home; "
            f"{len(DOCS)} document(s), {len(EDGES)} edge(s), {len(REF)} other reference(s) rewritten; "
            f"epitaph authorship: {au_note}")
def fail():
    """Any problem: --check reports them (exit 1); a real run or --dry refuses the wave whole (exit 2, nothing written)."""
    if CHECK:
        print(check_head())
        for p in P: print("PROBLEM:", p)
        print(f"WING-MERGE: {len(P)} problem(s)"); sys.exit(1)
    for p in P: print("PROBLEM:", p)
    refuse(f"{len(P)} problem(s) in wing-merge {FROM} -> {INTO}")
plan = []; au_note = "not read"; REF = []                    # hook c331: one line per reference rewritten
def read(p): return open(p, encoding="utf-8").read()
def indent_of(raw, obj):
    """The file's own form, proved by reproducing its bytes: (indent, ensure_ascii); (None, False) when no known form does (the file is then never rewritten)."""
    cand = []
    for line in raw.split("\n", 40)[1:]:
        if line.startswith(" "): cand = [len(line) - len(line.lstrip(" "))]; break
    for ea in (False, True):                                 # MERGEFORM1: the escaped-letters form (ensure_ascii) is one more form it reproduces
        for i in cand + [x for x in (1, 2, 4) if x not in cand]:
            if json.dumps(obj, ensure_ascii=ea, indent=i) + ("\n" if raw.endswith("\n") else "") == raw: return i, ea
    return None, False
class J:
    """One JSON file: its bytes, its object, its indent; dump() renders the edited object in the file's own indent."""
    def __init__(self, path):
        self.path = path; self.raw = read(path); self.obj = json.loads(self.raw)
        self.ind, self.ea = (1, False) if self.raw.strip() == "[]" else indent_of(self.raw, self.obj)
    def dump(self):
        if self.ind is None: return None
        return json.dumps(self.obj, ensure_ascii=self.ea, indent=self.ind) + "\n"   # MERGEFORM1: back in the very form it was read in
def rows(o, key):
    return o if isinstance(o, list) else (o.get(key) or [])

# ---- the merge file ----------------------------------------------------------------------------------------------------------
if not os.path.isfile(WF): refuse(f"{WF} not found")
try: F = json.load(open(WF, encoding="utf-8"))
except Exception as e: refuse(f"wing-merge.json is not JSON ({e})")
FROM, INTO = F.get("from"), F.get("into")
if not isinstance(F, dict) or not isinstance(FROM, str) or not isinstance(INTO, str) or not FROM or not INTO or FROM == INTO or "/" in FROM + INTO:
    refuse("wing-merge.json needs two different wing ids, \"from\" and \"into\"")
for k in F:
    if k not in ("_schema_version", "from", "into", "from_name", "alias_note", "stub_lede", "move", "affiliations_remove", "documents", "note"):
        prob(f"wing-merge.json: unknown key {k!r}")
MOVE = F.get("move") or {}
if not isinstance(MOVE, dict) or any(k not in KINDS or not isinstance(v, list) or not all(isinstance(x, str) and x for x in v) for k, v in MOVE.items()):
    refuse(f"\"move\" must map each of {', '.join(KINDS)} to a list of ids")
for k, v in MOVE.items():
    if len(set(v)) != len(v): prob(f"move.{k} names an id twice")
EDGES = F.get("affiliations_remove") or []
DOCS = F.get("documents") or []
if not isinstance(EDGES, list) or not all(isinstance(e, dict) and isinstance(e.get("a"), str) and isinstance(e.get("b"), str) and isinstance(e.get("nature"), str) for e in EDGES):
    refuse("\"affiliations_remove\" rows are {a, b, nature}")
if not isinstance(DOCS, list) or not all(isinstance(d, str) and d.startswith(f"/promotions/{FROM}/") and d.endswith(".html") for d in DOCS):
    refuse(f"\"documents\" lists page paths under /promotions/{FROM}/")
for k in ("from_name", "alias_note", "stub_lede"):
    if not isinstance(F.get(k), str) or not F[k].strip(): prob(f"wing-merge.json: \"{k}\" must be a non-empty string")

# ---- the registry as it stands ------------------------------------------------------------------------------------------------
PJ = J(f"{M}/data/promotions.json"); PR = rows(PJ.obj, "promotions")
pids = {r.get("id") for r in PR if isinstance(r, dict)}
AJ = J(f"{M}/data/aliases.json"); AL = rows(AJ.obj, "aliases")
alias_done = any(isinstance(a, dict) and a.get("from") == FROM and a.get("to") == INTO for a in AL)
alias_other = [a.get("to") for a in AL if isinstance(a, dict) and a.get("from") == FROM and a.get("to") != INTO]
if INTO not in pids: prob(f"the surviving wing {INTO} has no promotions.json row")
if alias_other: prob(f"aliases.json already sends {FROM} to {alias_other[0]}, not {INTO}")
if FROM not in pids and not alias_done: prob(f"the merged wing {FROM} has no promotions.json row and no alias to {INTO}: nothing to merge")
merged_already = FROM not in pids and alias_done

shard = {}                                                   # (wing, kind) -> J
def sj(w, k):
    if (w, k) not in shard:
        p = f"{S}/{w}/{k}.json"; shard[(w, k)] = J(p) if os.path.exists(p) else None
    return shard[(w, k)]
where = {}                                                   # (kind, id) -> [wing, ...] across every shard
reign_title = {}                                             # reign id -> its title id
NAMES_FROM = set()                                           # hook c331: the shard files whose bytes carry <from> at all
for k in KINDS:
    for p in glob.glob(f"{S}/*/{k}.json"):
        w = p.split("/")[-2]
        try:
            _raw = open(p, encoding="utf-8").read(); rs = json.loads(_raw)
        except Exception: continue
        if FROM in _raw: NAMES_FROM.add(p)
        for r in rs if isinstance(rs, list) else []:
            if isinstance(r, dict) and r.get("id"):
                where.setdefault((k, r["id"]), []).append(w)
                if k == "reigns": reign_title[r["id"]] = r.get("title")
def rec(w, k, i):
    j = sj(w, k)
    return next((r for r in (j.obj if j else []) if isinstance(r, dict) and r.get("id") == i), None)
def same_but_home(a, b, k):
    if k in PROMO_FIELD: a = dict(a, promotion=INTO); b = dict(b, promotion=INTO)
    return a == b

# ---- --check: the window's earlier A3 steps, projected in memory (hook c293; nothing is written) -----------------------------
PROJ = set()                                                 # J objects the projection edited (the residual scan reads them)
if CHECK:
    DD = f"{W}/delta/data"
    def _toks(path):                                         # apply-shard-paths.py's tokens()
        out = []
        for part in path.split("."):
            m = re.match(r"^([^\[]+)((\[\d+\])*)$", part)
            if not m: raise ValueError(path)
            out.append(m.group(1)); out += [int(x) for x in re.findall(r"\[(\d+)\]", m.group(2))]
        return out
    for cf in sorted(glob.glob(f"{DD}/*-corrections-*.json")):     # (a) shard path rows, apply-shard-paths.py
        kind = os.path.basename(cf).split("-", 1)[0]
        if kind not in KINDS: continue
        try: crs = json.load(open(cf, encoding="utf-8"))
        except Exception: continue
        for c in crs if isinstance(crs, list) else []:
            if not (isinstance(c, dict) and isinstance(c.get("field"), str) and ("." in c["field"] or "[" in c["field"]) and "old" in c and "new" in c): continue
            try: tk = _toks(c["field"])
            except ValueError: continue
            for w in sorted(set(where.get((kind, c.get("id")), []))):
                r0 = rec(w, kind, c.get("id"))
                try:
                    par = r0
                    for t in tk[:-1]: par = par[t]
                    cur = par[tk[-1]]
                except (KeyError, IndexError, TypeError): continue
                an = c.get("anchor"); ints = [n for n, t in enumerate(tk) if isinstance(t, int)]
                if an and ints:
                    el = r0
                    for t in tk[:ints[-1] + 1]: el = el[t]
                    if not (isinstance(el, dict) and all(el.get(k2) == v for k2, v in an.items())): continue
                if cur == c["old"] and cur != c["new"]: par[tk[-1]] = c["new"]; PROJ.add(sj(w, kind))
    rcf = f"{DD}/registry-corrections.json"                       # (b) registry rows, apply-corrections.py
    if os.path.isfile(rcf) and not os.path.exists(rcf + ".APPLIED"):
        try: crs = json.load(open(rcf, encoding="utf-8"))
        except Exception: crs = []
        if isinstance(crs, dict): crs = crs.get("corrections") or crs.get("rows") or [crs]
        byp = {r.get("id"): r for r in PR if isinstance(r, dict)}
        PNP = re.compile(r"^provenance_notes\[(\d+)\]\.([A-Za-z_][A-Za-z0-9_]*)$")
        for c in crs if isinstance(crs, list) else []:
            if not isinstance(c, dict): continue
            c = dict(c)
            slug = next((c.get(k2) for k2 in ("slug", "id", "promotion", "wing", "promotion_id") if c.get(k2) is not None), None)
            if "field" not in c:
                if "provenance_notes_append" in c: c["field"] = "provenance_notes"; c["new"] = c["provenance_notes_append"]
                elif isinstance(c.get("record"), dict): c["field"] = "provenance_notes"; c["new"] = [c["record"]]
                else:
                    ks = [k2 for k2 in c if k2 not in ("id", "slug", "evidence", "grade", "old", "note", "reason")]
                    if len(ks) == 1: c["field"] = ks[0]; c["new"] = c[ks[0]]
            r, f = byp.get(slug), c.get("field")
            if not r or not isinstance(f, str) or "new" not in c: continue
            mpn = PNP.match(f)
            if mpn:
                key, mt, pn = mpn.group(2), c.get("record_match") or {}, r.get("provenance_notes")
                if "old" not in c or not isinstance(pn, list) or not isinstance(mt, dict): continue
                hits = [x for x in pn if isinstance(x, dict) and all(x.get(k2) == v for k2, v in mt.items()) and x.get(key) == c["old"]]
                if len(hits) == 1: hits[0][key] = c["new"]; PROJ.add(PJ)
                continue
            if f == "provenance_notes" and isinstance(c["new"], str): continue    # filed as a sentence (a claim), never a wing-id value
            if c["new"] == "__REMOVE__":
                if f in r and ("old" not in c or r.get(f) == c["old"]): r.pop(f); PROJ.add(PJ)
                continue
            if isinstance(r.get(f), list) and not isinstance(c["new"], list):
                if c["new"] not in r[f]: r[f].append(c["new"]); PROJ.add(PJ)
            elif isinstance(c["new"], list) and (isinstance(r.get(f), list) or r.get(f) is None) and f in ("provenance_notes", "sources", "community_presence", "aliases", "aka"):
                cur = r.get(f) or []
                for it in c["new"]:
                    if it not in cur: cur.append(it)
                r[f] = cur; PROJ.add(PJ)
            elif "old" not in c or r.get(f) == c["old"]:
                r[f] = c["new"]; PROJ.add(PJ)

plan = []                                                    # (kind, id, state) state: move | finish (copy already in INTO) | done
for k in KINDS:
    for i in MOVE.get(k, []):
        ws = where.get((k, i), [])
        others = [w for w in ws if w not in (FROM, INTO)]
        if not ws: prob(f"{k} {i}: no live record (named in move.{k})"); continue
        if others: prob(f"{k} {i}: lives in data/shards/{others[0]}/, neither {FROM} nor {INTO}"); continue
        if ws.count(FROM) + ws.count(INTO) > 1 and not (ws.count(FROM) == 1 and ws.count(INTO) == 1):
            prob(f"{k} {i}: held more than once in one shard"); continue
        if FROM in ws and INTO in ws:
            if same_but_home(rec(FROM, k, i), rec(INTO, k, i), k): plan.append((k, i, "finish"))
            else: prob(f"{k} {i}: held in both {FROM} and {INTO} with different content (a contradictory half-move)")
            continue
        plan.append((k, i, "move" if FROM in ws else "done"))
named = {(k, i) for k in KINDS for i in MOVE.get(k, [])}
for k in KINDS:
    j = sj(FROM, k)
    for r in (j.obj if j else []):
        if isinstance(r, dict) and (k, r.get("id")) not in named: prob(f"data/shards/{FROM}/{k}.json holds {r.get('id')}, which wing-merge.json does not move")
# reigns follow their titles: a reign of a moving title must move too, and a moving reign's title must move or already be home
title_ids = set(MOVE.get("titles", []))
for rid, tid in sorted(reign_title.items()):
    if tid in title_ids and ("reigns", rid) not in named: prob(f"reign {rid} of moving title {tid} is not named in move.reigns")
for rid in MOVE.get("reigns", []):
    tid = reign_title.get(rid)
    if rid in reign_title and tid not in title_ids and ("titles", tid) not in where:
        prob(f"reign {rid}: its title {tid} is not a live title")
    elif rid in reign_title and tid not in title_ids and INTO not in where.get(("titles", tid), []):
        prob(f"reign {rid}: its title {tid} neither moves nor lives on {INTO}")

DJ = J(f"{M}/data/documents.json"); DR = rows(DJ.obj, "documents")
dby = {}
for r in DR:
    if isinstance(r, dict) and r.get("page"): dby.setdefault(r["page"], []).append(r)
for d in DOCS:
    rs = dby.get(d, [])
    if len(rs) != 1: prob(f"documents.json: {len(rs)} row(s) for {d} (one expected)"); continue
    if rs[0].get("wing") not in (FROM, INTO): prob(f"documents.json: {d} belongs to {rs[0].get('wing')}, neither {FROM} nor {INTO}")
    if not os.path.isfile(f"{M}{d}"): prob(f"{d}: the served page is missing")
for r in DR:
    if isinstance(r, dict) and r.get("wing") == FROM and r.get("page") not in DOCS: prob(f"documents.json: {r.get('page')} belongs to {FROM} and is not named in \"documents\"")

FJ = J(f"{M}/data/affiliations.json"); FR = rows(FJ.obj, "affiliations")
def eid(x): return x.get("id") if isinstance(x, dict) else x
def ekey(r): return (eid(r.get("a")), eid(r.get("b")), r.get("nature"))
want_gone = {(e["a"], e["b"], e["nature"]) for e in EDGES}
have_edges = {ekey(r) for r in FR if isinstance(r, dict)}
for e in sorted(want_gone):
    if e not in have_edges and not merged_already: prob(f"affiliations.json: no edge {e} to remove")
for r in FR:
    if isinstance(r, dict) and FROM in (eid(r.get("a")), eid(r.get("b"))) and ekey(r) not in want_gone:
        prob(f"affiliations.json: edge {ekey(r)} names {FROM} and is not in affiliations_remove")

# ---- 1b. every other reference to <from> (hook c331; board card wing-merge-cross-shard) --------------------------------
# What the residual scan below used only to REFUSE, the merge now rewrites: wing_ids.py's one table of promotion-id slots,
# read against every shard of every wing and every source registry that holds one. The scan stays as the backstop, so
# anything the table does not reach still refuses the wave. This runs BEFORE the first-tenure rule, which it settles for
# every moving character (tenures[0].promotion is rewritten here), and before any move, so a moved row's own promotion
# field lands as <into> whether the row was still in <from>'s shard or already home.
changed = set()                                              # J objects edited
MAP = {FROM: INTO}
_collide = sorted({k for (k, i) in where if i == FROM})
if _collide:
    prob(f"{FROM} is also a live record id ({', '.join(_collide)}): several promotion-id slots share their field with "
         f"entity ids, so a merge never rewrites one by guess; which values are the wing's is the Janitor's ruling")
for k in KINDS:
    for p in sorted(NAMES_FROM | {j.path for j in PROJ if j is not None}):
        w = p.split("/")[-2]
        if w in (FROM, "_headers") or not p.endswith(f"/{k}.json"): continue
        j = sj(w, k)
        if j is None or not isinstance(j.obj, list): continue
        _ch, _pb = WI.rewrite(j.obj, WI.SHARD_SLOTS[k], MAP)
        for _p2 in _pb: prob(f"data/shards/{w}/{k}.json: {_p2}")
        if _ch: changed.add(j); REF += [f"data/shards/{w}/{k}.json {c}" for c in _ch]
for _base, (_rk, _slots) in sorted(WI.REGISTRY_SLOTS.items()):
    _p = f"{M}/data/{_base}"
    if not os.path.isfile(_p): continue
    _j = PJ if _p == PJ.path else J(_p)
    if FROM not in _j.raw: continue
    _rows = [r for r in WI.rows_of(_j.obj, _rk) if not (isinstance(r, dict) and r.get("id") == FROM)]
    _ch, _pb = WI.rewrite(_rows, _slots, MAP)                # <from>'s own row goes whole in step 6
    for _p2 in _pb: prob(f"data/{_base}: {_p2}")
    if _ch: changed.add(_j); REF += [f"data/{_base} {c}" for c in _ch]

# ---- the full plan (apply / dry / check) ---------------------------------------------------------------------------------------
for k, i, st in plan:
    if k in ("characters", "units") and st != "done":
        r = rec(FROM, k, i); t0 = (r.get("tenures") or [None])[0] if r else None
        if not (isinstance(t0, dict) and t0.get("promotion") == INTO):
            prob(f"{k} {i}: its first tenure names {t0.get('promotion') if isinstance(t0, dict) else None!r}, not {INTO} (its tenure correction must land first)")
if P: fail()

for k, i, st in plan:                                        # hook c331: `changed` is step 1b's
    if st == "done": continue
    src = sj(FROM, k); r = rec(FROM, k, i)
    src.obj[:] = [x for x in src.obj if not (isinstance(x, dict) and x.get("id") == i)]; changed.add(src)
    if st == "move":
        if k in PROMO_FIELD: r["promotion"] = INTO
        dst = sj(INTO, k)
        if dst is None:
            prob(f"data/shards/{INTO}/{k}.json is missing"); continue
        dst.obj.append(r); changed.add(dst)
n_docs = 0
for r in DR:
    if isinstance(r, dict) and r.get("page") in DOCS and r.get("wing") == FROM: r["wing"] = INTO; n_docs += 1
if n_docs: changed.add(DJ)
n_edges = len(FR)
FR[:] = [r for r in FR if not (isinstance(r, dict) and ekey(r) in want_gone)]
n_edges -= len(FR)
if n_edges: changed.add(FJ)
if not alias_done:
    AL.append({"from": FROM, "to": INTO, "note": F["alias_note"]}); changed.add(AJ)
n_row = len(PR)
PR[:] = [r for r in PR if not (isinstance(r, dict) and r.get("id") == FROM)]
if len(PR) != n_row: changed.add(PJ)
DTJ = J(f"{M}/data/promotion-dates.json"); dates = DTJ.obj.get("dates", {})
today = time.strftime("%Y-%m-%d")
if FROM in dates: del dates[FROM]; changed.add(DTJ)
if INTO in dates and dates[INTO].get("updated", "") < today and (changed - {DTJ}): dates[INTO]["updated"] = today; changed.add(DTJ)
if DTJ in changed: DTJ.obj["dates"] = dict(sorted(dates.items()))
# 4b. the epitaph-authorship row (hook c293; the rule is in the docstring): <from>'s row goes, never moves; <into>'s is untouched
AUP = f"{M}/data/promotion-epitaph-authorship.json"
AUJ = J(AUP) if os.path.isfile(AUP) else None
AUR = rows(AUJ.obj, "promotion_epitaph_authorship") if AUJ else []
au_from = [r for r in AUR if isinstance(r, dict) and r.get("promotion") == FROM]
au_into = next((r.get("author") for r in AUR if isinstance(r, dict) and r.get("promotion") == INTO), None)
if [r for r in au_from if r.get("author") != "ai"]:
    prob(f"promotion-epitaph-authorship.json: {FROM}'s epitaph is filed {next(r.get('author') for r in au_from if r.get('author') != 'ai')!r}, "
         f"not 'ai': a merge never drops or moves a human-written epitaph's row; where its words go is the Janitor's ruling")
elif au_from:
    AUR[:] = [r for r in AUR if not (isinstance(r, dict) and r.get("promotion") == FROM)]; changed.add(AUJ)
ships_epi = os.path.isfile(f"{W}/delta/epitaphs/{INTO}.html")
if CHECK and ships_epi and au_into not in (None, "ai"):
    prob(f"promotion-epitaph-authorship.json: the wave ships a new epitaph for {INTO} (delta/epitaphs/{INTO}.html, filed 'ai' by "
         f"apply-delta.py only where no row exists) but {INTO}'s row reads {au_into!r}; that row is a ruling, not this merge's")
au_note = (f"{FROM}'s row {'dropped' if AUJ in changed else 'absent' if not au_from else 'held (human)'}; {INTO} reads "
           f"{au_into!r}" + (" (none: renders 'ai')" if au_into is None and not ships_epi else
                             " (none yet: apply-delta files 'ai' with the wave's new epitaph)" if au_into is None else
                             " (the wave's new epitaph keeps it)" if ships_epi else ""))

# residual scan: after the plan no SOURCE registry file may still carry <from> as a value
def walk(o, path):
    if isinstance(o, dict):
        for k2, v in o.items(): yield from walk(v, f"{path}.{k2}")
    elif isinstance(o, list):
        for n, v in enumerate(o): yield from walk(v, f"{path}[{n}]")
    elif o == FROM: yield path
mem = {j.path: j.obj for j in changed | PROJ}                # hook c293: the projected corrections too (--check only)
srcs = sorted(glob.glob(f"{S}/*/*.json")) + sorted(p for p in glob.glob(f"{M}/data/*.json") if os.path.basename(p) not in GENERATED and not p.endswith("-index.json"))
for p in srcs:
    if p.startswith(f"{S}/{FROM}/"): continue                # emptied above; removed below
    if p in mem: o = mem[p]
    else:
        try: o = json.load(open(p, encoding="utf-8"))
        except Exception: continue
    hits = list(walk(o, ""))
    for h in hits[:5]: prob(f"{os.path.relpath(p, M)}{h} still reads {FROM!r}")
    if len(hits) > 5: prob(f"{os.path.relpath(p, M)}: {len(hits) - 5} more value(s) reading {FROM!r}")
for j in changed:
    if j.ind is None: prob(f"{os.path.relpath(j.path, M)}: its bytes do not reproduce in any known form (an indent, plain or escaped letters); never reflowed")

# ---- --check: the replay scan (hook c331) --------------------------------------------------------------------------------
# A merge that rewrites the live registry is undone anyway by a REPLAY, which is what reddened cycles 442 and 443: the
# standing fixers re-read every applied wave's delta files, and two older waves' correction rows still named new-2000.
# The forward map lives in the appliers that replay (never in a workshop file: a museum applier does not edit a wave), so
# a <kind>-corrections-<x>.json row is read as naming the survivor and counted as mapped here. Anything else at a
# promotion-id slot has no mapper and would replay the merged id: a problem, and the ruling is to re-file that row (or
# stamp the file) before the merge lands. Only --check pays for this walk; the window's own run never does.
if CHECK:
    import copy
    _rep_rows = _rep_files = _seen_files = 0
    _self = os.path.realpath(W)
    for _wv, _fp, _kind, _stamped in WI.replay_files(M, _WORKSHOP):
        if os.path.realpath(_wv) == _self: continue
        try: _raw = open(_fp, "rb").read()
        except OSError: continue
        if FROM.encode() not in _raw: continue
        _seen_files += 1
        _label = f"{os.path.basename(_wv)}/{os.path.basename(_fp)}"
        try: _o = json.loads(_raw.decode("utf-8"))
        except Exception:
            prob(f"replay: {_label} names {FROM!r} and is not readable JSON"); continue
        _cp = copy.deepcopy(_o)
        _rws = _cp if isinstance(_cp, list) else (_cp.get("corrections") or _cp.get("rows") or [_cp])
        _notes = WI.map_correction_rows(_kind, _rws, MAP) if _kind and isinstance(_rws, list) else []
        if _notes: _rep_rows += len(_notes); _rep_files += 1
        _left = sorted(set(WI.generic_hits(_cp, FROM)))
        for _h in _left[:3]:
            prob(f"replay: {_label}{_h} names {FROM!r} and no applier maps it forward: it would replay the merged wing "
                 f"(re-file the row, or stamp the file, before the merge lands)")
        if len(_left) > 3:
            prob(f"replay: {_label}: {len(_left) - 3} more value(s) reading {FROM!r} that no applier maps forward")
    print(f"WING-MERGE-REPLAY: {_seen_files} applied-wave delta file(s) name {FROM!r}; {_rep_rows} row value(s) in "
          f"{_rep_files} correction file(s) are mapped forward to {INTO} by wing_ids (hook c331)")

# ---- the stub pages ----------------------------------------------------------------------------------------------------------
into_row = next(r for r in PR if isinstance(r, dict) and r.get("id") == INTO)
into_name = html.escape(str(into_row.get("name") or INTO), quote=False)
from_name = html.escape(F["from_name"], quote=False)
def chrome_from(*cands):
    for c in cands:
        if os.path.isfile(c):
            t = read(c)
            if "<!-- chrome:head:end -->" in t and "<!-- chrome:footer:start -->" in t:
                return t.split("<!-- chrome:head:end -->")[0] + "<!-- chrome:head:end -->", "<!-- chrome:footer:start -->" + t.split("<!-- chrome:footer:start -->", 1)[1]
    return None, None
head, foot = chrome_from(f"{M}/promotions/{FROM}/index.html", f"{M}/promotions/{INTO}/index.html")
pages = {}
if head is None: prob("no wing page carries the chrome markers to build the stub pages from")
else:
    def page(title, label, body):
        h = re.sub(r"<title>.*?</title>", lambda m: f"<title>{title} &mdash; E-WRESTLING MUSEUM</title>", head, count=1, flags=re.S)
        f = re.sub(r'(THE E-WRESTLING MUSEUM <span class="rule">/</span> ).*?( <span class="rule">/</span>)', lambda m: m.group(1) + label + m.group(2), foot, count=1, flags=re.S)
        return h + "\n\n" + body + "\n\n" + f
    doc_items = []
    for d in DOCS:
        t = read(f"{M}{d}") if os.path.isfile(f"{M}{d}") else ""
        mt = re.search(r"<title>(.*?)</title>", t, re.S)
        lab = re.sub(r"\s*&mdash;\s*E-WRESTLING MUSEUM\s*$", "", mt.group(1).strip()) if mt else os.path.basename(d)[:-5]
        doc_items.append(f'<li><a href="{d}">{lab}</a></li>')
    into_link = f'<a href="/promotions/{INTO}/">{into_name}</a>'
    lede = html.escape(F["stub_lede"].strip(), quote=False)
    # hook c465 (lane BODYHREF, 2026-10-22): the two stub pages' own links are the served address (no ".html")
    pages["index.html"] = page(from_name, from_name, f'''<main class="wrap">
  <p class="crumb"><a href="/">Museum</a> &nbsp;/&nbsp; <a href="/promotions">Wings</a> &nbsp;/&nbsp; {from_name}</p>
  <h1>{from_name}</h1>
  <p class="lede">{lede} It is now part of {into_link}.</p>
  <p>The documents first served under this address keep it: <a href="/promotions/{FROM}/holdings">the documents held here</a>. Every record, title and reign of this wing now lives on {into_link}.</p>''')
    pages["holdings.html"] = page(f"{from_name} &mdash; held documents", from_name, f'''<main class="wrap">
  <p class="crumb"><a href="/">Museum</a> &nbsp;/&nbsp; <a href="/promotions">Wings</a> &nbsp;/&nbsp; <a href="/promotions/{FROM}/">{from_name}</a> &nbsp;/&nbsp; held documents</p>
  <h1>{from_name} &mdash; held documents</h1>
  <p class="lede">These documents keep their addresses here; they belong to {into_link}.</p>
  <ul class="archive-list">
{chr(10).join("    " + x for x in doc_items)}
  </ul>''')
page_writes = {}
for fn, txt in pages.items():
    p = f"{M}/promotions/{FROM}/{fn}"
    if not os.path.isfile(p) or read(p) != txt: page_writes[p] = txt

# ---- whitespace, then write ---------------------------------------------------------------------------------------------------
out = {j.path: j.dump() for j in changed if j.ind is not None}
out.update(page_writes)
for p, t in out.items():
    for n, l in enumerate(t.split("\n"), 1):
        if l != l.rstrip(" \t"): prob(f"{os.path.relpath(p, M)}:{n}: trailing whitespace in what would be written"); break
    if t.endswith("\n\n"): prob(f"{os.path.relpath(p, M)}: a blank line at EOF in what would be written")
if P: fail()
moved = sum(1 for x in plan if x[2] != "done")
summary = (f"wing-merge {FROM} -> {INTO}: {moved} record(s) moved ({sum(1 for x in plan if x[2] == 'done')} already home), "
           f"{n_docs} document row(s) re-pointed, {n_edges} edge(s) removed, alias {'present' if alias_done else 'added'}, "
           f"wing row {'removed' if PJ in changed else 'already gone'}, {len(REF)} other reference(s) rewritten, "
           f"{len(page_writes)} stub page(s) written; epitaph authorship: {au_note}")
if CHECK:
    print(check_head()); print("WING-MERGE: 0 problem(s)"); sys.exit(0)
if DRY:
    print("DRY " + summary + f"; would write {len(out)} file(s): " + ", ".join(sorted(os.path.relpath(p, M) for p in out))); sys.exit(0)
# shards before the registry rows, the wing row last but one (a failure part-way leaves the wing row standing, so a re-run finishes)
order = sorted(out, key=lambda p: (0 if p.startswith(S + "/") and f"/{INTO}/" in p else 1 if p.startswith(S + "/") else
                                   3 if p == PJ.path else 4 if p in page_writes else 2))
for p in order:
    tmp = f"{os.path.dirname(p)}/.c104-{os.path.basename(p)}.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh: fh.write(out[p])
    os.chmod(tmp, os.stat(p).st_mode & 0o777 if os.path.exists(p) else 0o644)
    os.replace(tmp, p)
rm = 0
d = f"{S}/{FROM}"
if os.path.isdir(d):
    left = [x for x in os.listdir(d) if not (x in {f"{k}.json" for k in KINDS} and read(f"{d}/{x}").strip() == "[]")]
    if left: print(f"wing-merge: data/shards/{FROM}/ still holds {left}; left in place")
    else:
        for x in os.listdir(d): os.remove(f"{d}/{x}"); rm += 1
        try: os.rmdir(d)
        except OSError as e:                                 # hook c293: every file landed; only the empty directory is left
            print(summary + f"; data/shards/{FROM}/ emptied but NOT removed ({e.strerror}): exit 3, so the window does not stamp "
                  "the file and the next run (a no-op otherwise) removes it"); sys.exit(3)
print(summary + (f"; data/shards/{FROM}/ removed ({rm} empty file(s))" if rm else ""))
