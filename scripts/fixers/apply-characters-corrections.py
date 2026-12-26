#!/usr/bin/env python3
"""Apply a wave's delta/data/characters-corrections-*.json rows ({id, field, old, new}) to the museum shards.
tenures with old=null → append the new tenure(s) to the record (never at tenures[0]; the home wing stays first);
other fields → set when the current value equals `old`. Only records found by id are touched. Idempotent.
hook TWINLAW1: a tenure overlapping a standing stint is merged only where certain; otherwise appended as always with one "possible double" line.
Usage: apply-characters-corrections.py <wave dir>… (skips waves without an APPLIED marker)."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import json,glob,sys,os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))     # hook c331: python -I drops the script's own dir
import wing_ids as _WI                                               # hook c331: THE table of promotion-id slots
# ALIAS-FORWARD (hook c331, 2026-10-13; board card wing-merge-cross-shard): window A4 re-runs this applier over every wave
# in the window's scope, so a correction row filed BEFORE a wing merge is replayed AFTER it. Two such rows wrote new-2000
# back once wave-NEW-WING-MERGE-1012 had folded it into new-extreme-1996 -- a tenures row (old=null, appended to a
# character in another wing's shard) and an rps `promotion` row -- and cycles 442 AND 443 both stopped at preflight on
# them. Every promotion-id slot of a row's own old/new/home is now read through data/aliases.json first, so a replay
# writes the SURVIVING wing: the merged id cannot come back, and no museum applier edits a workshop file to achieve it.
# Both old and new are mapped, so the old-value guard still matches the live record (the premise did not move: the wing
# was merged) and a tenure the merge already rewrote is seen as identical and never re-added.
try: _WMAP = _WI.wing_map(_ROOT)
except Exception as _e: _WMAP = {}; print('apply-characters-corrections: the alias map is unreadable (%s); no wing is mapped forward this run' % _e)
M=f'{_ROOT}/data/shards'
# hook c686 (lane CHARCORRLOUD1, 2026-11-16; card apply-shard-paths-loud-skip-1115, the sibling of c685). LOUD SKIPS.
# Every runner reads this applier through `| tail -1` -- museum/scripts/ops/window.sh A4, standing-window-fixers.sh §3
# and every post-windowN-fixes.sh, which passes MANY waves in ONE call -- so a wave skipped for want of an APPLIED
# marker (the line a stacked proof that forgot `scratch-museum.sh mark` actually hits), a row whose `old` has moved,
# or an id no shard holds could all vanish behind a later wave's output. The LAST line this applier prints now names
# every one of them, and the opt-in --fail-on-skip exits 3. The rc is OTHERWISE UNCHANGED (0), because land-check.py's
# c458 and c600 projections RAISE on any non-zero rc and skips are normal on their one-wave tree.
_C686=[]
# hook c947 (lane MARKSTOP1, STALESKIP, 2026-11-26; staged). A SKIP THAT NEVER LANDED IS NOT A REPLAY LINE.
# Window A4 replays this applier over every wave touched in the last three days, so a row that LANDED and was later moved
# by another wave prints the same "old no longer matches" line as a row that NEVER landed -- 2,801 distinct lines in the
# logs since 11-20, of which only the never-landed ones lose work, and nothing read either. From here:
#   * a row is recorded LANDED in <corrections file>.CORR.LANDED (the PATHS.APPLIED precedent: row numbers + the file's sha256)
#     the moment it lands or is found landed;
#   * a skipped row that is in that record is counted ("landed earlier, changed since by a later writer") and is NOT a skip;
#   * a skipped row that is not in it never landed: one line to the append-only ledger <scratch>/stale-skips.tsv (UTC stamp,
#     window, wave base name, file kind, row number, field -- never a value or a record id; once per row) and an
#     APPLIED-PARTIAL marker beside the wave's APPLIED. APPLIED itself is untouched: A2 stamps it before A3/A4 run and the stacked
#     waves' elder check (c634/c903) reads it. The rc, the c686 last line and every shard write are as before.
#   * ROUND 6: the rc is EXACTLY the museum copy's in every mode (a landed-then-moved row leaves the printed list but still
#     counts toward --fail-on-skip's rc 3); the ledger's field column is a fixed list, else other-field; and the record, ledger
#     line and marker are written ONLY in a real window (WINDOW_LABEL set by window.sh and the live museum root) -- any other run is as before.
#   * a wave whose APPLIED is older than the ledger's own "since" line, with no record file yet, predates this hook: its rows
#     cannot be told apart, so it is left exactly as before.
import hashlib as _H, time as _T, re as _R
_SK_LEDGER=_SCRATCH+'/stale-skips.tsv'
_SK_SINCE=None
def _sk_since():
    global _SK_SINCE
    if _SK_SINCE is None:
        try:
            _l=open(_SK_LEDGER,encoding='utf-8').readline()
            _SK_SINCE=int(_l.split('=')[1]) if _l.startswith('# since=') else 0
        except FileNotFoundError:
            _SK_SINCE=int(_T.time())
            try: open(_SK_LEDGER,'a',encoding='utf-8').write('# since=%d\n# utc\twindow\twave\tfile_kind\trow\tfield\n'%_SK_SINCE)
            except Exception as _e: print('apply-characters-corrections: the stale-skip ledger cannot be created (%s)'%type(_e).__name__)
        except Exception: _SK_SINCE=0
    return _SK_SINCE
def _sk_sha(p): return _H.sha256(open(p,'rb').read()).hexdigest()
def _sk_read(cf):
    try:
        d=json.load(open(cf+'.CORR.LANDED',encoding='utf-8'))
        if d.get('sha256')==_sk_sha(cf): return set(d.get('landed') or []), True
        return set(), False          # the file was edited after its record: row numbers mean nothing
    except Exception: return set(), None   # no record yet
def _sk_write(cf,landed):
    try:
        _t=cf+'.CORR.LANDED.tmp'; json.dump({'applier':'apply-characters-corrections.py','sha256':_sk_sha(cf),'landed':sorted(landed)},open(_t,'w')); _os.replace(_t,cf+'.CORR.LANDED')
    except Exception as _e: print('apply-characters-corrections: cannot write the landed record (%s)'%type(_e).__name__)
_SK_FIELDS=frozenset(('caption','notes','note','epitaph','epitaph_asof','status_note','blurb','tenures','events','bestowals','conflict','source','sources','evidence','first_seen_in','first_seen','last_seen','digest','page','pages','name','full_name','qualifier','description','summary','title','vote_detail','hub','gallery','label','text','url','served_url','first_page','portrays','portrayal_of','portrayal_role','home','status','end_how','won','lost','event','reigns'))
# the record, the ledger line and the marker are written ONLY in a real window: window.sh exports WINDOW_LABEL and the museum
# is the live one. Every other run (a hand run, a lane run on a museum copy that holds live wave dirs) behaves as the museum copy always did.
_SK_REAL=bool(_os.environ.get('WINDOW_LABEL')) and _H.sha1(_os.path.realpath(_ROOT).encode()).hexdigest()=='2cae9e26a5ea9a985a9b5ac9a81fd704e15fd096'   # the sha1 of the live museum root's own real path: true on the live tree alone -- never a copy, an overlay or a fresh clone (re-cut it if the museum is ever moved or renamed)
_SK_MOVED_RC=0     # rows skipped but landed earlier: not printed, but they still count toward --fail-on-skip's rc 3
def _sk_field(f):
    f=f if isinstance(f,str) else ''
    f=_R.split(r'[.\[]',f,1)[0]
    return f if f in _SK_FIELDS else 'other-field'     # a FIXED list: a name-shaped field never reaches the ledger
_SK_ROW=None
def _c847_covers(k,lv,nv):
    # hook c847 (lane APPLYDROP1, 2026-11-20; coordinator brief APPLYDROP1). Does the LIVE value already carry
    # everything this row's value asserts? A dict/list is carried when every key/element of the row's value is
    # carried; last_seen when live reaches at least as far, first_seen when it starts at least as early; any other
    # string when live contains the row's own text. Used ONLY to decide whether a skip is worth a line: nothing is
    # written either way.
    if lv==nv: return True
    if isinstance(nv,dict) and isinstance(lv,dict): return all(kk in lv and _c847_covers(kk,lv[kk],vv) for kk,vv in nv.items())
    if isinstance(nv,list) and isinstance(lv,list): return all(any(_c847_covers(k,l,e) for l in lv) for e in nv)
    if isinstance(nv,str) and isinstance(lv,str):
        if k=='last_seen': return lv>=nv
        if k=='first_seen': return lv<=nv
        return nv in lv
    return False
# hook TWINLAW1 (lane TWINLAW1, 2026-12-26, ROUND 2 the small version; coordinator brief TWINLAW1). A SECOND STINT BESIDE THE
# FIRST IS MERGED ONLY WHERE IT IS CERTAIN; everything else is landed as this program always did, with ONE loud line.
# The law: one unbroken time on a wing is one stint; a gap over 90 days makes a new one; portrayals or roles the wing keeps apart are
# not a double. A tenure the falsy-old append or the merge onto a moved base would ADD is read against the record's stints of the
# same wing whose spans overlap it (both ends read as dates; a "by ..." or unreadable end is never read):
#   * CERTAIN = the same non-empty set of roles AND no key (ring name, mask, home town, finisher, weight, song, note, source ...)
#     held by both rows with different values. Then the wider span goes in the standing stint and what only the new row has is
#     ADDED to it; nothing of the standing row is ever overwritten. A date: where one end is the other's own year or month
#     (1998 and 1998-03-05) the exact one stands, else the wider. If the standing stint already covers the new one and
#     carries all it says, it is already applied: nothing is written, nothing is logged (a replay of a landed row is silent).
#   * NOT certain (roles differ without being apart, or any value differs, or an end is not a date): appended exactly as before,
#     and ONE line "possible double" is printed, counted on the wave's summary line and (real window) put in twin-merges.tsv.
#   * Roles that are APART (neither set holds the other) or portrayal keys that differ: not a double; no line.
#   * A whole-row rewrite is never changed: when its `new` holds an overlapping pair the live record did not hold, one
#     "possible double" line, nothing else.
# Never a stop: the rc and every other write are as before. The ledger line is (UTC, window, wave, merged|possible, wing).
_TW_N=[]      # (merged|possible, wing) of this wave
_TW_PK=('portrays','portrayal_of','portrayal_role','persona')
def _tw_d(s,end):
    s=s if isinstance(s,str) else ''
    if not _R.match(r'^\d{4}(-\d{2}(-\d{2})?)?$',s): return None
    return s+{4:('-12-31' if end else '-01-01'),7:('-31' if end else '-01')}.get(len(s),'')
def _tw_span(t):
    a=_tw_d(t.get('first_seen'),False)
    b=_tw_d(t.get('last_seen'),True) if t.get('last_seen') else (_tw_d(t.get('first_seen'),True) if a else None)
    return (a,b) if a and b else None
def _tw_roles(t):
    if isinstance(t.get('roles'),list) and t['roles']: return set(x.strip() for x in t['roles'] if isinstance(x,str) and x.strip())
    return set(x.strip() for x in _R.split(r'\s*(?:—|--|:|;)\s*',str(t.get('role') or ''))[0].split(',') if x.strip())
def _tw_apart(x,t):
    ra,rb=_tw_roles(x),_tw_roles(t)
    if ra and rb and not (ra<=rb or rb<=ra): return True
    return any(k in x and k in t and x[k]!=t[k] for k in _TW_PK)
def _tw_overlaps(x,t):
    if not (isinstance(x,dict) and isinstance(t,dict)) or x.get('promotion')!=t.get('promotion') or not t.get('promotion'): return False
    a,b=_tw_span(x),_tw_span(t)
    return bool(a and b and a[0]<=b[1] and b[0]<=a[1]) and not _tw_apart(x,t)
def _tw_rel(a,b): return isinstance(a,str) and isinstance(b,str) and (a.startswith(b) or b.startswith(a))
def _tw_certain(x,t):
    """Certain only: both stints carry readable first_seen AND last_seen, the same non-empty role set, no key with two values."""
    if not (_tw_d(x.get('first_seen'),False) and _tw_d(x.get('last_seen'),True) and _tw_d(t.get('first_seen'),False) and _tw_d(t.get('last_seen'),True)): return False
    if not _tw_roles(x) or _tw_roles(x)!=_tw_roles(t): return False
    return all(x[k]==v for k,v in t.items() if k not in ('first_seen','last_seen') and k in x)
def _tw_end(a,b,last):
    if _tw_rel(a,b): return a if len(a)>=len(b) else b          # the same end, one more exact: the exact one
    pa,pb=_tw_d(a,last),_tw_d(b,last)
    return (a if pa>=pb else b) if last else (a if pa<=pb else b)
def _tw_merged(x,t):
    o=dict(x)
    o['first_seen']=_tw_end(x['first_seen'],t['first_seen'],False)
    o['last_seen']=_tw_end(x['last_seen'],t['last_seen'],True)
    for k,v in t.items():
        if k not in o: o[k]=v
    return o
def _tw_place(lst,t,cid):
    """Add tenure t to lst as the old program did (appended) unless a standing stint takes it for certain."""
    hit=[i for i,x in enumerate(lst) if _tw_overlaps(x,t)]
    for i in hit:
        x=lst[i]
        if _tw_certain(x,t):
            m=_tw_merged(x,t)
            if m!=x:
                print(cid,'tenures:',t.get('promotion'),'a stint overlapping the standing',x.get('first_seen'),'-',x.get('last_seen'),'is MERGED into it, nothing overwritten (hook TWINLAW1)')
                lst[i]=m; _TW_N.append(('merged',t.get('promotion')))
            return
    lst.append(t)
    if hit:
        print(cid,'tenures:',t.get('promotion'),'POSSIBLE DOUBLE: a stint',t.get('first_seen'),'-',t.get('last_seen'),'overlaps the standing',lst[hit[0]].get('first_seen'),'-',lst[hit[0]].get('last_seen'),'and is not certain to be the same stint; appended as always, look at it (hook TWINLAW1)')
        _TW_N.append(('possible',t.get('promotion')))
def _tw_warn_rewrite(newv,base,cid):
    """A whole-row rewrite is landed as filed. Name an overlapping pair of one wing the live record did not already hold."""
    for i in range(len(newv)):
        for j in range(i+1,len(newv)):
            if _tw_overlaps(newv[i],newv[j]) and not (newv[i] in base and newv[j] in base):
                print(cid,'tenures:',newv[j].get('promotion'),'POSSIBLE DOUBLE: the rewrite carries two overlapping stints',newv[i].get('first_seen'),'-',newv[i].get('last_seen'),'and',newv[j].get('first_seen'),'-',newv[j].get('last_seen'),'; landed as filed, look at it (hook TWINLAW1)')
                _TW_N.append(('possible',newv[j].get('promotion')))
FAILSKIP='--fail-on-skip' in sys.argv
_WAVES=[_w for _w in sys.argv[1:] if _w!='--fail-on-skip']
for W in _WAVES:   # hook c686: the wave list, with --fail-on-skip taken out
    if not os.path.exists(os.path.join(W,'APPLIED')): print(os.path.basename(W.rstrip('/')),'not applied yet, skipped'); _C686.append((os.path.basename(W.rstrip('/')),'no APPLIED marker -- the whole wave was skipped')); continue  # hook c686
    # 2026-10-05 (lane FALSE-ALARMS-1005, hook c71; D308): window A4 re-runs this applier over every wave touched in three days
    # and keeps only its LAST line (window.sh: `| tail -1`). A row whose live value already EQUALS its `new` (it landed in an
    # earlier window) printed "old no longer matches ... SKIPPED" — 78 such lines in window 256, every one a rerun — and a
    # true skip printed before a later "updated" line was never seen at all. Now: live == new is counted "already applied"
    # (no line of its own); a true skip still prints its own SKIPPED line; and every wave ends with ONE summary line naming
    # each true skip and each id not found, so tail -1 always carries them. Shards are written exactly as before.
    _already=0; _skipped=[]; _missing=[]; _moved=0; _gen=[]; _TW_N[:]=[]
    for cf in sorted(glob.glob(os.path.join(W,'delta/data/characters-corrections-*.json'))+glob.glob(os.path.join(W,'delta/data/titles-corrections-*.json'))+glob.glob(os.path.join(W,'delta/data/awards-corrections-*.json'))+glob.glob(os.path.join(W,'delta/data/units-corrections-*.json'))+glob.glob(os.path.join(W,'delta/data/reigns-corrections-*.json'))+glob.glob(os.path.join(W,'delta/data/shows-corrections-*.json'))+glob.glob(os.path.join(W,'delta/data/rps-corrections-*.json'))):
        kind=os.path.basename(cf).split('-corrections-')[0]
        rows=json.load(open(cf,encoding='utf-8')); want={}
        if _WMAP and isinstance(rows,list):                          # hook c331: a merged wing id reads as its survivor
            _mn=_WI.map_correction_rows(kind,rows,_WMAP)
            if _mn: print(os.path.basename(cf),'alias-forward:','; '.join(_mn[:6])+(' (+%d more)'%(len(_mn)-6) if len(_mn)>6 else ''))
        for r in rows:
            if isinstance(r,dict) and r.get('id'): want.setdefault(r['id'],[]).append(r)  # 2026-09-12: several corrections per id
        done=set()
        _rn={id(_r):_i for _i,_r in enumerate(rows,1)} if isinstance(rows,list) else {}
        if _SK_REAL:
            _land0,_have=_sk_read(cf); _land=set(_land0); _sk_since()
            _legacy=(_have is None and os.path.exists(os.path.join(W,'APPLIED')) and int(os.path.getmtime(os.path.join(W,'APPLIED')))<_SK_SINCE) or _have is False or not _SK_SINCE
        else: _land0,_have=set(),None; _land=set(); _legacy=True     # not a real window: nothing read, nothing written
        def _sk_close():
            global _SK_ROW,_skipped,_moved,_SK_MOVED_RC
            if _SK_ROW is None: return
            _r,_b=_SK_ROW; _SK_ROW=None; _n=_rn.get(id(_r))
            if _n is None or _legacy: return
            if len(_skipped)==_b: _land.add(_n); return
            if _n in _land0:
                _moved+=len(_skipped)-_b; _SK_MOVED_RC+=len(_skipped)-_b; del _skipped[_b:]; return    # landed earlier, moved since: not a skip
            _gen.extend((kind,_n,_sk_field(_r.get('field'))) for _ in range(len(_skipped)-_b))
        for sf in glob.glob(f'{M}/*/{kind}.json'):
            C=json.load(open(sf,encoding='utf-8')); ch=False
            for c in C:
                if not isinstance(c,dict) or c.get('id') not in want or c['id'] in done: continue
                for r in want[c['id']]:
                    _sk_close(); _SK_ROW=(r,len(_skipped))
                    fld=r.get('field')
                    if fld and ('[' in fld or '.' in fld): continue  # 2026-09-26: path fields belong to apply-shard-paths.py (an old=null new slot would otherwise become a literal key)
                    # hook c554 (lane PORTRM1, 2026-11-01 by date; board card portrayal-removal-applier-1101). REMOVE A PORTRAYAL KEY.
                    # A row {id, field, old, remove: true} -- no `new` -- on the top-level portrays, portrayal_of or portrayal_role
                    # deletes that KEY where the live value equals `old` (apply-shard-paths.py's c531 remove row, for the three
                    # top-level portrayal keys). An absent key is already applied; a live value that is not `old` is SKIPPED as
                    # any stale row. Before this a portrayal could not be withdrawn: the plain set wrote null, which
                    # registry-validate refuses (wave-WCC-DATES-TITLES-1101 held leon-apolo-wcc-chile-2010's three rows).
                    # Every other field, and a remove row on any other field, is landed exactly as before.
                    if r.get('remove') is True and fld in ('portrays','portrayal_of','portrayal_role'):
                        if 'new' in r: print(c['id'],fld,': a remove row carries no `new` -- SKIPPED (hook c554)'); _skipped.append(f"{c['id']} {fld}"); continue
                        if fld not in c: _already+=1; continue
                        if c[fld]==r.get('old'): del c[fld]; ch=True; print(c['id'],fld,': removed (hook c554)'); continue
                        print(c['id'],fld,': old no longer matches the live value — SKIPPED (re-derive from the live record)'); _skipped.append(f"{c['id']} {fld}"); continue
                    if fld=='tenures' and not r.get('old'):
                        have={t.get('promotion') for t in (c.get('tenures') or []) if isinstance(t,dict)}
                        newv=r.get('new') or []
                        if isinstance(newv,dict): newv=[newv]  # 2026-09-12: lanes file a single tenure object as often as a list
                        # 2026-09-22 (GLCW 2002: tommy-james-glcw, dj-willis-glcw): a SECOND stint for a wing the record already
                        # holds (1999, then 2002) was dropped silently by the promotion-only test. A tenure is new when no live
                        # tenure of the same wing starts on the same first_seen; identical rows are never re-added (idempotent).
                        cur=c.get('tenures') or []
                        add=[t for t in newv if isinstance(t,dict) and t not in cur
                             and (t.get('promotion') not in have
                                  or not any(isinstance(x,dict) and x.get('promotion')==t.get('promotion') and x.get('first_seen')==t.get('first_seen') for x in cur))]
                        if add and not (not _legacy and _rn.get(id(r)) in _land0):     # hook TWINLAW1: a row recorded LANDED earlier is a replay: silent, nothing written
                            _nl=list(cur)
                            for _t in add: _tw_place(_nl,_t,c['id'])     # hook TWINLAW1: merged only where certain, else appended + one loud line
                            if _nl!=cur: c['tenures']=_nl; ch=True
                    elif fld=='tenures' and c.get(fld)==r.get('old') and isinstance(r.get('new'),list):
                        # 2026-09-22 (MPW, preflight 166): a correction that puts another wing's tenure FIRST moves the record's
                        # shard (shardOf reads tenures[0]) — kendall-trapp-awp and two IGA wrestlers ended in two shards at once.
                        # The home wing stays first; the rest keep the correction's order.
                        home=((c.get('tenures') or [{}])[0] or {}).get('promotion') if c.get('tenures') else None
                        newv=list(r['new'])
                        # 2026-10-03 (GTT-PASS2-LANDPREP, hook c27; D244 same-id re-homes): a row carrying "home": <wing> whose new
                        # tenures[0] IS that wing is a ruled re-home under the same id; its order stands, and fix-shard-assignment
                        # (ORDER.txt) moves the record. Without the key the home wing stays first, as before.
                        if r.get('home') and newv and isinstance(newv[0],dict) and newv[0].get('promotion')==r.get('home'):
                            print(c['id'],'tenures: re-homed to',r['home'],'(the row\'s own "home")'); home=r['home']
                        if home and newv and isinstance(newv[0],dict) and newv[0].get('promotion')!=home:
                            newv=[t for t in newv if isinstance(t,dict) and t.get('promotion')==home]+[t for t in newv if not (isinstance(t,dict) and t.get('promotion')==home)]
                            print(c['id'],'tenures: home wing',home,'kept first')
                        _tw_warn_rewrite(newv,c.get('tenures') or [],c['id'])     # hook TWINLAW1: a line only, the rewrite lands as filed
                        c[fld]=newv; ch=True
                    elif fld and c.get(fld)==r.get('old'): c[fld]=r.get('new'); ch=True
                    elif fld=='tenures' and isinstance(r.get('old'),list) and isinstance(r.get('new'),list) and all(
                            t in r['new'] or (isinstance(t,dict) and any(isinstance(n,dict) and n.get('promotion')==t.get('promotion') and n.get('first_seen')==t.get('first_seen') for n in r['new']))
                            for t in r['old']):   # 2026-09-22: an old stint the correction only widens still counts as kept
                        # 2026-09-21 (HKW + PAW on jake-morgan-30mc-2001): two sibling waves each filed old=<live tenures>,
                        # new=old+<own tenure>. The first landed; the second's old no longer matched and its tenure was
                        # silently dropped. A correction that only ADDS tenures merges onto whatever base it now finds.
                        have={t.get('promotion') for t in (c.get('tenures') or []) if isinstance(t,dict)}
                        cur_t=c.get('tenures') or []
                        # 2026-09-22 (IGA 2002: carl-blair, matt-allen): a tenure that only WIDENS a live stint (same wing, same
                        # first_seen; a later last_seen, a longer source) is updated in place — never added as a second stint.
                        widened=[]; _c411_put=[]
                        for t in r['new']:
                            if not isinstance(t,dict) or t in r['old'] or t in cur_t: continue
                            x=next((x for x in cur_t if isinstance(x,dict) and x.get('promotion')==t.get('promotion') and x.get('first_seen')==t.get('first_seen')),None)
                            if x is not None:
                                # hook c411 (lane LOSTCOMMIT, 2026-10-18): A4 replays this row for three days, AFTER A3's path rows.
                                # x.update(t) wrote every key back, reverting a newer wave's tenures[N].<key> landed in the same
                                # window (ACC-CHZ, FOLLOWUP-TENURES, PROSE-HYGIENE-1D/1G). A key is written only while the live
                                # value is still this row's base (its `old` stint's value, or absent when `old` has none).
                                o=next((o for o in r['old'] if isinstance(o,dict) and o.get('promotion')==t.get('promotion') and o.get('first_seen')==t.get('first_seen')),None)
                                put={}; held=[]; drift=[]
                                for k,v in t.items():
                                    if x.get(k)==v: continue
                                    if o is not None and k in o and o[k]==v:
                                        # hook c847: the row does not CHANGE this key (its own base already read v), so c411
                                        # writes nothing -- and before this hook said nothing either. When live carries NEITHER
                                        # the base nor this value the row's value is simply gone: havok-uew-1996's tenure
                                        # last_seen 1998-08-16 (wave-USENET-UEW-LF109F-1112, LANDED in window 879) never
                                        # reached a live record still reading 1997-04, and no line anywhere said so. Nothing is
                                        # written here -- reverting a value a LATER wave set is the defect c411 exists for --
                                        # but the key is named, so the row is re-derived instead of vanishing. A live value that
                                        # already carries this row's own (a widened date, an enriched music dict, a note that
                                        # contains this text) is silent exactly as before.
                                        if not _c847_covers(k,x.get(k),v): drift.append(k)
                                        continue
                                    if (o is not None and k in o and k in x and x[k]==o[k]) or (k not in x and (o is None or k not in o)): put[k]=v
                                    else: held.append(k)
                                widened.append(t)
                                if put: x.update(put); _c411_put.append(t); ch=True
                                if held:
                                    print(c['id'],'tenures',t.get('promotion'),t.get('first_seen'),': key(s) moved since this row was written, left (hook c411):',held)
                                    _skipped+=[f"{c['id']} tenures[{t.get('promotion')} {t.get('first_seen')}].{k}" for k in held]
                                if drift:
                                    print(c['id'],'tenures',t.get('promotion'),t.get('first_seen'),": this row does not change key(s)",drift,"and live carries neither its base nor its value -- NOT applied, re-derive the row from the live record (hook c847)")
                                    _skipped+=[f"{c['id']} tenures[{t.get('promotion')} {t.get('first_seen')}].{k}: stale base, live carries neither (hook c847)" for k in drift]
                        if _c411_put: print(c['id'],'tenures widened in place:',[t.get('promotion') for t in _c411_put])
                        # a new tenure for a wing the record lacks, or a SECOND stint for a wing it already holds (VWF 2001 + 2003)
                        add=[t for t in r['new'] if isinstance(t,dict) and t not in r['old'] and t not in cur_t and t not in widened
                             and (t.get('promotion') not in have or t.get('promotion') in {o.get('promotion') for o in r['old'] if isinstance(o,dict)})]
                        if add and not (not _legacy and _rn.get(id(r)) in _land0):     # hook TWINLAW1: a replay of a landed row is silent
                            _cur0=list(c.get('tenures') or []); _nl=list(_cur0)
                            for _t in add: _tw_place(_nl,_t,c['id'])     # hook TWINLAW1
                            if _nl!=_cur0: c['tenures']=_nl; ch=True; print(c['id'],'tenures merged onto a moved base:',[t.get('promotion') for t in add])
                    elif fld and c.get(fld)==r.get('new'): _already+=1   # landed before: the live value IS the row's new
                    elif fld: print(c['id'],fld,': old no longer matches the live value — SKIPPED (re-derive from the live record)'); _skipped.append(f"{c['id']} {fld}")
                _sk_close()
                done.add(c['id'])
            if ch:
                # 2026-09-29 (GCW-NAMELESS-0929 MACHINERY 1): keep the shard's OWN indent (shards are 1, 2 or 4; a hardcoded 1
                # reflowed a whole indent-2 GCW shard, 25,010 diff lines). _keep_indent
                import re as _re
                _m=_re.match(r"\[\s*\n( +)[{\[\"]",open(sf,encoding='utf-8').read(64)); _ind=len(_m.group(1)) if _m else 1
                json.dump(C,open(sf,'w',encoding='utf-8'),ensure_ascii=False,indent=_ind); open(sf,'a').write('\n'); print(os.path.basename(cf),'->',sf.split('/')[-2],'updated')
        if not _legacy and _land!=_land0: _sk_write(cf,_land)
        miss=set(want)-done
        if miss: print(os.path.basename(cf),'ids not found:',sorted(miss)); _missing+=[f"{os.path.basename(cf)}: {i}" for i in sorted(miss)]
    if _gen:
        _wn=os.path.basename(W.rstrip('/')); _win=os.environ.get('WINDOW_LABEL') or '-'
        try:
            _known=set(tuple(_l.rstrip('\n').split('\t')[2:]) for _l in open(_SK_LEDGER,encoding='utf-8') if not _l.startswith('#')) if os.path.exists(_SK_LEDGER) else set()
            _new=[(_wn,_k,str(_n),_f) for _k,_n,_f in sorted(set(_gen)) if (_wn,_k,str(_n),_f) not in _known]
            if _new: open(_SK_LEDGER,'a',encoding='utf-8').write(''.join('%s\t%s\t%s\n'%(_T.strftime('%Y-%m-%dT%H:%M:%SZ',_T.gmtime()),_win,'\t'.join(_x)) for _x in _new))
        except Exception as _e: print('apply-characters-corrections: the stale-skip ledger could not be written (%s)'%type(_e).__name__)
        try:
            open(os.path.join(W,'APPLIED-PARTIAL'),'w').write('%s\t%d row(s) never landed (old no longer matched); see %s\n'%(_T.strftime('%Y-%m-%dT%H:%M:%SZ',_T.gmtime()),len(set(_gen)),_SK_LEDGER))
        except Exception as _e: print('apply-characters-corrections: the APPLIED-PARTIAL marker could not be written (%s)'%type(_e).__name__)
    _twm=[w for k,w in _TW_N if k=='merged']; _twp=[w for k,w in _TW_N if k=='possible']
    if (_twm or _twp) and _SK_REAL:          # hook TWINLAW1: the ledger a watch reads; no value, no record id
        try: open(_SCRATCH+'/twin-merges.tsv','a',encoding='utf-8').write(''.join('%s\t%s\t%s\t%s\t%s\n'%(_T.strftime('%Y-%m-%dT%H:%M:%SZ',_T.gmtime()),os.environ.get('WINDOW_LABEL') or '-',os.path.basename(W.rstrip('/')),k,w) for k,w in _TW_N))
        except Exception as _e: print('apply-characters-corrections: the twin-merge ledger could not be written (%s)'%type(_e).__name__)
    if _already or _skipped or _missing or _moved or _twm or _twp:
        _s=f"apply-characters-corrections {os.path.basename(W.rstrip('/'))}: {_already} row(s) already applied"
        if _twm: _s+=f"; {len(_twm)} overlapping stint(s) MERGED into the standing one (certain; hook TWINLAW1)"
        if _twp: _s+=f"; {len(_twp)} POSSIBLE DOUBLE stint(s) landed as filed, for a lane to look at (hook TWINLAW1)"
        if _moved: _s+=f"; {_moved} row(s) landed earlier and changed since by a later writer (not re-applied)"
        if _skipped: _s+=f"; {len(_skipped)} SKIPPED, old no longer matches the live value (re-derive from the live record): "+"; ".join(_skipped)
        if _missing: _s+=f"; {len(_missing)} id(s) not found: "+"; ".join(_missing)
        print(_s)
        if _skipped: _C686.append((os.path.basename(W.rstrip('/')),f"{len(_skipped)} row(s) SKIPPED, old no longer matches the live value (re-derive from the live record): "+"; ".join(_skipped)))   # hook c686
        if _missing: _C686.append((os.path.basename(W.rstrip('/')),f"{len(_missing)} id(s) not found: "+"; ".join(_missing)))   # hook c686

# hook c686: the LAST line, whatever else ran. Printed only when something was skipped, so a clean run's output is
# byte-identical to what it was before this hook. --fail-on-skip turns it into rc 3 for a stacked proof's own run.
if _C686:
    print("apply-characters-corrections SKIPPED (hook c686): "+"; ".join("%s: %s"%(_a,_b) for _a,_b in _C686))
    if FAILSKIP: sys.exit(3)
elif FAILSKIP and _SK_MOVED_RC: sys.exit(3)   # hook c947: landed-then-moved rows left the printed list but the rc is exactly the museum copy's
