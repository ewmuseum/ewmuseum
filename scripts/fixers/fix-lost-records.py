#!/usr/bin/env python3
"""Standing preflight guard (2026-09-13, after four DECW characters vanished from their shard between chain 139 and
preflight 140b with no fixer claiming the deletion): any characters/units/titles/reigns/shows/rps/awards record whose id
is present in HEAD's shard but missing from the working shard is restored from HEAD — unless the id is listed in
the workshop's retired-ids.tsv (one id per line, with a reason: deliberate retirements such as one-record merges).
Prints what it restored; exits 0 always.

(2026-10-03, coordinator, cycle 248's red retries) A record MOVED between shards (fix-shard-assignment, a host-fed re-home)
is not lost: an id live in ANOTHER shard of the same kind is never restored. And a stale copy this guard restored on an
earlier retry (byte-identical to HEAD's copy in this shard, while the same id is live in another shard that HEAD did not
have it in) is removed again: preflight 248-r1 restored jesse-jamester, ickwa-hamunya-wmw and dread-pirate-roberts-rpw into
ptc after preflight 248 had moved them to gw/wmw/rpw, and registry-validate failed on the duplicates."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import json,subprocess,glob,os
M=f'{_ROOT}'; R=f'{_WORKSHOP}/desk/retired-ids.tsv'
retired=set()
if os.path.exists(R):
    for l in open(R,encoding='utf-8'):
        if l.strip() and not l.startswith('#'): retired.add(l.split('\t')[0].strip())
# (2026-09-24) merge-character.py records a merge's retired id in data/aliases.json, not in retired-ids.tsv; without this
# every merge of an already-committed record was undone here (138 restored at preflight 173, 44 at 174).
try:
    retired |= {a['from'] for a in json.load(open(f'{M}/data/aliases.json',encoding='utf-8')).get('aliases',[]) if isinstance(a,dict) and a.get('from')}
except Exception as _e: print('fix-lost-records: aliases.json unread:', _e)
restored=[]; unrestored=[]
def _rows(o,kind): return o if isinstance(o,list) else o.get(kind,[])
# --- READ WHAT CHANGED (hook c787, lane PREFLIGHTINC1, 2026-11-18) ---
# This guard ran `git show HEAD:<shard>` once per shard file -- 19,663 subprocesses a preflight, 87 s median, 103 s
# peak -- to compare each working shard with HEAD.  A shard file whose bytes are IDENTICAL to HEAD's can contribute
# NOTHING to either arm by construction: `miss` is HEAD's rows minus the working rows (empty), and `stale` needs a row
# that is byte-identical to HEAD's AND the same id live in ANOTHER shard that HEAD did not hold it in -- which means
# that other shard differs from HEAD.  So the files that must be read against HEAD are exactly: every shard file git
# reports as changed (committed since HEAD or dirty now), plus every unchanged file that shares an id with one of
# them.  The second set keeps the stale arm whole.  ANY DOUBT IS THE OLD PATH -- every file read against HEAD as
# before: no git, a failed git command, a rename/copy/delete, or a status line this does not understand.
# GAVELS 2026-11-17 "EVERY CYCLE CHECKS WHAT CHANGED".  Nothing about WHAT is restored or removed changes.
def _c787_changed():
    """Absolute paths of the changed shard files, or None for 'read every file' (any doubt)."""
    try:
        d=subprocess.run(['git','-C',M,'-c','core.quotePath=false','diff','--name-only','HEAD','--','data/shards'],
                         capture_output=True,text=True)
        s=subprocess.run(['git','-C',M,'-c','core.quotePath=false','status','--porcelain=1','-uall','--','data/shards'],
                         capture_output=True,text=True)
    except Exception: return None
    if d.returncode!=0 or s.returncode!=0 or d.stderr.strip() or s.stderr.strip(): return None
    out={os.path.join(M,p) for p in d.stdout.split('\n') if p}
    for line in s.stdout.split('\n'):
        if not line: continue
        if len(line)<4: return None
        xy,path=line[:2],line[3:]
        if xy[0] in 'RCD' or xy[1] in 'RCD' or '->' in path: return None
        if xy!='??' and not set(xy)<=set('AMT '): return None
        out.add(os.path.join(M,path))
    return out
_C787_FULL = (_os.environ.get('FIXERS_MODE','')=='full' or _os.environ.get('LOST_RECORDS_SCOPE','')=='off')
_C787_CH = None if _C787_FULL else _c787_changed()
if _C787_CH is None:
    _why = 'a full run' if _C787_FULL else 'git reported a state this scoping does not cover'
    print(f'fix-lost-records: every shard file is read against HEAD (hook c787: {_why})')
else:
    print(f'fix-lost-records: {len(_C787_CH)} changed shard file(s) since HEAD (hook c787)')
# --- end read what changed (c787) ---
for kind in ('characters','units','titles','reigns','shows','rps','awards'):
    _files=glob.glob(f'{M}/data/shards/*/{kind}.json')
    _where={}   # id -> set of shard files (working tree) holding it
    for _f in _files:
        try:
            for _x in _rows(json.load(open(_f,encoding='utf-8')),kind):
                if isinstance(_x,dict) and _x.get('id'): _where.setdefault(_x['id'],set()).add(_f)
        except Exception: pass
    # hook c787: the files whose ids also live in a changed file of this kind keep the stale arm whole.
    if _C787_CH is None:
        _read=_files
    else:
        _touch=set()
        for _i,_ws in _where.items():
            if _ws & _C787_CH: _touch|=_ws
        _read=[f for f in _files if f in _C787_CH or f in _touch]
    for f in _read:
        rel=os.path.relpath(f,M)
        r=subprocess.run(['git','-C',M,'show','HEAD:'+rel],capture_output=True,text=True)
        if r.returncode!=0: continue
        try: h=json.loads(r.stdout); cur=json.load(open(f,encoding='utf-8'))
        except Exception: continue
        hr=h if isinstance(h,list) else h.get(kind,[]); cr=cur if isinstance(cur,list) else cur.get(kind,[])
        cid={x.get('id') for x in cr if isinstance(x,dict)}
        miss=[x for x in hr if isinstance(x,dict) and x.get('id') and x['id'] not in cid and x['id'] not in retired
              and not (_where.get(x['id'],set())-{f})]          # moved to another shard: not lost
        # undo an earlier wrong restore: same id live in another shard that HEAD did not hold it in, and this shard's copy
        # is byte-identical to HEAD's copy here (so it is the stale restored one, not a live edit)
        _hd={x['id']:x for x in hr if isinstance(x,dict) and x.get('id')}
        stale=[]
        for x in cr:
            if not (isinstance(x,dict) and x.get('id') in _hd): continue
            others=_where.get(x['id'],set())-{f}
            if not others or x!=_hd[x['id']]: continue
            def _in_head(of):
                rr=subprocess.run(['git','-C',M,'show','HEAD:'+os.path.relpath(of,M)],capture_output=True,text=True)
                if rr.returncode!=0: return False
                try: return any(isinstance(y,dict) and y.get('id')==x['id'] for y in _rows(json.loads(rr.stdout),kind))
                except Exception: return True
            if not any(_in_head(of) for of in others): stale.append(x['id'])
        if stale:
            cr=[x for x in cr if not (isinstance(x,dict) and x.get('id') in stale)]
            unrestored+=[f"{rel.split('/')[2]}/{kind}:{i}" for i in stale]
        if miss or stale:
            cr.extend(miss)
            out=cr if isinstance(cur,list) else {**cur,kind:cr}
            # (2026-09-28) keep the file's OWN indent (rps shards are 1, 2 or 4 across wings; a fixed guess rewrote pcw's and
            # prime-2003's whole rps.json at the wrong indent during preflight 206)
            _dflt=(2 if kind in('characters','titles','reigns','awards') else 1)
            try:
                with open(f,encoding='utf-8') as _fh: _fh.readline(); _l=_fh.readline()
                _ind=(len(_l)-len(_l.lstrip(' '))) or _dflt
            except Exception: _ind=_dflt
            json.dump(out,open(f,'w',encoding='utf-8'),ensure_ascii=False,indent=_ind); open(f,'a').write('\n')
            restored+= [f"{rel.split('/')[2]}/{kind}:{x['id']}" for x in miss]
print('fix-lost-records: restored',len(restored),('| '+', '.join(restored[:10])) if restored else '', ('| stale restored copies removed: '+', '.join(unrestored[:10])) if unrestored else '')
