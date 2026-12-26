#!/usr/bin/env python3
"""Standing preflight fixer (2026-09-26, preflight 190: wave-COORD-DESK-RULINGS-0926-B retired argyle-pure under the Janitor's
D62 and the PURE rp "Testing" still named it in involves[]; registry-validate refuses an rp tied to an unknown character).
A plain retirement (characters-retire.json, no alias target) leaves nothing to repoint to, so repoint-retired.py can't help.
The ledger is every APPLIED wave's delta/data/characters-retire.json in the workshop. An id on that ledger that is neither a
live character/unit nor an alias is removed from rps' involves[] and references[]. Any other unknown id is left alone for
registry-validate to report (it may be a typo, not a retirement). Idempotent.

SCOPED SCAN (lane RPLINKS1, 2026-11-28; REPLACES hook c67's cached walk of the whole workshop, 2026-10-05 D308).
c67 cached a walk of every non-hidden directory reachable from the workshop and so still stat'ed all of them every
run (2,477,066 in cycle 931), nearly all of it lane scratch, trash, snapshots and vault symlinks that can never
hold a wave; and its manifest was written only at the END of a run, so a run killed at the step limit wrote none
(and, on any doubt, deleted the one it had) and the next run walked the whole workshop again. Cycles 932 and 933
both hit the 900 s step limit that way and landed nothing. A characters-retire.json this ledger can use only ever
lives in <wave dir>/delta/data/, and a wave dir only ever lives ONE level down a WAVE_TREES root (museum
ops/config.env — the one list every ops script reads, as _common.sh's ops_wave_dirs does: find
"$WORKSHOP_ROOT/$t" -maxdepth 1 -type d -name 'wave-*'). This lists exactly those roots and tests each child for
delta/data/characters-retire.json: about ten thousand stats, no cache to lose, nothing a kill can compound. The
wave-* name filter is deliberately NOT applied, so a wave dir named otherwise is still found. WAVE_TREES comes
from the environment (every ops script exports it) or, run by hand, from ops/config.env's own default list — never
a second copy of that list (the 2026-09-14 finding: thirteen READY waves missed by a glob list that lived in eight
derived scripts). --full, --no-manifest, RPLINKS_MODE and FIXERS_MODE are accepted and do nothing."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
import json, glob
import hashlib, os, stat, sys, time
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
# ---- the scoped scan (lane RPLINKS1, 2026-11-28; replaces hook c67's cached whole-workshop walk) ----------------
# Where a usable characters-retire.json can live at all: <wave dir>/delta/data/, one level down a WAVE_TREES root.
# Nothing under ops-scratch, a lane dir, trash, a snapshot or a cache is reached, and there is no manifest, so a
# run killed at the step limit costs the next run nothing (cycles 932 and 933 died compounding exactly that).
def _wave_trees():
    v = _os.environ.get('WAVE_TREES')
    if not v:
        import re as _re
        try: raw = open(_os.path.join(_ROOT, 'ops', 'config.env'), encoding='utf-8').read()
        except OSError: raw = ''
        m = _re.search(r'WAVE_TREES="\$\{WAVE_TREES:-(.*?)\}"', raw, _re.S)
        v = m.group(1) if m else ''
    return [t.strip() for t in v.splitlines() if t.strip()]
retire_files, _trees, _kids, _miss = [], 0, 0, []
for _t in _wave_trees():
    _tr = os.path.join(_WORKSHOP, _t)
    try: _names = sorted(os.listdir(_tr))
    except OSError: _miss.append(_t); continue
    _trees += 1
    for _n in _names:
        if _n.startswith('.'): continue
        _kids += 1
        _rf = os.path.join(_tr, _n, 'delta', 'data', 'characters-retire.json')
        if os.path.exists(_rf): retire_files.append(_rf)
print(f'fix-retired-rp-links: scoped scan; {_trees} wave tree(s) read, {len(_miss)} absent, '
      f'{_kids} wave dir(s), {len(retire_files)} retire file(s)')
retired = set()
for f in retire_files:
    if not _os.path.exists(f.split('/delta/data/')[0] + '/APPLIED'): continue
    try: retired |= {r['id'] for r in json.load(open(f, encoding='utf-8')) if isinstance(r, dict) and r.get('id')}
    except Exception: pass
live = set()
for f in glob.glob(f'{_ROOT}/data/shards/*/characters.json') + glob.glob(f'{_ROOT}/data/shards/*/units.json'):
    try: live |= {r['id'] for r in json.load(open(f, encoding='utf-8')) if isinstance(r, dict) and r.get('id')}
    except Exception: pass
try: aliased = {a['from'] for a in json.load(open(f'{_ROOT}/data/aliases.json', encoding='utf-8'))['aliases']}
except Exception: aliased = set()
gone = retired - live - aliased
n = 0; where = []; kept = []
for sf in glob.glob(f'{_ROOT}/data/shards/*/rps.json'):
    try: R = json.load(open(sf, encoding='utf-8'))
    except Exception: continue
    if not isinstance(R, list): continue
    ch = False
    for r in R:
        if not isinstance(r, dict): continue
        for k in ('involves', 'references'):
            v = r.get(k)
            if isinstance(v, list) and any(x in gone for x in v):
                # hook c106 (the Janitor's D407): a roleplay no fed claims (no `promotion`) is attached to its characters by
                # `involves` alone. Never empty it: the row is reported and left for registry-validate's hard check.
                if k == 'involves' and 'promotion' not in r and not [x for x in v if x not in gone]:
                    kept.append(r.get('id')); continue
                r[k] = [x for x in v if x not in gone]; ch = True; n += 1; where.append(r.get('id'))
    if ch: json.dump(R, open(sf, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); open(sf, 'a').write('\n')
print(f'fix-retired-rp-links: {len(gone)} retired id(s) on the ledger; rp links removed {n}' + (f' ({", ".join(where[:8])})' if where else ''))
if kept: print(f'fix-retired-rp-links: REPORT {len(kept)} roleplay(s) with no promotion would lose every involves id; left unchanged for the coordinator: {", ".join(str(x) for x in kept[:8])}')
# ---- c528 part B (hook c528, lane WDFANDOM1, 2026-10-28; GAVELS D775, "withdraw all three wings now") -------------------
# A plain retirement also leaves rows in data/relationships.json, data/inductions.json and data/aliases.json naming the
# retired id, and registry-validate hard-fails each ("references unknown entity", "does not resolve to any entity", an
# alias "to" that does not resolve). D775 retires every record of three Fandom-sourced wings at once (obw: 34 edges and
# 16 hall-of-fame inductions; hcw-2010: 189 edges and one merged alias whose survivor is retired). The ledger is the one
# above (every APPLIED wave's characters-retire.json) plus the units-retire.json beside each of those files; an id on it
# that is neither a live character/unit nor an alias `from` is gone, exactly as above. Then:
#   relationships.json  a row with either end gone is dropped;
#   inductions.json     a row whose inductee is a gone id is dropped (an unminted inductee, an object, is never touched);
#   aliases.json        a row whose `to` is gone and whose `from` is not live is dropped: the merged id's survivor was
#                       retired with no survivor of its own, so nothing is left to forward it to.
# A file is rewritten only when a row is dropped, in its own indent, through a temporary file and an atomic rename.
# Idempotent. One line of counts.
def _c528_write(p, raw, obj):
    import re as _re
    _m = _re.match(r"[\[{][ \t]*\n( +)\S", raw[:256])
    out = json.dumps(obj, ensure_ascii=False, indent=len(_m.group(1)) if _m else 1) + ("\n" if raw.endswith("\n") else "")
    if out == raw:
        return False
    tmp = '%s.c528.%d.tmp' % (p, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as fh:
        fh.write(out)
    os.replace(tmp, p)
    return True
_c528_ret = set(retired)
for f in retire_files:
    if not _os.path.exists(f.split('/delta/data/')[0] + '/APPLIED'): continue
    try: _c528_ret |= {r['id'] for r in json.load(open(f[:-len('characters-retire.json')] + 'units-retire.json', encoding='utf-8')) if isinstance(r, dict) and r.get('id')}
    except Exception: pass
_c528_gone = _c528_ret - live - aliased
_c528_n = {'relationships': 0, 'inductions': 0, 'aliases': 0}
for _fn, _key, _drop in (('relationships.json', 'relationships', lambda r: r.get('a') in _c528_gone or r.get('b') in _c528_gone),
                         ('inductions.json', 'inductions', lambda r: isinstance(r.get('inductee'), str) and r['inductee'] in _c528_gone),
                         ('aliases.json', 'aliases', lambda r: r.get('to') in _c528_gone and r.get('from') not in live)):
    _p = f'{_ROOT}/data/{_fn}'
    try:
        _raw = open(_p, encoding='utf-8').read(); _d = json.loads(_raw)
    except Exception: continue
    _rows = _d.get(_key) if isinstance(_d, dict) else None
    if not isinstance(_rows, list) or not _c528_gone: continue
    _keep = [r for r in _rows if not (isinstance(r, dict) and _drop(r))]
    if len(_keep) != len(_rows):
        _c528_n[_key] = len(_rows) - len(_keep); _d[_key] = _keep; _c528_write(_p, _raw, _d)
print('fix-retired-rp-links: hook c528: rows naming a gone id dropped -- relationships %d, inductions %d, aliases %d'
      % (_c528_n['relationships'], _c528_n['inductions'], _c528_n['aliases']))
# ---- end c528 part B (relationships, inductions and aliases naming a gone id)
