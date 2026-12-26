#!/usr/bin/env python3
"""wing_ids (hook c331, 2026-10-13; board card wing-merge-cross-shard): THE ONE table of the registry slots that hold a
PROMOTION id, plus the one map from a retired wing id to its live survivor. No I/O but reading the registry; nothing here
writes a file, and nothing here ever touches a workshop file.

WHY ONE FILE (memory: fixes-must-persist, reuse-before-invent). wave-NEW-WING-MERGE-1012 folded new-2000 into
new-extreme-1996 and cycles 442 AND 443 both stopped at preflight on two values the merge never reached: a character in
ANOTHER shard (james-morgan-new-rspwf, data/shards/lvpwa-1999) whose tenure still named new-2000, and an rp moved into the
survivor's shard whose own `promotion` still read it. apply-wing-merge.py (hooks c104/c293) REFUSED the wave on its residual
scan but never rewrote anything, and two older APPLIED waves' correction rows still named the merged id, so the standing
fixers that replay every applied wave's correction files (apply-rps-corrections.py in ORDER.txt;
apply-characters-corrections.py in window A4) wrote it straight back. The merge (which rewrites) and the correction appliers
(which map a replayed value forward) therefore have to agree on exactly which fields are promotion ids: one table, read by
both, is the only shape in which they stay in step.

THE SLOTS, enumerated from docs/SCHEMA.md and then VERIFIED against the live registry (memory:
verify-doctrine-against-practice; the walk and its counts are in the hook's proof). Three things the doctrine alone gets
wrong, all settled by practice:
  * reigns.json rows DO carry `promotion` (141 live rows) although SCHEMA.md's Sharding section says they "carry no
    `promotion` field at all — never did";
  * rps.json `venue` is a promotion id (a community-hub row, D407), not a venues.json id as it is on shows.json;
  * units.json `members[].eras[]` holds YEARS ("1997"), not wing ids, so it is NOT a slot, however much it looks like
    relationships.json's `era` (which IS one).
Six slots sit in a MIXED namespace, where a wing id and something else share the field: relationships.json `era` (years
too), review-queue.json `candidates[]` (entity ids), frontier.json `community_presence[].hub` (hostnames),
promotions.json `provenance_notes[].subject` / `provenance_notes[].related[]` (entity ids, page paths) and
`identity[].with[]` (free text). A map applies to a value only where that value IS the retired wing id, so a mixed slot is
safe — unless a RECORD id equals the wing id, which the merge refuses for a ruling instead of guessing (its own guard).

NOT REWRITTEN, on purpose (NOT_REWRITTEN below): documents.json `wing` and affiliations.json `a`/`b` carry the merged
wing too, and apply-wing-merge already REFUSES a merge whose wing-merge.json leaves out a document row or an edge of the
merged wing (the Janitor's D413: a merge "leaves nothing of the merged wing out"). Rewriting them would silently excuse an
incomplete merge file, and an edge rewritten in place would mint a wing affiliated with itself. promotion-dates.json and
promotion-epitaph-authorship.json are the merge's own steps 4 and 4b, which DROP the merged wing's row rather than
re-point it.
"""
import glob as _glob
import json as _json
import os as _os
import re as _re

KINDS = ("characters", "units", "shows", "titles", "reigns", "rps", "awards")

# Each slot is (spec, own, omit_when_empty). `spec` is read against ONE row: a dotted path whose segments may end in
# `[]` (a list), and whose last segment is either a scalar key or a `[]` list of scalars. `own` names the row field whose
# value a mapped LIST entry must not duplicate — a show never co-hosts with itself (registry-validate.mjs: a HARD
# failure), a wing is never its own identity twin or its own provenance relation; such an entry is DROPPED, not mapped.
# `omit_when_empty` says what happens when that drop empties the list: True omits the key, because the schema itself
# says absence is the normal state (CURATION.md v121(b) on also_promotions: "a show staged by one wing simply omits
# it"; registry-validate soft-warns on a present-but-empty one). Every other list REFUSES instead of being emptied:
# an identity assertion or a provenance relation whose only counterpart the merge has just dissolved is a claim about
# the surviving wing itself, and where those words go is a ruling, not a rewrite (the same posture step 4b takes for a
# human-written epitaph's authorship row; memory: care-notes-dont-sanitise).
SHARD_SLOTS = {
    "characters":  (("tenures[].promotion", None, False),),
    "units":       (("tenures[].promotion", None, False),),
    "shows":       (("promotion", None, False), ("also_promotions[]", "promotion", True)),
    "titles":      (("promotion", None, False),),
    "reigns":      (("promotion", None, False),),
    "rps":         (("promotion", None, False), ("venue", None, False)),
    "awards":      (("promotion", None, False),),
}

# basename -> (the file's rows key, slots read against one row)
REGISTRY_SLOTS = {
    "essays.json":        ("essays",        (("linked.promotions[]", None, False),)),
    "frontier.json":      ("rows",          (("held_as", None, False), ("successor", None, False),
                                             ("community_presence[].hub", None, False))),
    "inductions.json":    ("inductions",    (("promotion", None, False),)),
    "promotions.json":    ("promotions",    (("identity[].with[]", "id", False), ("provenance_notes[].subject", None, False),
                                             ("provenance_notes[].related[]", "id", False))),
    "relationships.json": ("relationships", (("era", None, False),)),
    "review-queue.json":  ("review_queue",  (("candidates[]", None, False), ("gap_promotion", None, False))),
    "venues.json":        ("venues",        (("scope[]", None, False),)),
}

NOT_REWRITTEN = {
    "documents.json": "`wing`: apply-wing-merge step 2 re-points the rows wing-merge.json NAMES, and refuses a merge that "
                      "leaves one of the merged wing's document rows unnamed (D413). A blanket rewrite would excuse it.",
    "affiliations.json": "`a`/`b`: apply-wing-merge step 3 deletes the edges wing-merge.json names, and refuses an edge of "
                         "the merged wing it does not name. Rewriting an edge in place would mint a wing affiliated with itself.",
    "promotion-dates.json": "step 4 drops the merged wing's row and stamps the survivor's `updated`.",
    "promotion-epitaph-authorship.json": "step 4b (hook c293) drops the merged wing's row; it is never re-pointed.",
}


def _segs(spec):
    return spec.split(".")


def targets(row, spec):
    """Every (container, key) a slot spec reaches in one row, where container[key] is a string. Lists give (list, index)."""
    out = []
    segs = _segs(spec)

    def go(node, i):
        p = segs[i]
        last = i == len(segs) - 1
        if p.endswith("[]"):
            lst = node.get(p[:-2]) if isinstance(node, dict) else None
            if not isinstance(lst, list):
                return
            if last:
                for n, v in enumerate(lst):
                    if isinstance(v, str):
                        out.append((lst, n))
            else:
                for el in lst:
                    go(el, i + 1)
        elif isinstance(node, dict):
            if last:
                if isinstance(node.get(p), str):
                    out.append((node, p))
            else:
                go(node.get(p), i + 1)

    go(row, 0)
    return out


def _keysets():
    """The slot table's own terminal key names: scalars, and lists of promotion ids. Derived, never hand-listed."""
    leaf, lists = set(), set()
    for slots in list(SHARD_SLOTS.values()) + [s for _k, s in REGISTRY_SLOTS.values()]:
        for spec, _own, _omit in slots:
            last = _segs(spec)[-1]
            if last.endswith("[]"):
                lists.add(last[:-2])
            else:
                leaf.add(last)
    return leaf, lists


LEAF_KEYS, LIST_KEYS = _keysets()


def rows_of(obj, key):
    return obj if isinstance(obj, list) else (obj.get(key) or [])


def live_wings(root):
    p = f"{root}/data/promotions.json"
    return {r.get("id") for r in rows_of(_json.load(open(p, encoding="utf-8")), "promotions")
            if isinstance(r, dict) and r.get("id")}


def wing_map(root):
    """{retired wing id -> the live wing it is now}, read from data/aliases.json and resolved through chains.

    A row counts only where its `from` is NOT itself a live promotions.json row and the end of its chain IS one, so an
    entity alias never enters the map, and a wing id still in promotions.json is never mapped away. Mirrors
    fix-alias-chains.py's own walk (a cycle or a dead end is simply not mapped; that fixer owns reporting it)."""
    pids = live_wings(root)
    al = rows_of(_json.load(open(f"{root}/data/aliases.json", encoding="utf-8")), "aliases")
    to = {a["from"]: a["to"] for a in al
          if isinstance(a, dict) and isinstance(a.get("from"), str) and isinstance(a.get("to"), str)}
    out = {}
    for f in to:
        if f in pids:
            continue
        seen, cur = {f}, to[f]
        while cur not in pids and cur in to and cur not in seen:
            seen.add(cur)
            cur = to[cur]
        if cur in pids:
            out[f] = cur
    return out


def list_owner(row, spec):
    """For a spec ending in `name[]`, the (dict, name) pairs that hold each such list, so an emptied list's key can go."""
    segs = _segs(spec)
    if not segs[-1].endswith("[]"):
        return []
    name = segs[-1][:-2]
    if len(segs) == 1:
        return [(row, name)] if isinstance(row.get(name), list) else []
    return [(d, name) for d, _k in targets_dicts(row, segs[:-1]) if isinstance(d.get(name), list)]


def targets_dicts(row, segs):
    """Every (dict, None) a spec PREFIX reaches — the parents of its last segment."""
    out = []

    def go(node, i):
        if i == len(segs):
            if isinstance(node, dict):
                out.append((node, None))
            return
        p = segs[i]
        if p.endswith("[]"):
            lst = node.get(p[:-2]) if isinstance(node, dict) else None
            if isinstance(lst, list):
                for el in lst:
                    go(el, i + 1)
        elif isinstance(node, dict):
            go(node.get(p), i + 1)

    go(row, 0)
    return out


def rewrite(rows, slots, mapping):
    """Map every promotion-id slot value of each row through `mapping`, in place. Returns (lines, problems).

    A mapped LIST entry that would name the row's own `own` field, or duplicate an entry the list already holds, is
    DROPPED instead of written (a show never co-hosts with itself; a wing is never its own identity twin). If the drop
    empties the list, the slot's own `omit_when_empty` decides: the key is omitted where the schema says absence is
    normal, and otherwise the merge is REFUSED with the row named, because what is left is a claim about the surviving
    wing itself and that is a ruling."""
    out, probs = [], []
    for row in rows:
        if not isinstance(row, dict):
            continue
        rid = row.get("id")
        drops = []
        empt = {}
        for spec, own, omit in slots:
            for cont, key in targets(row, spec):
                v = cont[key]
                nv = mapping.get(v)
                if nv is None or nv == v:
                    continue
                if isinstance(cont, list):
                    ownv = row.get(own) if own else None
                    dup = any(x == nv for n, x in enumerate(cont) if n != key)
                    if nv == ownv or dup:
                        drops.append((cont, key))
                        empt[id(cont)] = (spec, own, omit, cont)
                        out.append(f"{rid}: {spec} {v!r} dropped ({'the row itself' if nv == ownv else 'already named'})")
                        continue
                cont[key] = nv
                out.append(f"{rid}: {spec} {v!r} -> {nv!r}")
        for cont in {id(c): c for c, _k in drops}.values():
            for k in sorted({k for c, k in drops if c is cont}, reverse=True):
                del cont[k]
        for cid, (spec, _own, omit, cont) in empt.items():
            if cont:
                continue
            if not omit:
                probs.append(f"{rid}: {spec} would be left empty by the merge (its only value was this wing itself): "
                             f"a claim about the surviving wing, and where its words go is a ruling, not a rewrite")
                continue
            for d, name in list_owner(row, spec):
                if d.get(name) is cont:
                    del d[name]
                    out.append(f"{rid}: {spec} omitted (the list is empty; the schema's own normal state)")
    return out, probs


def _head(field):
    return _re.split(r"[.\[]", field, 1)[0]


def map_correction_rows(kind, rows, mapping):
    """A REPLAYED correction row reads as naming the survivor: every promotion-id slot value in the row's own `old`,
    `new` and `home` is mapped through `mapping`, in place, before the applier compares or writes anything.

    Both `old` and `new` are mapped, so the row stays internally consistent: the old-value guard still matches the live
    record (the premise did not move — the wing was merged, which is exactly what repoint-retired.py and
    fix-alias-chains.py already forward for every other kind of reference), and a tenure the merge has already rewritten
    is recognised as identical and never re-added. `home` (apply-characters-corrections.py's re-home key) is always a
    wing id. Returns one note per mapped value; rows are left untouched where nothing maps."""
    notes = []
    slots = SHARD_SLOTS.get(kind) or ()
    scalars = {spec for spec, _o, _e in slots if "." not in spec and not spec.endswith("[]")}
    for r in rows:
        if not isinstance(r, dict):
            continue
        fld = r.get("field")
        if not isinstance(fld, str):
            continue
        dotted = "." in fld or "[" in fld
        for key in ("old", "new", "home"):
            if key not in r:
                continue
            v = r[key]
            if isinstance(v, str):
                nv = mapping.get(v)
                if nv is None or nv == v:
                    continue
                if key == "home" or fld in scalars or (dotted and _segs(fld)[-1] in LEAF_KEYS):
                    r[key] = nv
                    notes.append(f"{r.get('id')}: {fld} {key} {v!r} -> {nv!r}")
            elif isinstance(v, (list, dict)):
                holder = {_head(fld): v}
                for spec, _own, _omit in slots:
                    if _segs(spec)[0].replace("[]", "") != _head(fld):
                        continue
                    for cont, k in targets(holder, spec):
                        ov = cont[k]
                        nv = mapping.get(ov)
                        if nv is None or nv == ov:
                            continue
                        cont[k] = nv
                        notes.append(f"{r.get('id')}: {fld} {key} {spec} {ov!r} -> {nv!r}")
    return notes


def generic_hits(obj, value, path=""):
    """Every place `value` sits in a promotion-id slot of an ARBITRARY delta file (an append, an enrich, a rows file):
    a scalar under one of the slot table's own leaf keys, or an entry of one of its list keys. Derived from the table,
    so a slot added above is seen here too."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str) and v == value and k in LEAF_KEYS:
                yield f"{path}.{k}"
            elif isinstance(v, list) and k in LIST_KEYS:
                for n, x in enumerate(v):
                    if x == value:
                        yield f"{path}.{k}[{n}]"
            for h in generic_hits(v, value, f"{path}.{k}"):
                yield h
    elif isinstance(obj, list):
        for n, v in enumerate(obj):
            for h in generic_hits(v, value, f"{path}[{n}]"):
                yield h


def wave_trees(root, workshop):
    """ops/config.env's WAVE_TREES, as every WAVE_TREES-walking fixer reads it (apply-rps-corrections.py's own copy)."""
    try:
        cfg = open(f"{root}/ops/config.env", encoding="utf-8").read()
    except OSError:
        return []
    m = _re.search(r'WAVE_TREES="\$\{WAVE_TREES:-(.*?)\}"', cfg, _re.S)
    raw = _os.environ.get("WAVE_TREES") or (m.group(1) if m else "")
    out = []
    for t in raw.split("\n"):
        t = t.strip()
        if t:
            out.append(t if _os.path.isabs(t) else _os.path.join(workshop, t))
    return out


CORR = _re.compile(r"^([a-z]+)-corrections-.+\.json$")


def replay_files(root, workshop, days=7):
    """Every applied wave's delta/data JSON file a standing fixer could still READ, as (wave, path, kind, stamped).

    The scope is the appliers' own: a wave with an APPLIED marker, and a file that either carries no `<file>.APPLIED`
    marker of its own (every WAVE_TREES-walking applier in ORDER.txt skips a stamped file) or is a
    <kind>-corrections-<x>.json in a wave whose APPLIED marker is younger than `days` — window A4 re-runs
    apply-characters-corrections.py over every wave in the window's scope and that applier reads no per-file marker at
    all, so a stamped correction file is still replayed, while every OTHER shape (registry-corrections.json,
    promotions-rows.json, the appends) is gated by its own marker and a stamped one never runs again. `kind` is the
    shard kind for a <kind>-corrections-<x>.json file, else None."""
    import time as _time
    now = _time.time()
    for tree in wave_trees(root, workshop):
        for d in _glob.glob(f"{tree}/**/delta/data", recursive=True):
            wave = d[: -len("/delta/data")]
            if not _os.path.exists(f"{wave}/APPLIED"):
                continue
            try:
                young = (now - _os.path.getmtime(f"{wave}/APPLIED")) < days * 86400
            except OSError:
                young = False
            try:
                with _os.scandir(d) as it:
                    names = {e.name for e in it if e.is_file()}
            except OSError:
                continue
            for n in sorted(names):
                if not n.endswith(".json"):
                    continue
                stamped = (n + ".APPLIED") in names
                m = CORR.match(n)
                kind = m.group(1) if m and m.group(1) in KINDS else None
                if stamped and not (young and kind):
                    continue
                yield wave, f"{d}/{n}", kind, stamped
