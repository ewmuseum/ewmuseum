#!/usr/bin/env python3
"""Standing preflight fixer (job J38b, 2026-09-27): lands a wave's delta/data/affiliations-corrections.json onto the
matching row of data/affiliations.json.

No applier has ever corrected an EXISTING affiliation edge — apply-affiliation-rows.py only appends new ones — so
wave-COORD-SELF-PORTRAY-A was stamped APPLIED with three note rewrites that never happened: all three rows still read
"the same self-portrayed ... persona" today, at exactly the indices the file recorded (265, 266, 267).

Row shape (the shape the lane filed, which is apply-corrections.py's {field, old, new} with the edge's own identity in
place of a slug): {a, b, nature, field, old, new, index_at_filing?}. The edge is found by (a, b, nature) — the same key
apply-affiliation-rows.py dedupes on — and `index_at_filing` is used only to confirm the match, never to address the
row, because the live file's indices move every time an edge is appended.

**The old value must match.** A correction lands only where the live field still equals `old` byte for byte; a stale
`old` is printed and left and the file is not marked (apply-collections-corrections.py's rule, and the same reason:
a correction whose premise has already changed is a ruling to re-take, not a write to force). Idempotent: once the
field equals `new`, the row is reported as already-correct and skipped. Model: apply-aliases-additions.py — every
APPLIED wave in WAVE_TREES, a per-file .APPLIED marker, --dry writes nothing.

TWO MORE FORMS (hook c447, 2026-10-22; the Janitor, chat 2026-10-21: an unheld side that names a held wing is re-pointed, and the
unheld twin of a held row is retired; wave-AFFIL-HELD-1022 filed 55 + 8). The edge is still named by its LIVE (a, b, nature):
  * a side re-point: field "a" or "b", old = the live side object (equal to the row's own a/b), new = {"id": <held promotions.json id>}.
    The side is replaced in place (the row keeps its index, nature, grade, period, source, note). Refused (left, file not marked) when
    the id is not a held promotion, when old is not the live side, or when the re-pointed edge would duplicate a row already live
    (the same a/b/nature). Idempotent: when no row matches the old edge and exactly one matches the re-pointed edge, it is skipped.
  * a retirement: field "retired", old null, new true or a reason string; optional folded_into = {a, b, nature} naming the held twin
    the unheld row folds into. The row is removed only when it still matches live exactly (a/b/nature, and no `retired` already on
    it) and, when folded_into is given, that twin stands live (a retirement never leaves a relation unrecorded). Idempotent: row
    absent AND the twin carrying this file's folded text rows = already retired (a row absent for any other reason is left).
Every other field behaves exactly as before (the original branch below is untouched).

ONE MORE FORM (hook c557, 2026-11-02; board card frontier-name-tags): an unheld side RENAMED in place. field "a" or "b", old = the live
side object {"name", "unheld": true}, new = exactly {"name": <non-empty, trimmed>, "unheld": true}. Refused (left, file not marked) on any
other key in old or new, when old is not the live side, when the name does not change, when the renamed edge would duplicate a live row
(the same a/b/nature) or name the other side. Idempotent: no row matches the old edge and exactly one matches the renamed edge = skipped.
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
import json, glob, re, time, sys

DRY = '--dry' in sys.argv
NAME = "affiliations-corrections.json"
# a correction may only touch a field the live rows already use; a new field on an edge is a schema change, not a fix
FIELDS = ("note", "source", "period", "status_note", "grade", "nature")
SIDE_FIELDS = ("a", "b")          # hook c447: a side re-point
RETIRE_FIELD = "retired"          # hook c447: a retirement

cfg = open(f"{_ROOT}/ops/config.env", encoding="utf-8").read()
m = re.search(r'WAVE_TREES="\$\{WAVE_TREES:-(.*?)\}"', cfg, re.S)
trees = [t.strip() for t in (_os.environ.get('WAVE_TREES') or (m.group(1) if m else "")).split("\n") if t.strip()]

AP = f"{_ROOT}/data/affiliations.json"; raw = open(AP, encoding="utf-8").read(); A = json.loads(raw)
rows = A if isinstance(A, list) else A["affiliations"]


def indent_of(text):
    obj = json.loads(text)
    for i in (1, 2, 4):
        if json.dumps(obj, ensure_ascii=False, indent=i) + ("\n" if text.endswith("\n") else "") == text:
            return i
    for line in text.split("\n")[1:]:
        if line.startswith(" "):
            return len(line) - len(line.lstrip(" "))
    return 1


def key(r):
    return (json.dumps(r.get("a"), sort_keys=True), json.dumps(r.get("b"), sort_keys=True), r.get("nature"))


_HELD = None
def held_ids():
    global _HELD
    if _HELD is None:
        P = json.load(open(f"{_ROOT}/data/promotions.json", encoding="utf-8"))
        _HELD = {p.get("id") for p in (P if isinstance(P, list) else P.get("promotions", [])) if isinstance(p, dict)}
    return _HELD


def label(c):
    a = (c.get("a") or {}); b = (c.get("b") or {})
    return f"{a.get('id') or a.get('name')} —{c.get('nature')}→ {b.get('id') or b.get('name')}"


files = []
for t in trees:
    base = t if _os.path.isabs(t) else _os.path.join(_WORKSHOP, t)
    for f in glob.glob(f"{base}/**/delta/data/{NAME}", recursive=True):
        wave = f.split("/delta/data/")[0]
        if not _os.path.exists(f"{wave}/APPLIED") or _os.path.exists(f + ".APPLIED"):
            continue
        files.append((f, wave))
files.sort()

fixed = already = seen = repointed = retired = 0
renamed = 0                                                  # hook c557
for f, wave in files:
    wn = _os.path.basename(wave)
    C = json.load(open(f, encoding="utf-8"))
    new = C if isinstance(C, list) else (C.get("corrections") or C.get("rows") or [C])
    ok = True
    for c in new or []:
        seen += 1
        if not isinstance(c, dict):
            print(f"apply-affiliations-corrections: {wn}: row is not an object; left"); ok = False; continue
        fld = c.get("field")
        if fld in SIDE_FIELDS:                                   # ---- hook c447: a side re-point
            tag = f"apply-affiliations-corrections: {wn}: {label(c)}: side {fld}"
            ns = c.get("new")
            if isinstance(ns, dict) and set(ns) == {"name", "unheld"}:   # ---- hook c557: an unheld side renamed in place
                o = c.get("old")
                if not (ns["unheld"] is True and isinstance(ns["name"], str) and ns["name"].strip() and ns["name"] == ns["name"].strip()):
                    print(f"{tag}: a rename's new must be exactly {{\"name\": <non-empty, trimmed>, \"unheld\": true}}; left"); ok = False; continue
                if not (isinstance(o, dict) and set(o) == {"name", "unheld"} and o.get("unheld") is True and o == c.get(fld)):
                    print(f"{tag}: a rename's old must be the live unheld side this row names ({{name, unheld: true}}); left"); ok = False; continue
                if o["name"] == ns["name"]:
                    print(f"{tag}: the rename does not change the name; left"); ok = False; continue
                moved = {k: (ns if k == fld else c.get(k)) for k in ("a", "b")}
                moved_key = (json.dumps(moved["a"], sort_keys=True), json.dumps(moved["b"], sort_keys=True), c.get("nature"))
                hits = [r for r in rows if key(r) == key(c)]
                twins = [r for r in rows if key(r) == moved_key]
                if not hits and len(twins) == 1:
                    already += 1
                    print(f"{tag}: already renamed; skipped"); continue
                if len(hits) != 1:
                    print(f"{tag}: {len(hits)} live edge(s) match that a/b/nature; left"); ok = False; continue
                if twins or moved["a"] == moved["b"]:
                    print(f"{tag}: the rename would {'duplicate a live edge (same a/b/nature)' if twins else 'make a self-edge'}; left"); ok = False; continue
                r = hits[0]; idx = rows.index(r)
                if c.get("index_at_filing") is not None and c["index_at_filing"] != idx:
                    print(f"{tag}: index moved {c['index_at_filing']} -> {idx} (matched on a/b/nature, which is the real key)")
                r[fld] = {"name": ns["name"], "unheld": True}; fixed += 1; renamed += 1
                print(f"{tag}: unheld side renamed at index {idx}")
                continue
            if not (isinstance(ns, dict) and set(ns) == {"id"} and isinstance(ns["id"], str)):
                print(f"{tag}: new must be exactly {{\"id\": <held wing id>}}; left"); ok = False; continue
            if "old" not in c or c["old"] != c.get(fld):
                print(f"{tag}: old is not the side this row names (the live side); left"); ok = False; continue
            if not isinstance(c["old"], dict) or c["old"].get("id"):
                print(f"{tag}: old is a held side already; a re-point moves an unheld side to a held wing; left"); ok = False; continue
            moved = {k: (ns if k == fld else c.get(k)) for k in ("a", "b")}
            moved_key = (json.dumps(moved["a"], sort_keys=True), json.dumps(moved["b"], sort_keys=True), c.get("nature"))
            hits = [r for r in rows if key(r) == key(c)]
            twins = [r for r in rows if key(r) == moved_key]
            if not hits and len(twins) == 1:
                already += 1
                print(f"{tag}: already points at {ns['id']}; skipped"); continue
            if len(hits) != 1:
                print(f"{tag}: {len(hits)} live edge(s) match that a/b/nature; left"); ok = False; continue
            if ns["id"] not in held_ids():
                print(f"{tag}: {ns['id']!r} is not a held promotion; left"); ok = False; continue
            if ns["id"] == (c.get("b") if fld == "a" else c.get("a") or {}).get("id") or twins:
                print(f"{tag}: re-pointing to {ns['id']} would {'make a self-edge' if not twins else 'duplicate a live edge (same a/b/nature)'}; left"); ok = False; continue
            r = hits[0]; idx = rows.index(r)
            if c.get("index_at_filing") is not None and c["index_at_filing"] != idx:
                print(f"{tag}: index moved {c['index_at_filing']} -> {idx} (matched on a/b/nature, which is the real key)")
            r[fld] = ns; fixed += 1; repointed += 1
            print(f"{tag}: re-pointed to {ns['id']} at index {idx}")
            continue
        if fld == RETIRE_FIELD:                                  # ---- hook c447: a retirement
            tag = f"apply-affiliations-corrections: {wn}: {label(c)}: retire"
            if "old" not in c or c["old"] is not None or not (c.get("new") is True or (isinstance(c.get("new"), str) and c["new"].strip())):
                print(f"{tag}: needs old null and new true or a reason string; left"); ok = False; continue
            fi = c.get("folded_into")
            if fi is not None and not (isinstance(fi, dict) and {"a", "b", "nature"} <= set(fi)):
                print(f"{tag}: folded_into must name the held twin as {{a, b, nature}}; left"); ok = False; continue
            twin_n = len([r for r in rows if key(r) == key(fi)]) if fi else None
            hits = [r for r in rows if key(r) == key(c)]
            if not hits and fi and twin_n == 1:
                # a true re-run only: the row is gone AND the held twin carries the text this file folds into it (at least one
                # note/source/period/... row of this file for the twin, every one reading its `new`). Otherwise a retire of a row
                # that never existed would pass just because its twin stands.
                tw = [r for r in rows if key(r) == key(fi)][0]
                fold = [x for x in new if isinstance(x, dict) and x.get("field") in FIELDS and "new" in x and key(x) == key(fi)]
                if fold and all(tw.get(x["field"]) == x["new"] for x in fold):
                    already += 1
                    print(f"{tag}: already retired (the row is gone and the held twin carries the folded text); skipped"); continue
                print(f"{tag}: no live row matches that a/b/nature, and the held twin does not carry folded text from this file to show a re-run; left"); ok = False; continue
            if len(hits) != 1:
                print(f"{tag}: {len(hits)} live edge(s) match that a/b/nature; left"); ok = False; continue
            if fi and twin_n != 1:
                print(f"{tag}: the held twin it folds into has {twin_n} live match(es), not 1; left"); ok = False; continue
            if hits[0].get(RETIRE_FIELD) is not None:
                print(f"{tag}: the live row already carries a `retired` value, so old is not null; left"); ok = False; continue
            idx = rows.index(hits[0]); del rows[idx]; fixed += 1; retired += 1
            print(f"{tag}: removed index {idx}")
            continue
        if fld not in FIELDS or "new" not in c:
            print(f"apply-affiliations-corrections: {wn}: {label(c)}: field {fld!r} is not a correctable edge field, or no new value; left"); ok = False; continue
        hits = [r for r in rows if key(r) == key(c)]
        if len(hits) != 1:
            print(f"apply-affiliations-corrections: {wn}: {label(c)}: {len(hits)} live edge(s) match that a/b/nature; left"); ok = False; continue
        r = hits[0]
        idx = rows.index(r)
        if c.get("index_at_filing") is not None and c["index_at_filing"] != idx:
            print(f"apply-affiliations-corrections: {wn}: {label(c)}: index moved {c['index_at_filing']} -> {idx} (matched on a/b/nature, which is the real key)")
        if r.get(fld) == c["new"]:
            already += 1
            print(f"apply-affiliations-corrections: {wn}: {label(c)}: {fld} already reads the corrected value; skipped")
            continue
        if "old" not in c:
            print(f"apply-affiliations-corrections: {wn}: {label(c)}: no old value to match against; left"); ok = False; continue
        if r.get(fld) != c["old"]:
            print(f"apply-affiliations-corrections: {wn}: {label(c)}: live {fld} does not match this row's own `old` — stale correction, left for a ruling"); ok = False; continue
        r[fld] = c["new"]                                   # in memory either way; only the FILE write is gated on --dry
        fixed += 1
        print(f"apply-affiliations-corrections: {wn}: {label(c)}: {fld} corrected at index {idx}")
    if ok and not DRY:
        open(f + ".APPLIED", "w").write(time.strftime("%Y-%m-%dT%H:%M:%S\n"))

if fixed and not DRY:
    ind = indent_of(raw)
    open(AP, "w", encoding="utf-8").write(json.dumps(A, ensure_ascii=False, indent=ind) + ("\n" if raw.endswith("\n") else ""))
print(("DRY " if DRY else "") + f"apply-affiliations-corrections: {fixed} field(s) corrected, {already} already correct, "
      f"{seen} row(s) read from {len(files)} file(s)"
      + (f" ({repointed} side(s) re-pointed, {retired} row(s) retired)" if repointed or retired else "")
      + (f" ({renamed} unheld side(s) renamed)" if renamed else ""))
