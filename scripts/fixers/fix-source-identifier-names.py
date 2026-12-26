#!/usr/bin/env python3
"""Standing preflight fixer (hook c408, lane SRCIDFIX, 2026-10-18; the Janitor 2026-10-17 "Yes go ahead" on dropping
"(Spanish forum, years)" from the Spanish wings' names, and 2026-09-12 "If we fix something once it needs to persist").

WHY: a wing rename (a landed registry-corrections.json row {id|slug, field: "name", old, new}) changes data/promotions.json
and, through stamp-chrome (hook c407), every page title, crumb and footer. But a documents.json row's sources[].identifier
is minted by the wave that drafted the page and quotes the wing's label AS IT WAS ("SWS (Spanish forum, 2009-2010) board,
Promos..., post 7475"), and fix-provenance-block renders that string into the page's provenance "Source" line. Nothing
corrected it, so 77 rows on four renamed wings kept the old label, and every wave cut before a rename keeps minting it.

WHAT, on every run (idempotent; a second run finds nothing):
  * THE RENAME RECORD: every LANDED (file .APPLIED) delta/data/registry-corrections.json under the configured WAVE_TREES
    (ops/config.env, as the window and the sibling appliers read them); its rows with field "name" give, per wing id,
    the labels the wing carried before. No workshop beside the museum -> no record -> a no-op.
  * A label counts only when it is a DECORATED museum label -- it ends in one parenthetical, "X (...)" -- is not the
    wing's live registry name, is not the live name or an aka of ANY promotion, and is not a prefix of the live name
    (so a rewrite can never re-match). A bare acronym (an old "UWF" before "UWF (2001-07)") is never used: it is the
    board's own word in identifiers like "PTC forum, UWF, post N", not the museum's label.
  * THE MATCH, references only: in documents.json rows whose `wing` is that wing, a sources[i].identifier that BEGINS
    with the label (the whole identifier, or the label followed by a space or a comma) has that leading label replaced
    by the wing's LIVE registry name. Nothing else in the string, in the row or in the file changes; no other field is
    read for rewriting; no served page is touched (the next fix-provenance-block in the same preflight re-renders the
    Source line from the corrected row, chrome only).
  * documents.json is rewritten in its OWN serialisation (indent and ensure_ascii found by a byte round trip first; no
    match -> refused, nothing written), only when something changed, via a temp file and an atomic rename, mode kept.
  * --dry counts and prints, writes nothing. Skips while a gate or render runs on this museum.
Env: MUSEUM_ROOT, WORKSHOP_ROOT, WAVE_TREES. Exit 0, except 4 when the file's serialisation cannot be reproduced."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); from gate_detect import live_running as _live_running
import glob, json, re, sys
P = "fix-source-identifier-names"
DRY = '--dry' in sys.argv
if _live_running("scripts/gate[.]sh|^(sh -c )?node scripts/(privacy-check|cross-reference|validate|registry-validate|build-data)", _ROOT):
    print(f"{P}: a gate or render is running - skipped"); sys.exit(0)

cfg = open(f"{_ROOT}/ops/config.env", encoding="utf-8").read()
m = re.search(r'WAVE_TREES="\$\{WAVE_TREES:-(.*?)\}"', cfg, re.S)
trees = [t.strip() for t in (_os.environ.get('WAVE_TREES') or (m.group(1) if m else "")).split("\n") if t.strip()]

PR = json.load(open(f"{_ROOT}/data/promotions.json", encoding="utf-8"))
PR = PR["promotions"] if isinstance(PR, dict) else PR
live = {p["id"]: p["name"] for p in PR if isinstance(p, dict) and isinstance(p.get("id"), str) and isinstance(p.get("name"), str)}
taken = set()
for p in PR:
    if isinstance(p, dict):
        taken.add(p.get("name"))
        taken.update(a for a in (p.get("aka") or []) if isinstance(a, str))

DECORATED = re.compile(r".*\S \([^()]+\)")
olds = {}                                   # wing id -> {old label}
if _os.path.isdir(_WORKSHOP):
    for t in trees:
        base = t if _os.path.isabs(t) else _os.path.join(_WORKSHOP, t)
        for f in sorted(glob.glob(f"{base}/wave-*/delta/data/registry-corrections.json")):
            if not _os.path.exists(f + ".APPLIED"):
                continue                    # not landed: its rename is not the registry's yet
            try:
                C = json.load(open(f, encoding="utf-8"))
            except (OSError, ValueError):
                continue
            rows = C if isinstance(C, list) else (C.get("corrections") or C.get("rows") or [C])
            for r in rows if isinstance(rows, list) else []:
                if not isinstance(r, dict) or r.get("field") != "name":
                    continue
                w, old = r.get("id") or r.get("slug"), r.get("old")
                if w not in live or not isinstance(old, str):
                    continue
                name = live[w]
                if old == name or old in taken or name.startswith(old) or not DECORATED.fullmatch(old):
                    continue
                olds.setdefault(w, set()).add(old)
if not olds:
    print(f"{P}: no landed wing rename with a decorated old label (or no workshop); nothing to do"); sys.exit(0)

DP = f"{_ROOT}/data/documents.json"
raw = open(DP, encoding="utf-8").read()
D = json.loads(raw)
docs = D["documents"] if isinstance(D, dict) else D
changed, wings = 0, {}
for r in docs:
    if not isinstance(r, dict) or r.get("wing") not in olds:
        continue
    w = r["wing"]; labels = sorted(olds[w], key=len, reverse=True)
    for s in r.get("sources") or []:
        if not isinstance(s, dict) or not isinstance(s.get("identifier"), str):
            continue
        idf = s["identifier"]
        for o in labels:
            if idf == o or idf.startswith(o + " ") or idf.startswith(o + ","):
                s["identifier"] = live[w] + idf[len(o):]
                changed += 1; wings[w] = wings.get(w, 0) + 1
                break
if not changed:
    print(f"{P}: 0 identifiers to rewrite ({len(olds)} renamed wing(s) checked)"); sys.exit(0)
for w in sorted(wings):
    print(f"{P}: {w}: {wings[w]} identifier(s) -> {live[w]!r}")
if DRY:
    print(f"{P}: --dry: {changed} identifier(s) would be rewritten; nothing written"); sys.exit(0)

orig = json.loads(raw)
nl = "\n" if raw.endswith("\n") else ""
fmt = next(((i, ea) for i in (1, 2, 4, None) for ea in (False, True)
            if json.dumps(orig, indent=i, ensure_ascii=ea) + nl == raw), None)
del orig
if fmt is None:
    print(f"{P}: {DP} does not round-trip in any known indent; REFUSED, nothing written"); sys.exit(4)
out = json.dumps(D, indent=fmt[0], ensure_ascii=fmt[1]) + nl
tmp = DP + ".srcidnew"
with open(tmp, "w", encoding="utf-8", newline="") as fh:
    fh.write(out)
_os.chmod(tmp, _os.stat(DP).st_mode & 0o7777)
_os.replace(tmp, DP)
print(f"{P}: rewrote {changed} identifier(s) on {len(wings)} wing(s) (own indent {fmt[0]})")
