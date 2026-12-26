#!/usr/bin/env python3
"""The chain retires frontier rows that became wings but never APPENDS a wave's new frontier candidates
(delta/data/frontier-rows.json). Append every row from APPLIED waves (and from named workshop-only waves) whose name is not
already on the frontier; keep only keys the live rows use plus language/country; stamp last_checked. Usage: [--dry] [extra wave dirs…].
Idempotent; refuses while a gate runs.

THE ONE DOOR (lane FRONTFSI2, 2026-12-04). Until today there were TWO copies of this program -- this one, which
museum/scripts/ops/window.sh line 785 runs every window (and whose source museum/scripts/ops/land-check.py reads at
run time for its own wave globs and LEGACY map, hook c291), and a second at
WORKSHOP_ROOT/tools/coordinator-2026-09-03/add-frontier-rows.py that no automatic run reached any more
(standing-window-fixers.sh, its only caller, last ran 2026-09-16; the per-cycle post-windowN-fixes.sh scripts stop
at window 147; ORDER.txt never named it). Neither copy was a superset of the other: this one lacked the FRONTCC1
ISO-country refusal, the GEOWIRE1 GeoCities gate and the FRONTFSI1 served-text gate; the other lacked the
GATE-DETECTOR live_running check, the MUSEUM_ROOT/WORKSHOP_ROOT parametrisation the museum's own clone test needs,
the FRONTIER-NAME-TAGS importer-tag strip and the desk/argyle/waves glob. This file is the UNION of both, and the
other copy leaves the run. One tool, one place, one door.

EXIT CODES: 0 filed (or nothing to file) | 1 REFUSED, a country the ISO map does not know (FRONTCC1) or a gate is running
            5 REFUSED, a served frontier field carries workshop process text, or the served-text gate could not run
              (FRONTFSI1, 2026-12-04)
            6 REFUSED, an EXTRA dir this door cannot answer for: a lane's staged dir whose lane tag the lead
              route's own intake ledger does not name, a dir under the route's intake folder that is not the
              window's own filer's <filed>/<stem> with that stem's door output file beside it, any other dir
              in the scratch tree, a dir outside the scratch tree whose own name does not begin wave-, a dir
              outside the workshop, or an intake ledger that is not there or cannot be read when a lane's
              staged dir needs it (LRGAPS1, 2026-12-21)
            Nothing is written on any refusal."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import json,glob,os,sys,subprocess,datetime,tempfile
if _live_running("scripts/gate[.]sh", _ROOT): sys.exit("REFUSED: a gate is running")
dry='--dry' in sys.argv; extra=[a for a in sys.argv[1:] if not a.startswith('--')]
A=f'{_WORKSHOP}'; M=f'{_ROOT}'; p=f'{M}/data/frontier.json'
F=json.load(open(p,encoding='utf-8')); live={r.get('name','').strip().lower() for r in F['rows']}
LEGACY={'usenet':'newsgroup','website-efed':'website','forum-efed':'forum','web-forum':'forum','bbs-efed':'bbs','fidonet-echo':'fidonet','wiki-efed':'wiki','email-list':'email','play-by-email':'email','play-by-mail':'mail','discord-efed':'chat','reddit-efed':'social-media','facebook-group-efed':'social-media','game-efed':'game','tabletop-rpg':'in-person','figure-fed':'video','blog':'website','web':'website','forum':'forum'}
import re as _re
_vm=_re.search(r'const MEDIUM_VALUES = new Set\(\[(.*?)\]\)',open(f'{_ROOT}/scripts/registry-validate.mjs',encoding='utf-8').read(),_re.S)
PROMOS=json.load(open(f'{M}/data/promotions.json',encoding='utf-8'))['promotions']
MEDIA_FALLBACK={q.get('medium') for q in PROMOS if q.get('medium')}
MEDIA=set(_re.findall(r'"([a-z-]+)"',_vm.group(1))) if _vm else MEDIA_FALLBACK
# DOORADDR1 round 3, 2026-12-25: THE ADDRESS TEST IS NOT KEPT HERE. It lives in door_keys.py beside
# this file and NOWHERE ELSE, because scripts/ops/land-check.py's hook c291 judges a wave's
# frontier-rows.json exactly as this door lands it and carried a COPY of the test, which stopped
# agreeing with the door the moment the door learned better. c291 cannot import this script -- reading
# it writes data/frontier.json -- so the rule both must obey sits in a module that does nothing when
# it is imported, and both call it. One rule, one place, like the door itself.
import door_keys as _dk
nu=_dk.nu; ck=_dk.ck; bare_addr=_dk.bare_addr; PLAIN_SEEN=_dk.PLAIN_SEEN
liveurl={nu(r.get('url')) for r in F['rows'] if r.get('url')}
liveck={ck(r.get('url')) for r in F['rows'] if r.get('url')}
listed_by_name={}
for _lr in F['rows']:
    _ln=(_lr.get('name') or '').strip().lower()
    if _ln: listed_by_name.setdefault(_ln,_lr)
wingck=_dk.wing_index(PROMOS,F['rows'])
keys=set(k for r in F['rows'] for k in r)|{'language','country','kind'}|{'name','url','notes','status','first_seen_in'}  # DOORADDR1 2026-12-25: a recovered listing's NAME, ADDRESS and plain NOTE are the listing; they are never filtered out because no row on the list happens to carry that field yet
waves=[w for w in glob.glob(f'{A}/usenet-retro/scratch-*/wave-*/')+glob.glob(f'{A}/fwrestling-census/waves/wave-*/')+glob.glob(f'{A}/desk/argyle/waves/wave-*/') if os.path.exists(w+'APPLIED') and os.path.exists(w+'delta/data/frontier-rows.json')]+[e.rstrip('/')+'/' for e in extra]
added=[]; addurls=[]; today=datetime.date.today().isoformat()
# DOORADDR1 2026-12-25: THE DOOR MUST NOT THROW AN ADDRESS AWAY. Until today the dedupe read
#   if not n or n.lower() in live or (r.get('url') and nu(r['url']) in liveurl): continue
# and so a row whose NAME was already listed was dropped WHOLE -- its address with it, silently. On
# 2026-12-25 a list of 71 addresses for federations we knew only by name was offered; every name stood
# on the frontier without an address; the door said "already on the frontier", the filer wrote its
# .FILED marker, and 49 addresses that are on no list anywhere were gone. Nothing said so.
# A ROW WHOSE NAME IS THERE BUT WHOSE ADDRESS IS NOT IS NEVER "ALREADY THERE". Three answers:
#  (a) the listed row has NO address and the offered row carries PROOF for it (field `address_proof`):
#      the address is set on the listed row -- a correction, not a second listing -- and the correction
#      is written to door-corrections.tsv in the lead-route folder, so it is never a silent edit.
#  (b) otherwise it is filed as ITS OWN LISTING, named "Name (address)" with a plain public note.
#  (c) the listed row has ANOTHER address: its own listing too, the note naming the first.
# AND THE STEP COUNTS EVERY OFFERED ROW (the ACCOUNTED kind, CANARIES.tsv): filed + already there +
# given to a listed row + refused with a reason MUST equal the number offered, or it says UNBALANCED.
OFFERED=0; C_FILED=0; C_ALREADY=0; C_GIVEN=0; C_REFUSED=0; C_WING=0; REFUSALS=[]; CORRECTIONS=[]; WINGHITS=[]
_LRDIR=_os.environ.get('LR_INTAKE_DIR') or _os.path.join(_SCRATCH,'lead-route')
# A READER'S WRITTEN JUDGEMENT ON ONE ADDRESS. It lives in the coordinator's own folder, not in the
# lead-route folder: that is a write root of the installer (install-manifest.py's D6), so the hold
# file can be installed and changed by manifest like any other machinery. The filer and
# scripts/ops/land-check.py read the same path, through door_keys.holds_path.
HOLDS=_dk.read_holds(_dk.holds_path(_SCRATCH))
_public_listing=lambda r,n,u,listed_url: _dk.public_listing(r,n,u,listed_url or '')
import collections; sys.path.insert(0,f'{A}/tools'); import geocities_gate  # GEOWIRE1 2026-11-10
import iso_country  # FRONTCC1 2026-11-20: country is an ISO 3166-1 alpha-2 code (v111(c)), never a name
# FRONTFSI1 2026-12-04: THE SERVED-TEXT RULE AT THE ONE DOOR. Cycles 965 and 966 stopped at preflight with
# served-text-narration 1677 against a 1667 baseline and applied no wave for hours: all 12 added violations were
# frontier rows filed here from staged rows whose first_seen_in ended ", read by lane <TAG> on <date>", and "lane"
# is in text-markers.mjs's GATE LIST. The tool already refuses a country the ISO map does not know at this same
# door and checked NOTHING in served text. SERVED_CAND collects, for every row about to be filed, the value of
# each frontier field registry-validate.mjs tests with PROCESS_TEXT_RE (its 6e block: rows[].first_seen_in and
# rows[].community_presence[].hub -- no other frontier field is tested; rows[].notes is not served-checked there).
# They are tested, once per run, by the MUSEUM'S OWN NameAwareRegExp through frontier-served-check.mjs beside this
# file -- never a Python port of the marker list, which would drift the next time a hook tightens the module.
# LRGAPS1 2026-12-21 (round 3, on LRGAPSV1's rounds 1 and 2): THE ONE DOOR IS THE ROUTE'S INTAKE
# (GAVELS 2026-12-08, ONE FUNNEL FOR EVERY LEAD). A lane's staged rows reached this writer with NO intake
# row at all on 2026-12-20: four rows were filed from <SCRATCH_ROOT>/lanes/DISPATCH32/staged/DISPATCH32, and
# one named a source the funnel's ledger had never seen -- the SIDE-DOORS 1 the fault line carried after.
# WHAT IS CHECKED, AND ONLY THIS: the EXTRA dirs named on the command line. Three shapes answer for one:
#   (a) A LANE'S STAGED DIR, <SCRATCH_ROOT>/lanes/<TAG>/..., whose <TAG> the intake ledger names.
#   (b) THE WINDOW'S OWN INTAKE FILER'S DIR, and only its exact shape: <intake>/filed/<stem>, one level
#       under the filed folder, with the door's OWN output file of that stem still beside it --
#       <intake>/<stem>.json or <intake>/doors/*/<stem>.json. That is the pair
#       file-lead-route-intake.py builds (its candidates() globs intake-*.json and doors/*/*-rows.json in
#       <intake>; its filing step makes <intake>/filed/<stem>/frontier-rows.json from the file of that
#       stem). <intake> is <SCRATCH_ROOT>/lead-route, or LR_INTAKE_DIR when the filer sets it. A folder
#       put under the intake folder BY HAND answers to no intake file and is refused.
#   (c) A WAVE DIR outside the scratch tree and inside the workshop, whose OWN NAME BEGINS wave-: every
#       wave glob of this writer has that shape, and so do the only named hand-run waves
#       (post-window146-fixes.sh's pt-scene/wave-PT-SCENE-02 and -04). Nothing else out there is a wave.
# Everything else in the scratch tree, every other dir outside it, and anything outside the workshop (a
# session scratchpad) is refused rc 6: each of those walk-rounds FILED before this guard.
# THE LEDGER IS READ ONLY WHEN A LANE'S STAGED DIR NEEDS IT: the window's own call passes no extra at all
# and never opens it, the filer's call never opens it, and the wave path never opens it. A ledger that is
# missing or cannot be read is a plain rc 6 in words, never a traceback and never a pass.
# THE PATH IS TESTED AS GIVEN AND AS RESOLVED, so a symlink out of a lane dir, or into one, is answered by
# both its tags. THE LEDGER IS READ AS TSV AND MATCHED EXACTLY: a row's source column EQUALS the tag, or
# its in_file / out_file column holds /lanes/<TAG>/ as whole path components -- never a tag loose in a
# longer word and never the header row.
# Nothing is read and nothing is filed on any refusal: this runs before the first wave file is opened.
import csv as _csv
_SCRATCH_RP=_os.path.realpath(_SCRATCH)
_WORKSHOP_RP=_os.path.realpath(_WORKSHOP)
_LANES_RP=_os.path.join(_SCRATCH_RP,'lanes')+_os.sep
_INTAKE_LEDGER=_os.environ.get('LR_INTAKE_LEDGER') or _os.path.join(_SCRATCH,'lanes','COORD','lead-route-intake.tsv')
_INTAKE_ROOTS=[_os.path.realpath(_d) for _d in
               (_os.environ.get('LR_INTAKE_DIR') or '', _os.path.join(_SCRATCH,'lead-route')) if _d]
_DOOR_HINT=('Offer that lane\'s filtered leads to the door first: tools/coordinator-2026-09-03/'
            'lead-route.py intake <source> <the lane\'s filter LEADS.tsv> <out-rows.json>, and let the '
            'window\'s own filer file-lead-route-intake.py file the rows file it writes; a folder staged '
            'anywhere else answers to no door and to no wave.')
def _door_refuse(msg):
    print('REFUSED (rc 6): %s NOTHING was read and NOTHING was filed.' % msg)
    print('  %s' % _DOOR_HINT)
    sys.exit(6)
def _lane_tag(_p):
    _pp=_p if _p.endswith(_os.sep) else _p+_os.sep
    return _pp[len(_LANES_RP):].split(_os.sep)[0] if _pp.startswith(_LANES_RP) else ''
def _ledger_names(_tag):
    _want='%slanes%s%s%s'%(_os.sep,_os.sep,_tag,_os.sep)
    try:
        with open(_INTAKE_LEDGER,encoding='utf-8',errors='replace',newline='') as _fh:
            for _r in _csv.DictReader(_fh,delimiter='\t'):
                if (_r.get('source') or '').strip()==_tag: return True
                for _c in ('in_file','out_file'):
                    if _want in (_r.get(_c) or ''): return True
    except FileNotFoundError:
        _door_refuse('the lead route\'s own intake ledger is not there (%s), so no lane can be shown to '
                     'have gone through the one door and a lane\'s staged dir cannot be filed.'%_INTAKE_LEDGER)
    except (OSError,UnicodeError,_csv.Error) as _e:
        _door_refuse('the lead route\'s own intake ledger cannot be read (%s: %s), so no lane can be shown '
                     'to have gone through the one door.'%(_INTAKE_LEDGER,str(_e)[:100]))
    return False
def _is_filer_dir(_rp):
    """the window's own intake filer's dir, and only that shape: <intake>/filed/<stem> with the door's
    own output file of that stem still in <intake> (or under its doors folders)."""
    _parent,_stem=_os.path.split(_rp.rstrip(_os.sep))
    if not _stem: return False
    for _d in _INTAKE_ROOTS:
        if _parent!=_os.path.join(_d,'filed'): continue
        if _os.path.exists(_os.path.join(_d,_stem+'.json')): return True
        if glob.glob(_os.path.join(_d,'doors','*',_stem+'.json')): return True
    return False
for _e in extra:
    _abs=_os.path.abspath(_e); _rp=_os.path.realpath(_e)
    _tags=list(dict.fromkeys([_t for _t in (_lane_tag(_abs),_lane_tag(_rp)) if _t]))
    if _tags:
        for _t in _tags:
            if not _ledger_names(_t):
                _door_refuse('the staged dir of lane %s has no row in the lead route\'s own intake ledger '
                             '(%s), so its rows never went through the one door.'%(_t,_INTAKE_LEDGER))
        continue
    _base=_os.path.basename(_rp.rstrip(_os.sep))
    if any(_rp==_d or _rp.startswith(_d+_os.sep) for _d in _INTAKE_ROOTS):
        if _is_filer_dir(_rp):
            continue                   # the door's own rows file, filed by the window's own filer
        _door_refuse('the dir named %r is under the lead route\'s intake folder but is not the window\'s '
                     'own filer\'s <filed>/<stem> with that stem\'s door output file beside it, so no '
                     'intake file of the door\'s answers for it.'%_base)
    if _rp.startswith(_SCRATCH_RP+_os.sep) or _rp==_SCRATCH_RP:
        _door_refuse('the staged dir named %r is in the scratch tree but under neither the lanes folder '
                     'nor the lead route\'s own intake folder, so neither a door nor a wave answers for it.'
                     %_base)
    if not (_rp+_os.sep).startswith(_WORKSHOP_RP+_os.sep):
        _door_refuse('the staged dir named %r is outside the workshop altogether (a session scratchpad or '
                     'another tree), so no door and no wave answers for it.'%_base)
    if not _base.startswith('wave-'):
        _door_refuse('the dir named %r is in the workshop outside the scratch tree but its own name does '
                     'not begin wave-, so it is no wave of ours and no door answers for it.'%_base)

SERVED_CAND=[]
SERVED_FIELD_NOTE='registry-validate.mjs 6e: first_seen_in and community_presence[].hub'
for w in waves:
    f=w+'delta/data/frontier-rows.json'
    if not os.path.exists(f): f=w+'frontier-rows.json'  # workshop-only waves keep it at the root
    if not os.path.exists(f): continue
    data=json.load(open(f,encoding='utf-8'))
    if isinstance(data,dict): data=data.get('rows') or data.get('frontier_rows') or data.get('candidates') or []
    for _ri,r in enumerate(data):
        if not isinstance(r,dict): continue
        n=_re.sub(r'\s*\(r/efeds[^)]*\)\s*$','',(r.get('name') or '').strip()).strip()  # hook 2026-10-17 FRONTIER-NAME-TAGS: an importer tag is provenance, never part of the name
        if n and n!=(r.get('name') or '').strip(): r=dict(r,name=n)
        _src0=os.path.basename(w.rstrip('/'))
        _u=(r.get('url') or '').strip()
        # THE TEST IS door_keys.verdict AND NOTHING OF THIS FILE'S OWN: land-check.py's hook c291
        # calls the same function on the same row, so the landing check and the door cannot drift.
        _word,_detail=_dk.verdict(n,_u,live,liveurl,liveck,wingck,listed_by_name,HOLDS)
        OFFERED+=1
        if _word=='no-name':
            C_REFUSED+=1; REFUSALS.append((_src0,_ri,'',_detail)); continue
        if _word=='held':
            C_REFUSED+=1; REFUSALS.append((_src0,_ri,_u,'held: '+_detail)); continue
        if _word=='there-address' or _word=='there-name':
            C_ALREADY+=1; continue
        if _word=='there-wing':
            C_ALREADY+=1; C_WING+=1
            WINGHITS.append((_src0,_ri,bare_addr(_u),_detail)); continue
        _listed=listed_by_name.get(n.lower()) if _detail is not None else None
        if _dk.is_correction(_word,_detail,_listed,r):
            _listed['url']=_u                          # (a) THE CORRECTION
            liveurl.add(nu(_u)); liveck.add(ck(_u))
            CORRECTIONS.append((today,_src0,_ri,n[:60],_u,str(r.get('address_proof'))[:200]))
            C_GIVEN+=1
            addurls.append((_u,f"frontier-address:{_src0}:{n[:60]}"))
            continue
        if _detail is not None:                        # (b) and (c): its own listing
            r=_public_listing(r,n,_u,_detail)
            n=r['name']
            if n.lower() in live:
                C_ALREADY+=1; continue                 # that very listing already stands
        r=dict(r)
        if 'notes' not in r:  # Arquivo-era rows carry provenance_notes + arquivo_* fields — fold them into the live shape
            claims=[c.get('claim','') for c in r.get('provenance_notes',[]) if isinstance(c,dict)]
            arq=f" Arquivo.pt: {r.get('arquivo_captures','?')} captures of {r.get('arquivo_domain','')} ({r.get('arquivo_range','')})." if r.get('arquivo_domain') else ''
            r['notes']=(' '.join(claims)+arq).strip() or r.get('kind','')
            r.setdefault('medium',r.get('format')); r.setdefault('evidence_count',max(1,len(claims))); r.setdefault('first_seen_in','Arquivo.pt captures read by the Portuguese-scene lanes (2026-09)')
            if r.get('founded_year') is None and r.get('earliest_activity'): r['founded_year']=int(str(r['earliest_activity'])[:4])
        if r.get('kind')=='promotion': r.pop('kind')  # promotions carry no kind; only hubs do
        if r.get('medium') and r['medium'] not in MEDIA:
            # the Janitor's gavel 2026-09-10: medium is platform-only once the museum enum carries 'newsgroup'
            if 'newsgroup' in MEDIA: r['medium']=LEGACY.get(r['medium']) or ('forum' if 'forum' in str(r['medium']).lower() else 'website')
            else: r['medium']='forum-efed' if 'forum' in str(r['medium']).lower() else 'website-efed'  # blogs and self-hosted sites are website-efed
        row={k:v for k,v in r.items() if k in keys and v is not None}; row.setdefault('status','unverified'); row.setdefault('memorial_linked',False); row['last_checked']=today
        # FRONTCC1 2026-11-20: a delta that carries the country as a NAME ("Poland") stopped cycle 885 at
        # preflight with six registry-validate hard errors (hook c840's rows). Convert here, at the one place
        # every wave's rows pass through, and REFUSE on a country the map does not know -- never a guess.
        if row.get('country') is not None:
            try: row['country']=iso_country.iso_code(row['country'])
            except iso_country.UnknownCountry as _e: sys.exit('REFUSED: wave %s row %r: %s' % (os.path.basename(w.rstrip('/')),n[:60],_e))
            if row['country'] is None: row.pop('country')
        _src=os.path.basename(f)   # FRONTFSI1: the served fields of the row AS IT WOULD BE FILED
        if isinstance(row.get('first_seen_in'),str):
            SERVED_CAND.append({'src':_src,'idx':_ri,'field':'first_seen_in','value':row['first_seen_in']})
        for _ci,_cp in enumerate(row.get('community_presence') or []):
            if isinstance(_cp,dict) and isinstance(_cp.get('hub'),str):
                SERVED_CAND.append({'src':_src,'idx':_ri,'field':'community_presence[%d].hub'%_ci,'value':_cp['hub']})
        F['rows'].append(row); live.add(n.lower()); liveurl.add(nu(r.get('url'))); liveck.add(ck(r.get('url'))); listed_by_name.setdefault(n.lower(),row); C_FILED+=1; added.append((os.path.basename(w.rstrip('/')),n[:60]))
        if row.get('url'): addurls.append((row['url'],f"frontier-add:{os.path.basename(w.rstrip('/'))}:{n[:60]}"))

# FRONTFSI1 2026-12-04: the gate itself. It runs BEFORE the dump, before the added-row print and before the
# GeoCities ledger append, so a refusal writes nothing at all (F['rows'] above was mutated in memory only) and
# prints no row name, url or host -- only the source file's basename, the row's index in that file, the field and
# the marker word the museum's own regex matched (PRINT-GUARD revision C).
def _served_text_gate(cand):
    if not cand: return
    chk=os.path.join(os.path.dirname(os.path.abspath(__file__)),'frontier-served-check.mjs')
    if not os.path.exists(chk):
        print('REFUSED (rc 5): frontier-served-check.mjs is missing beside this tool; the served-text gate cannot run and NOTHING was filed'); sys.exit(5)
    node=(_NODEBIN.strip().rstrip('/')+'/node') if _NODEBIN.strip() else 'node'
    with tempfile.TemporaryDirectory(prefix='frontier-served-') as td:
        pay=os.path.join(td,'payload.json')
        with open(pay,'w',encoding='utf-8') as fh: json.dump(cand,fh,ensure_ascii=False)
        pr=subprocess.run([node,chk,pay,M],capture_output=True,text=True)
    res=None
    try: res=json.loads((pr.stdout or '').strip().splitlines()[-1])
    except Exception: res=None
    if not isinstance(res,dict) or not res.get('ok'):
        why=(res or {}).get('error') or ((pr.stderr or '').strip().splitlines()[-1] if (pr.stderr or '').strip() else 'no JSON on stdout')
        print('REFUSED (rc 5): the served-text gate could not run (node rc %d): %s -- NOTHING was filed' % (pr.returncode,why[:300])); sys.exit(5)
    for c in res.get('caps',[]):   # registry-validate reports both frontier length caps through soft(), not warn():
        it=cand[c['i']]            # a warning line, never a hard error and never a law hit -- measured, not refused
        print('  NOTE (soft in registry-validate, not a refusal): %s row[%d] %s is %d characters (cap %d)' % (it['src'],it['idx'],it['field'],c['len'],c['cap']))
    hits=res.get('hits',[])
    if hits:
        print('REFUSED (rc 5): %d served frontier field(s) carry workshop process text; NOTHING was filed (%d row(s) were candidates)' % (len(hits),len(added)))
        for h in hits:
            it=cand[h['i']]
            print('  %s row[%d] %s matched %r' % (it['src'],it['idx'],it['field'],h['word']))
        print('  THE SERVED-TEXT RULE: %s are downloaded whole, client-side, by every visitor to frontier.html.' % SERVED_FIELD_NOTE)
        print('  Fix the staged row in its own writer (never here), then re-run. Markers: museum/scripts/text-markers.mjs GATE LIST; law served-text-narration.')
        sys.exit(5)
    print('served-text gate: %d served field(s) checked with the museum\'s own PROCESS_TEXT_RE, 0 hits' % res.get('n',0))
_served_text_gate(SERVED_CAND)

if (added or CORRECTIONS) and not dry: json.dump(F,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=1); open(p,'a').write('\n')
print(('DRY ' if dry else '')+'frontier rows added:',len(added)); [print('  ',w,'::',n) for w,n in added[:12]]
# DOORADDR1 2026-12-25: THE LEDGERS. A correction and a per-row refusal are both written down, so
# neither is a silent edit and so the filer beside this door can tell a row that was answered from a
# row that was lost. PRINT-GUARD: the counts go to stdout, the addresses only to these files.
def _append_tsv(path,header,rows):
    if dry or not rows: return
    try:
        _os.makedirs(_os.path.dirname(path),exist_ok=True)
        _new=not _os.path.exists(path)
        with open(path,'a',encoding='utf-8') as _fh:
            if _new: _fh.write(header+'\n')
            for _r in rows: _fh.write('\t'.join(str(x).replace('\t',' ').replace('\n',' ') for x in _r)+'\n')
    except OSError as _e:
        print('  NOTE: the door could not write %s (%s); the counts below still stand'%(_os.path.basename(path),type(_e).__name__))
_append_tsv(_os.path.join(_LRDIR,'door-corrections.tsv'),
            'date\tsource\trow\tlisted_name\taddress_set\taddress_proof',CORRECTIONS)
_append_tsv(_os.path.join(_LRDIR,'door-refusals.tsv'),
            'date\tsource\trow\turl\treason',[(today,a,b,c,d) for a,b,c,d in REFUSALS])
_SUM=C_FILED+C_ALREADY+C_GIVEN+C_REFUSED
print(('DRY ' if dry else '')+'offered %d: filed %d, already there (by address, or by name with no '
      'address offered) %d, given to a listed row %d, refused with a reason %d'
      %(OFFERED,C_FILED,C_ALREADY,C_GIVEN,C_REFUSED))
if _SUM!=OFFERED:
    print('UNBALANCED: %d offered but %d accounted for (%d unaccounted). Work vanished at the door; '
          'that difference is the alarm, not a rounding.'%(OFFERED,_SUM,OFFERED-_SUM))
for _r in REFUSALS[:12]: print('  refused: %s row[%s]: %s'%(_r[0],_r[1],_r[3]))
if WINGHITS:
    print('  of the already-there, %d stood on a wing and not on the list:'%C_WING)
    for _h in WINGHITS[:12]: print('    there by address (wing %s): %s  [%s row[%s]]'%(_h[3],_h[2],_h[0],_h[1]))
# THE ACCOUNTED LEDGER (canary FD-DOORADDR, kind ACCOUNTED). One line per run of this door, in ONE
# file at ONE path, so the canary reads a count and not a window log it would have to glob. The
# grammar of CANARIES.tsv's accounted column reads group 1 of a regex: the words are the field names.
if not dry:
    try:
        _acc=_os.path.join(_LRDIR,'door-accounting.tsv')
        _os.makedirs(_LRDIR,exist_ok=True)
        with open(_acc,'a',encoding='utf-8') as _fh:
            _fh.write('%s offered %d filed %d already %d given %d refused %d wing %d balanced %s\n'
                      %(datetime.datetime.now().strftime('%F %T'),OFFERED,C_FILED,C_ALREADY,
                        C_GIVEN,C_REFUSED,C_WING,'yes' if _SUM==OFFERED else 'NO'))
    except OSError as _e:
        print('  NOTE: the door could not write its accounting ledger (%s)'%type(_e).__name__)
if CORRECTIONS: print(('DRY ' if dry else '')+'addresses set on a listed row: %d (ledger %s)'
                      %(len(CORRECTIONS),_os.path.join(_LRDIR,'door-corrections.tsv')))
# GEOWIRE1 2026-11-10 (GAVELS 2026-09-07 GEOCITIES FLIP; card geocities-auto-check-1105): every GeoCities address on a row just
# added is checked against the local Archive Team torrent (tools/geocities_gate.py, harvest-served-links.py's way of calling
# geocities-local-check.py). The outcome goes to WORKSHOP_ROOT/url-walk/geocities-local-checked.tsv: a hit is GEOCITIES-LOCAL (resolved
# locally; hub-queue-sync.py never proposes it for the Archive); a folder-present miss or an absent miss goes on as today
# (disposition WAYBACK), the result noted. A dry run checks and prints; it records nothing.
geo=[(u,s) for u,s in addurls if geocities_gate.is_geocities(u)]
if geo:
    gres=geocities_gate.check([u for u,s in geo]); gc=collections.Counter(o['local_check'] for o in gres.values())
    if not dry: geocities_gate.ledger_append(geocities_gate.ledger_rows(geo,gres))
    print(('DRY ' if dry else '')+f"geocities local check: {len(geo)} address(es) | hit (GEOCITIES-LOCAL) {gc['hit']} | folder-miss {gc['folder-miss']} | absent {gc['absent']}"+('' if dry else f" | ledger {geocities_gate.LEDGER}"))
    for u,s in geo:
        o=gres.get(geocities_gate.key(u))
        if o: print('   ',o['local_check'],'\t',u,'\t',o['torrent_path'] or o['reason'])
