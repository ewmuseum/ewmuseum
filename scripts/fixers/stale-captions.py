#!/usr/bin/env python3
"""Standing window check (the Janitor 2026-09-12: the NCCW caption was written off one document and never refreshed):
list every wing whose caption_asof.evidence no longer matches its shard — served documents, shows, characters grew
since the caption was written. Writes the workshop's stale-captions.tsv (wing, written, then, now, served_docs) for a
captions lane; changes nothing in the museum."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import json,glob,os
M=f'{_ROOT}'; out=f'{_WORKSHOP}/desk/stale-captions.tsv'
d=json.load(open(f'{M}/data/promotions.json',encoding='utf-8')); rows=d if isinstance(d,list) else next(v for v in d.values() if isinstance(v,list))
def n(p):
    try:
        x=json.load(open(p,encoding='utf-8')); return len(x) if isinstance(x,list) else 0
    except Exception: return 0
stale=[]
for r in rows:
    ca=r.get('caption_asof') if isinstance(r.get('caption_asof'),dict) else {}; ev=ca.get('evidence') if isinstance(ca.get('evidence'),dict) else {}
    sid=r['id']; sh=f'{M}/data/shards/{sid}'
    now={'wrestlers':n(f'{sh}/characters.json'),'shows':n(f'{sh}/shows.json'),'rps':n(f'{sh}/rps.json'),'awards':n(f'{sh}/awards.json')}
    docs=len(glob.glob(f'{M}/promotions/{sid}/archive/*.html'))+len(glob.glob(f'{M}/promotions/{sid}/rp/*.html'))
    then={k:ev.get(k,0) for k in now}
    grew=sum(max(0,now[k]-then[k]) for k in now)
    if (ev and grew>=5) or (then.get('shows',0)==0 and now['shows']>=2) or (then.get('wrestlers',0)==0 and now['wrestlers']>=5):
        stale.append((sid,ca.get('written',''),json.dumps(then),json.dumps(now),docs))
stale.sort(key=lambda x:-x[4])
with open(out,'w',encoding='utf-8') as f:
    f.write('wing\tcaption_written\tevidence_then\tevidence_now\tserved_docs\n')
    for s in stale: f.write('\t'.join(map(str,s))+'\n')
print(f'stale-captions: {len(stale)} wings whose caption predates most of their holdings -> {out}')
# --- DEPTH AND CAPTION CONTRADICTED BY THE DOCUMENT COUNT (hook c919, lane WINGROW1, 2026-11-23) -------------------------
# A wave that adds documents to a LIVE wing leaves the row's count-literal words behind: depth "a single surviving document"
# (CURATION #depth-defined: "exactly what it says -- one document is the whole holding") and a caption written off "its one
# surviving card". The evidence test above counts shards (shows, characters), so a wing that grew by a rules sheet and a
# recruiting call never tripped it (WINGDOC1's re-point onto live wpwa-1998: 1 -> 3 documents). This pass counts the wing's
# rows in data/documents.json and writes desk/stale-depth.tsv (wing, depth, caption_says_one, served_docs,
# docs_since_caption) for the lane that files the wing's registry-corrections.json depth/caption rows (apply-corrections.py
# lands them; hook c919 there re-points the page's Depth row). Report only: nothing in the museum changes.
# KILL SWITCH: C919_OFF=1 in the environment, or WORKSHOP_ROOT/ops-scratch/C919-OFF (any file) -> this pass is skipped.
if not (os.environ.get('C919_OFF') == '1' or os.path.exists(os.path.join(_SCRATCH, 'C919-OFF'))):
    import re as _re
    _out2 = f'{_WORKSHOP}/desk/stale-depth.tsv'
    try:
        _dj = json.load(open(f'{M}/data/documents.json', encoding='utf-8'))
        _dl = _dj.get('documents', []) if isinstance(_dj, dict) else _dj
    except Exception as _e:
        _dl = None; print(f'stale-depth: data/documents.json unreadable ({_e}); skipped')
    if _dl is not None:
        _n = {}; _since = {}
        for _d in _dl:
            if isinstance(_d, dict) and _d.get('wing'):
                _n[_d['wing']] = _n.get(_d['wing'], 0) + 1
                _since.setdefault(_d['wing'], []).append(str(_d.get('served_since') or ''))
        _ONE = _re.compile(r'\b(one|single|only|lone|sole)\s+(surviving\s+)?(card|document|post|show|page|record)\b', _re.I)
        _LIT = {'a single surviving document': 1, 'two surviving documents': 2}
        _st = []
        for r in rows:
            sid = r.get('id'); k = _n.get(sid, 0); dp = r.get('depth'); cap = r.get('caption') or ''
            bad_depth = dp in _LIT and k > _LIT[dp]
            bad_cap = k > 1 and bool(_ONE.search(cap))
            if not (bad_depth or bad_cap): continue
            ca = r.get('caption_asof') if isinstance(r.get('caption_asof'), dict) else {}
            w = str(ca.get('written') or '')
            later = sum(1 for s in _since.get(sid, []) if w and s > w)
            _st.append((sid, dp if bad_depth else '', 'yes' if bad_cap else '', k, later))
        _st.sort(key=lambda x: (-x[4], -x[3], x[0]))
        with open(_out2, 'w', encoding='utf-8') as f:
            f.write('wing\tdepth_contradicted\tcaption_says_one\tserved_docs\tdocs_since_caption\n')
            for s in _st: f.write('\t'.join(map(str, s)) + '\n')
        print(f'stale-depth: {len(_st)} wings whose depth or caption counts fewer documents than they serve -> {_out2}')
# --- end c919 ------------------------------------------------------------------------------------------------------------
