#!/usr/bin/env python3
"""fix-still-champion-untrue (lane REIGNEND1, 2026-12-26): take back the "still champion at the record end" the old
fix-end-how.py wrote over an end our own record knows.

fix-end-how.py's null branch filled every empty end_how that carried no lost date with
"still-champion-at-record-end". 682 of the 5,872 rows that now carry it are contradicted by a LATER reign of the same
title in the same shard: the belt demonstrably moved on, and the row says it never did. SCHEMA.md "Reign endings"
(line 1757) makes the enum optional and says absent means unrecorded, so the mend is to say nothing.

IT NEVER WRITES AN ENDING (the coordinator, 2026-12-26 23:29, on reader REIGNENDV's verdict): it only removes the
untrue claim. Reading an ending out of the next reign's prose got three rows wrong out of 144; what actually ended a
reign is a curator's reading, written by hand. See reign_end_rule.py, which holds the rule and the reasons.

WHAT IT TOUCHES: the `end_how` member of a contradicted row, and nothing else -- it rewrites each shard's own bytes
around that one member (never a re-serialisation), so a shard's indent, key order and every other character survive
untouched, and it re-parses the result and compares it field by field against the rows it meant to write before it
replaces the file. A row whose own how/note/source SAYS the holder was champion when the record ends is left exactly
as it stands, and so is every row the rule does not judge (no exact won date, a month/year/circa bound, co-holders, a
vacant, held-up, split or re-founded title, a next reign that starts from a vacancy).

Once per row, idempotent (a second run finds nothing), counted, prints every row it changes. Refuses while a gate runs."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
import reign_end_rule as _rer
import glob, json, os, re, sys

if _live_running("scripts/gate[.]sh", _ROOT):
    print("fix-still-champion-untrue: a gate is running — skipped"); sys.exit(0)

MEMBER = re.compile(r'"end_how"\s*:\s*"' + _rer.TARGET + r'"')
VERBOSE = _os.environ.get('REIGNEND_VERBOSE', '1') not in ('0', '', 'no')
stat = {'taken back': 0, 'left: the row says so itself': 0, 'left: a lost date of its own': 0,
        'left: not judged': 0, 'files': 0, 'skipped files': 0}
changed_rows = []


def cut(raw, a, b):
    """remove the member at [a,b) and exactly one of the commas around it, keeping every other byte"""
    i = a - 1
    while i >= 0 and raw[i] in ' \t\r\n':
        i -= 1
    if i >= 0 and raw[i] == ',':
        return raw[:i] + raw[b:]
    j = b
    while j < len(raw) and raw[j] in ' \t\r\n':
        j += 1
    if j < len(raw) and raw[j] == ',':
        j += 1
        while j < len(raw) and raw[j] in ' \t\r\n':
            j += 1
        return raw[:a] + raw[j:]
    return raw[:a] + raw[b:]          # the lone member of its object


for f in sorted(glob.glob(f"{_ROOT}/data/shards/*/reigns.json")):
    wing = f.split('/')[-2]
    raw = open(f, encoding='utf-8').read()
    rows = json.loads(raw)
    if not isinstance(rows, list):
        continue
    stat['files'] += 1
    byt = _rer.group_by_title(rows)
    marked = [r for r in rows if isinstance(r, dict) and r.get('end_how') == _rer.TARGET]
    plan = []                                     # (row, the next reign's id) in document order
    for r in marked:
        if _rer.says_still_champion(r):
            stat['left: the row says so itself'] += 1; plan.append((r, None)); continue
        if _rer.has_lost_date(r):
            stat['left: a lost date of its own'] += 1; plan.append((r, None)); continue
        verdict, why = _rer.judge(r, byt.get(r.get('title') or r.get('title_id')) or [r])
        if verdict != 'absent':
            stat['left: not judged'] += 1; plan.append((r, None)); continue
        plan.append((r, why))
    if not any(v for _r, v in plan):
        continue
    hits = list(MEMBER.finditer(raw))
    if len(hits) != len(plan):                    # the member text and the parsed rows must line up exactly
        print(f"fix-still-champion-untrue: {wing}: {len(hits)} member(s) in the text vs {len(plan)} row(s) — skipped")
        stat['skipped files'] += 1; continue
    want = json.loads(raw)                        # what the file must parse to afterwards
    wmarked = [r for r in want if isinstance(r, dict) and r.get('end_how') == _rer.TARGET]
    out = raw
    for (row, nxt), m, wrow in reversed(list(zip(plan, hits, wmarked))):
        if not nxt:
            continue
        out = cut(out, m.start(), m.end())
        del wrow['end_how']
        stat['taken back'] += 1
        changed_rows.append(f"{wing}:{row.get('id')} -> absent (a later reign stands: {nxt})")
    if json.loads(out) != want:                   # nothing but end_how may have moved
        print(f"fix-still-champion-untrue: {wing}: the rewrite would change more than end_how — skipped")
        stat['skipped files'] += 1; continue
    tmp = f + ".scutmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(out)
    os.replace(tmp, f)

print('fix-still-champion-untrue:', stat['taken back'], 'untrue claim(s) taken back to absent |',
      ', '.join(f"{k}: {v}" for k, v in stat.items() if k.startswith('left') or k == 'skipped files'))
if VERBOSE:
    for line in changed_rows:
        print('  ', line)
