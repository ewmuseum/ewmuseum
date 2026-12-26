#!/usr/bin/env python3
"""Standing (hook c973, lane PORTRAY972, 2026-12-05): a shard record carrying `portrayal_role` with
no `portrayal_of` gets portrayal_of = the figure its own `portrays` entry already names.

THE INCIDENT. Cycle 972's preflight stopped (PREFLIGHT_RC=1, 3 failure lines) on registry-validate's
v78(g)/D430 companion test -- 'carries "portrayal_role" but no "portrayal_of"' -- on three character
records of one wing. The rows had been appended to the worktree by the window's own
apply-shard-append.py when a wave landed, and nothing could reach them afterwards: the append applier
skips an id already on file, and apply-characters-corrections.py runs in the WINDOW, which a red
preflight never gets to. The cycle stopped again the same way at 973. A row of this shape has exactly
one honest reading, and it is already written on the row: portrayal_of is the NARROW FACET on the
general external-figure link (CURATION v78(d)), so the figure is the one the row's own `portrays`
entry names. This fixer writes that, idempotently, and nothing else.

THE RULE, exactly as registry-validate.mjs states it (read from the validator at run time, never
copied here, so it cannot drift; the fixer does nothing at all if either line cannot be read):
  - the row carries the portrayal_role KEY and not the portrayal_of KEY (the validator tests keys);
  - its `portrays` (a list, or one object read as a list of one) holds EXACTLY ONE entry whose figure
    resolves in data/external-figures.json with a type the v78 facet governs (the validator's own
    `!["real-person", "historical-figure", "religious-figure"].includes(figure.type)` line);
  - the figure is not itself a depiction id (v78(d): portrayal_of stays a bare external-figures id);
  - and the record's id is promotion-qualified -- it ends in the promotion its own tenures name, or in
    its shard's wing id (v78(b)): an id that is not is left for a curator, never guessed.
A row that fails any of those is LEFT AS WRITTEN with one line naming it, because the remedy is then a
reading, not a default: two candidate figures, a figure that does not resolve, a fictional or brand
namesake (which carries a bare `portrays` link and no role words), or a bare id.
Idempotent: a second run finds nothing. Keeps each shard file's own indent.
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
import json, glob, re, sys

TAG = "fix-portrayal-role-needs-of"

if _live_running("^(sh -c )?node scripts/(privacy-check|cross-reference|validate|registry-validate|build-data)", _ROOT):
    print(TAG + ": gate/render running — skipped"); sys.exit(0)

RV = _os.path.join(_ROOT, "scripts", "registry-validate.mjs")
try:
    with open(RV, encoding="utf-8") as fh:
        _rv = fh.read()
except OSError as e:
    print("%s: scripts/registry-validate.mjs could not be read (%s) — nothing written, the rule is read "
          "from the validator and is never copied here" % (TAG, type(e).__name__)); sys.exit(0)

_m = re.search(r'!\[([^\]]*)\]\.includes\(figure\.type\)', _rv)
if _m is None:
    print("%s: the validator carries no `![...].includes(figure.type)` line (the v78 figure-type list moved "
          "or was renamed) — nothing written; re-cut this fixer on the validator as it now reads" % TAG)
    sys.exit(0)
FIGTYPES = set(re.findall(r'"([^"\\]*)"', _m.group(1)))
if not FIGTYPES:
    print("%s: the validator's figure-type list read no types — nothing written" % TAG); sys.exit(0)
if not re.search(r'if\s*\("portrayal_role"\s+in\s+e\)', _rv) or "portrayal_of" not in _rv:
    print("%s: the validator carries no `portrayal_role in e` block — nothing written" % TAG); sys.exit(0)

FIG = _os.path.join(_ROOT, "data", "external-figures.json")
try:
    with open(FIG, encoding="utf-8") as fh:
        _f = json.load(fh)
except (OSError, ValueError) as e:
    print("%s: data/external-figures.json could not be read (%s) — nothing written" % (TAG, type(e).__name__))
    sys.exit(0)
rows = _f.get("external_figures") if isinstance(_f, dict) else _f
if not isinstance(rows, list):
    print("%s: data/external-figures.json has no external_figures list — nothing written" % TAG); sys.exit(0)
ftype, depictions = {}, set()
for f in rows:
    if not isinstance(f, dict) or not isinstance(f.get("id"), str):
        continue
    ftype[f["id"]] = f.get("type")
    for d in (f.get("depictions") or []):
        if isinstance(d, dict) and isinstance(d.get("id"), str):
            depictions.add(d["id"])


def indent_of(path):
    """apply-shard-append.py's rule (hook c26): keep the shard's OWN indent (1, 2 or 4)."""
    with open(path, encoding="utf-8") as fh:
        head = fh.read(256)
    m = re.match(r"[\[{][ \t]*\n( +)\S", head)
    return len(m.group(1)) if m else 1


filled = left = 0
for p in sorted(glob.glob(_os.path.join(_ROOT, "data", "shards", "*", "characters.json"))
                + glob.glob(_os.path.join(_ROOT, "data", "shards", "*", "units.json"))):
    wing = _os.path.basename(_os.path.dirname(p))
    try:
        with open(p, encoding="utf-8") as fh:
            recs = json.load(fh)
    except (OSError, ValueError):
        continue
    if not isinstance(recs, list):
        continue
    changed = False
    for r in recs:
        if not isinstance(r, dict) or "portrayal_role" not in r or "portrayal_of" in r:
            continue
        rid = r.get("id")
        if not isinstance(rid, str) or not rid:
            continue
        pl = r.get("portrays")
        pl = pl if isinstance(pl, list) else ([pl] if pl is not None else [])
        cands = sorted({pt["figure"] for pt in pl
                        if isinstance(pt, dict) and isinstance(pt.get("figure"), str)
                        and pt["figure"] not in depictions
                        and ftype.get(pt["figure"]) in FIGTYPES})
        if len(cands) != 1:
            print("%s: %s carries portrayal_role and no portrayal_of, and its portrays names %d figure(s) the "
                  "v78 facet governs — left for a curator's read (CURATION v78(d))" % (TAG, rid, len(cands)))
            left += 1
            continue
        promos = {t.get("promotion") for t in (r.get("tenures") or [])
                  if isinstance(t, dict) and isinstance(t.get("promotion"), str)}
        promos.add(wing)
        if not any(rid.endswith("-" + q) for q in promos if q):
            print("%s: %s carries portrayal_role and no portrayal_of, and its id is not promotion-qualified — "
                  "left for a curator's read (CURATION v78(b))" % (TAG, rid))
            left += 1
            continue
        r["portrayal_of"] = cands[0]
        filled += 1
        changed = True
    if changed:
        ind = indent_of(p)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(recs, fh, ensure_ascii=False, indent=ind)
            fh.write("\n")
print("%s: portrayal_of filled from the row's own portrays %d | left for a read %d" % (TAG, filled, left))
