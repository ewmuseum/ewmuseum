#!/usr/bin/env python3
"""Apply a wave's delta/data/page-corrections.json ([{page, old, new, why}]) to served pages: each `old` must occur exactly once
in the page (byte-matched) or the row is skipped and reported. Usage: apply-page-corrections.py <file>. Idempotent per row
(a row whose `new` is already present and `old` absent counts as applied).

2026-12-19 (lane PAGECORRPATH1, verifier OWNSITEV1's finding C1): THE `page` VALUE IS GUARDED BEFORE ANYTHING IS OPENED.
The join below used to take the row's `page` value as it stood -- no served-path test, no ".." test -- so a row could
rewrite any file this run can write (a machinery script, the gate's receipts register, the privacy check itself, or,
through "../archive", a workshop file). Every row is now put to the ONE guard, pagecorr_path.py, BEFORE the loop: a row
that fails refuses THE WHOLE FILE (exit 3, nothing opened, nothing written, no .APPLIED stamp), never a silent skip and
never a "fixed up" path. The refusal names the row's ordinal and the reason and no more of the path than its first
folder."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import json,sys,os
_dwb=sys.dont_write_bytecode; sys.dont_write_bytecode=True   # no .pyc of the guard under scripts/fixers (the window runs this without -B)
sys.path.insert(0, _TOOLS)
try: import pagecorr_path as _pcp   # THE ONE GUARD (no second copy of the test lives here)
finally: sys.dont_write_bytecode=_dwb
M=f'{_ROOT}'; f=sys.argv[1]; ok=skip=0
# ---- THE GUARD, BEFORE ANY FILE IS OPENED (lane PAGECORRPATH1, 2026-12-19; round 2) ----
# The corrections file is read through the guard's OWN reader, so a file that will not parse, and a
# row carrying `page` twice, are clean refusals (exit 3) and never a traceback.
rows,_why=_pcp.load_rows(f)
_bad=[(0,'',_why)] if _why is not None else _pcp.check_rows(rows, M, must_exist=True)
if _bad:
    print(f'apply-page-corrections: REFUSED -- {len(_bad)} row(s) of {len(rows) if isinstance(rows,list) else 0} name a path that is not a served page of this museum; the WHOLE file is refused and nothing is written')
    for _i,_v,_why2 in _bad[:20]: print('  ' + _pcp.refusal_line(_i, _v, _why2))
    if len(_bad)>20: print(f'  ... and {len(_bad)-20} more')
    sys.exit(3)
# ---- end the guard ----
for r in rows:
    p=os.path.join(M,_pcp.page_rel(r['page']));  # the guard has cleared this value and hands back its canonical relative form: no lstrip of our own
    if not os.path.exists(p): print('missing page:',r['page']); skip+=1; continue
    s=open(p,encoding='utf-8').read()
    if r['old'] not in s:
        if r['new'] in s: ok+=1; continue
        print('old not found:',r['page'],'|',r['old'][:60]); skip+=1; continue
    if s.count(r['old'])!=1: print('old not unique:',r['page']); skip+=1; continue
    open(p,'w',encoding='utf-8').write(s.replace(r['old'],r['new'],1)); ok+=1
print(f'apply-page-corrections: {os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(f))))} applied {ok} | skipped {skip}')
sys.exit(1 if skip else 0)  # 2026-09-27 J38d: a partial apply must not be stamped .APPLIED
