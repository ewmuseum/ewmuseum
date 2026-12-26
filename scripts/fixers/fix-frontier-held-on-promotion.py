#!/usr/bin/env python3
"""2026-09-13 (C97-JOINS-02 flag): a held wing whose provenance_notes claim it fulfills/promotes/consolidates a named
frontier row leaves that row at its old status. v102 convention: a promoted frontier row is status "held".
Sets status=held on frontier rows named verbatim in such claims. --dry lists only.
2026-09-22: also on the row a wing's own `frontier_row` pointer names (the take-over lanes' shape since the 2002 walk — 98
such rows had stayed unverified/verified-dead because only prose claims were read). And the Janitor 2026-09-22: "Frontier
promotions should be retired as we hold them (although I'd still want us to be sure we track … an unmined URL for it; that
unmined URL should still be on our list, wherever it's held)" — a retired row's url that no url-walk manifest, plan or queue
carries is queued for the timemap resolver in the URL walk's timemap-queue-held-frontier.tsv (a collection-priority target), never
dropped with the row.
2026-10-14 (hook c338; board card keep-clean-standing; the Janitor 2026-10-14: machinery so we never need another
retroactive sweep): MINTED-WINGS. A wing an accession wave mints DIRECTLY lands with its frontier row already held (the
wave writes held_as, or the wing's own frontier_row pointer, before this fixer ever sees the row), so the pass below --
which carried only the rows IT held this run -- never reached it and the wing sat on uncarried hub sightings. Every
held/mined row whose wing resolves by a museum-recorded join is now offered to the SAME rule, and anything
data/affiliations.json already holds is deduped out, so this is a no-op on a tree that is already carried.
2026-10-13 (hook c334; board card hub-edges-standardize): a row held here also carries its hub sightings. Each of the
row's community_presence sightings that IDENTIFIES the fed (hub_edges.py beside this file: THE rule, shared with the
coordinator's hub-edges-carry check) becomes a community-presence edge in data/affiliations.json, wing as `a`, the hub's
canonical token as `b`; a sighting that does not identify is left alone, never guessed. Only rows held by THIS run:
the older backlog is wave work. affiliations.json is written (atomically, in its own indent) BEFORE frontier.json, so
a failure leaves the row unheld and the next run tries again."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import json,re,sys,glob,datetime
M=f'{_ROOT}/data/'; dry='--dry' in sys.argv; TODAY=datetime.date.today().isoformat()
P=json.load(open(M+'promotions.json')); ps=P if isinstance(P,list) else P.get('promotions')
F=json.load(open(M+'frontier.json')); fr=F if isinstance(F,list) else F.get('rows') or F.get('frontier')
byname={r.get('name'):r for r in fr if isinstance(r,dict)}
pat=re.compile(r'(?:[Ff]ulfills|[Pp]romotes|CONSOLIDATES|[Cc]onsolidates|[Ss]upersedes) (?:the |three |two )?(?:standing |existing )?frontier rows? ["“\']([^"”\']+)["”\']')
_c541_living=lambda p: bool(re.search(r'[\u2013-]\s*present\s*$', str(p.get('years') or ''), re.I))  # hook c541
hits=[]
for p in ps:
    if not isinstance(p,dict): continue
    # hook c541 (lane LIVINGWINGS, 2026-10-30; CURATION v154 #living-wings, the Janitor 2026-10-30: "mint wings for all
    # living projects we know about"): a living project's wing (its years run to "present") never holds its frontier row.
    # The row stays verified-alive: the liveness register its link out stands on (v124(d)) and the check that will see
    # it die. When it dies its years are closed, and the next run holds the row as for any other wing.
    if _c541_living(p): continue
    for c in p.get('provenance_notes') or []:
        txt=c.get('claim','') if isinstance(c,dict) else str(c)
        for m in pat.finditer(txt):
            name=m.group(1).strip(); r=byname.get(name)
            if r and r.get('status')!='held': hits.append((p.get('id'),name,r.get('status')))
    # 2026-09-29 (FRONTIER-RECONCILE): a wing that fulfills several rows lists the rest in `frontier_rows` (exact names),
    # read alongside the one-string `frontier_row` (acwa-atlantic-1999: its two Atlantic Coast Wrestling Alliance rows).
    for fr_name in [p.get('frontier_row')]+list(p.get('frontier_rows') or []):
        r=byname.get(fr_name or '')
        if r and r.get('status')!='held': hits.append((p.get('id'),fr_name,r.get('status')))

# ---- THE ADDRESS JOIN (hook c649, lane FRONTFIX1, 2026-11-15) -------------------------------------------------------
# THE GAP (lane FRONTSYNC1, 2026-11-15, holdings NOTES.txt of wave-FRONTIER-SYNC-01-1114; the Janitor 2026-11-14 ~23:3x,
# verbatim: "The frontier is weird to me. Like I see SCRA with no url yet we've talked about you queueing multiple for
# it", and 2026-11-15 00:3x: "fixing the root issue is always the point"). The two joins above read only what the MUSEUM
# says in words -- a provenance claim naming a row, or a wing's frontier_row pointer -- so 10,732 of 11,793 rows sat
# unheld while the museum served their fed, 3,713 of them with url null. A fed's own ADDRESS is the fact both records
# carry, and it was read by neither join.
# THE JOIN. A row is held on a wing when all three hold:
#   (a) a TENANT KEY of an address in the row's own record equals one in the wing's own record (.addresses[], .url,
#       .sources[].identifier, .medium_detail, .provenance_notes[].sources[].url -- every address anywhere in the
#       record, read as string values, so no field list can go stale);
#   (b) the row's name or acronym matches the wing's name, full_name or aka (ACRONYM IS NOT A JOIN, GAVELS 2026-08-31
#       erratum row 155: the address is the agreeing second fact, never the acronym alone);
#   (c) the wing is not living (hook c541) and the row does not read verified-alive, and the row's name is unique in
#       frontier.json (a name twin would be held through `byname`, which keeps one row per name).
# THE TENANT KEY is the host for a real domain, and the host plus the tenant path segments for a multi-tenant free host
# or platform. It is NOT derived here: it is freehost_guard.lead_scope(address, the record's own name) -- THE PRINCIPLE
# (lane CCTENANT1, 2026-11-11; the Janitor: "I've told you I'm concerned about how you drop tenant subdomains to domains
# blindly"), which reads year_key.SHARED_HOSTS's siblings, the free-host root-prefix rules of lane HOSTROOT, the board
# platforms and name_in_domain(). A second list here would be a second answer. A lead that names no tenant on a
# multi-tenant host gets NO key: strangers share that address, so it can never tie two records. This matters on a host
# that is neither a real single-fed domain nor on any free-host list: fwrestling.com hosts a fed per /host/<name>/ path,
# and a bare-host key there would have tied the GWA row to the Midwest Championship Wrestling wing.
# REFUSED, and printed for a lane, never guessed: a pair where EITHER record states that address is the OTHER fed's (a
# sentence carrying a distinctness marker and naming the other record or the shared host -- frontier row 461 and wing
# ucw-pweboard, each of which says in its own words that s7.zetaboards.com/The450 is the other UCW's), and a row two
# wings match. A clone with no workshop beside it has no host rules and the join is skipped, as the queue-year fixer's is.
_c649={'held':0,'refused_distinct':0,'refused_multi':0,'refused_name_twin':0,'skipped_living':0,'skipped_alive':0,
       'urls':0,'refused_url_many':0,'refused_url_personal':0,'refused_url_name_addr':0,'refused_url_other_row':0}
_c649_undo=[]
_c649_Y=_c649_FH=None
_c649_keydir=next((d for d in (_os.path.join(_WORKSHOP,'tools'),)
                   if _os.path.exists(_os.path.join(d,'year_key.py'))
                   and _os.path.exists(_os.path.join(d,'freehost_guard.py'))),None)
if _c649_keydir is None:
    print('ADDRESS JOIN: no workshop host rules beside this clone (tools/year_key.py + tools/freehost_guard.py); the address join is skipped')
else:
    try:
        sys.path.insert(0,_c649_keydir)                  # python -I drops the script's own dir; the queue-year fixer does the same
        import year_key as _c649_Y, freehost_guard as _c649_FH
    except Exception as _e:
        print(f'ADDRESS JOIN: the workshop host rules would not import ({type(_e).__name__}: {_e}); the address join is skipped')
        _c649_Y=_c649_FH=None

_c649_WB=re.compile(r'^https?://web\.archive\.org/web/\d+(?:id_|if_)?/',re.I)
_c649_URL=re.compile(r'https?://[^\s"\'<>\\)]+')
_c649_NAMEADDR=re.compile(r'\(([a-z0-9.\-]+\.[a-z]{2,6}(?:/[^)\s]*)?)\)')
_c649_STOP={'the','a','an','of','and'}
_c649_DIST=re.compile(r'\bnot the\b|\bis not (?:the|a)\b|name twin|name-twin|unrelated|not the same|'
                      r'should not be confused|different fed|no relation|distinct(?!ive)|separate fed|'
                      r'shares its (?:full )?name|shares the .{0,20}acronym',re.I)
_c649_SENT=re.compile(r'[^.;!?]+[.;!?]?')
_c649_PROT=re.compile(r'(?:https?://)?[A-Za-z0-9][A-Za-z0-9.\-]*\.[A-Za-z]{2,6}(?:/[^\s,;]*)?')

def _c649_strings(o):
    if isinstance(o,dict):
        for v in o.values(): yield from _c649_strings(v)
    elif isinstance(o,list):
        for v in o: yield from _c649_strings(v)
    elif isinstance(o,str): yield o

def _c649_sentences(s):
    """Sentences, with every address held whole first: a host's own dots are not sentence ends."""
    hold=[]
    def _keep(m):
        hold.append(m.group(0)); return '\x01%d\x01'%(len(hold)-1)
    t=_c649_PROT.sub(_keep,s)
    for m in _c649_SENT.finditer(t):
        yield re.sub(r'\x01(\d+)\x01',lambda x: hold[int(x.group(1))],m.group(0))

def _c649_tenants(u,label=''):
    """THE identity keys for one address: freehost_guard.lead_scope's own scope for it, normalised. Nothing is restated
    here, and an address that names no tenant on a multi-tenant host gets no key at all. TWO scopes are taken, so the
    two sides of a join cannot disagree on one address because their NAMES differ: the scope under this record's own
    name (which may be the whole host, when the fed's name is in the domain) and the scope under no name at all (always
    the narrower path scope). A path key can only ever tie two records that share a host AND a directory."""
    out=set()
    if _c649_Y is None or not u: return out
    u=_c649_WB.sub('',str(u).strip())
    if not u or u.lower().startswith('mailto:'): return out
    h=_c649_Y.host_of(u)
    if not h or '.' not in h: return out
    for lab in ({label or '', ''} if label else {''}):
        try:
            scope,prefix,_why=_c649_FH.lead_scope(u if '://' in u else 'http://'+u,lab)
        except Exception:
            continue
        if not scope or not prefix: continue
        t=re.sub(r'^https?://','',str(prefix).strip()).rstrip('$').rstrip('/').lower()
        out.add(re.sub(r'^www\d*\.','',t))
    return out

def _c649_addrs(o,extra_name=None):
    out=set()
    for s in _c649_strings(o):
        for m in _c649_URL.finditer(s): out.add(m.group(0).rstrip('",.);'))
    if extra_name:
        for m in _c649_NAMEADDR.finditer(str(extra_name)): out.add('http://'+m.group(1))
    return out

def _c649_keys(o,extra_name=None,label=''):
    out=set()
    for u in _c649_addrs(o,extra_name): out|= {k for k in _c649_tenants(u,label) if k}
    return out

def _c649_base(nm):
    s=re.sub(r'\s*\u2014.*$','',str(nm or ''))
    s=re.sub(r'\s*\(.*?\)',' ',s).lower().replace('&',' and ')
    s=re.sub(r'[^a-z0-9 ]+',' ',s)
    return ' '.join(w for w in s.split() if w and w not in _c649_STOP)

def _c649_acr(nm):
    out=set(); nm=str(nm or '')
    for m in re.findall(r'\(([^)]*)\)',nm):
        t=m.strip()
        if re.fullmatch(r'[A-Z][A-Za-z0-9.\-]{1,9}',t) and t.upper()==t.replace('.','').upper():
            out.add(re.sub(r'[^A-Za-z0-9]','',t).upper())
    head=nm.split('(')[0].strip(); toks=head.split()
    if len(toks)==1 and re.fullmatch(r'[A-Z0-9.\-]{2,10}',toks[0]):
        out.add(re.sub(r'[^A-Za-z0-9]','',toks[0]).upper())
    return {a for a in out if 2<=len(a)<=10}

def _c649_disclaims(obj,tokens):
    """True when a sentence of this record carries a distinctness marker AND names the other record (its name, its
    acronym or the shared address): the record states that the address is the OTHER fed's."""
    toks=[t.lower() for t in tokens if t and len(str(t))>3]
    if not toks: return False
    for s in _c649_strings(obj):
        if not _c649_DIST.search(s): continue
        for sent in _c649_sentences(s):
            if not _c649_DIST.search(sent): continue
            low=sent.lower()
            if any(t in low for t in toks): return True
    return False

if _c649_Y is not None:
    _c649_wings=[p for p in ps if isinstance(p,dict) and p.get('id')]
    _c649_wk={}; _c649_wn={}
    for p in _c649_wings:
        _c649_wk[p['id']]=_c649_keys(p,label=p.get('full_name') or p.get('name') or '')
        bs=set(); ac=set(); tk=set()
        for nm in [p.get('name'),p.get('full_name')]+list(p.get('aka') or []):
            if not isinstance(nm,str) or not nm.strip(): continue
            b=_c649_base(nm)
            if b and len(b)>3: bs.add(b)
            ac|=_c649_acr(nm); tk.add(nm); tk.add(re.sub(r'\s*\(.*?\)','',nm).strip())
        if re.fullmatch(r'[A-Za-z0-9]{2,10}',str(p.get('name') or '')): ac.add(str(p['name']).upper())
        _c649_wn[p['id']]=(bs,ac,{t for t in tk if t})
    _c649_count={}
    for r in fr:
        if isinstance(r,dict) and r.get('name'): _c649_count[r['name']]=_c649_count.get(r['name'],0)+1
    _c649_already={nm for _,nm,_ in hits}
    for r in fr:
        if not isinstance(r,dict) or not r.get('name'): continue
        if r.get('status') in ('held','mined') or r.get('held_as'): continue
        if r['name'] in _c649_already: continue
        if str(r.get('status') or '')=='verified-alive': _c649['skipped_alive']+=1; continue
        rk=_c649_keys(r,r['name'],label=r['name'])
        if not rk: continue
        rb=_c649_base(r['name']); ra=_c649_acr(r['name'])
        cands=[]
        for p in _c649_wings:
            shared=rk & _c649_wk[p['id']]
            if not shared: continue
            bs,ac,_tk=_c649_wn[p['id']]
            if not ((rb and rb in bs) or (ra & ac)): continue
            cands.append((p['id'],p,sorted(shared)))
        if not cands: continue
        _live=[c for c in cands if _c541_living(c[1])]
        cands=[c for c in cands if not _c541_living(c[1])]
        if not cands:
            if _live: _c649['skipped_living']+=1
            continue
        if _c649_count.get(r['name'],0)!=1:
            _c649['refused_name_twin']+=1
            print('ADDRESS JOIN refused:',repr(r['name']),'| the name is not unique in frontier.json'); continue
        if len(cands)>1:
            _c649['refused_multi']+=1
            print('ADDRESS JOIN refused:',repr(r['name']),'| two or more wings match on the address:',
                  ', '.join(c[0] for c in cands)); continue
        wid,p,shared=cands[0]
        _hosts=set(shared)|{s.split('/')[0] for s in shared}
        _rtok={r['name'],re.sub(r'\s*\(.*?\)','',r['name']).strip()}|ra
        _wtok=set(_c649_wn[wid][2])|_c649_wn[wid][1]
        if _c649_disclaims(r,_wtok|_hosts) or _c649_disclaims(p,_rtok|_hosts):
            _c649['refused_distinct']+=1
            print('ADDRESS JOIN refused:',repr(r['name']),'| wing',wid,'| one of the two records states',
                  shared[0],"is the other fed's"); continue
        hits.append((wid,r['name'],r.get('status'))); _c649['held']+=1
        print('address join:',repr(r['name']),'<- wing',wid,'| tenant key',shared[0])
    print('ADDRESS JOIN: %d row(s) offered by address | refused %d (the address is the other fed\'s), %d (two wings), '
          '%d (name twin) | left alone %d (living wing), %d (the row reads verified-alive)'
          % (_c649['held'],_c649['refused_distinct'],_c649['refused_multi'],_c649['refused_name_twin'],
             _c649['skipped_living'],_c649['skipped_alive']))

def norm(u):
    u=(u or '').strip().lower(); u=re.sub(r'^https?://','',u); u=re.sub(r'^www\.','',u); return u.replace(':80/','/').rstrip('/')
UW=f'{_WORKSHOP}/url-walk'; Q=f'{UW}/timemap-queue-held-frontier.tsv'; known=set()
for f in [f'{UW}/manifest.tsv',f'{UW}/fetch-plan.tsv',f'{UW}/direct-collect-queue.tsv']+glob.glob(f'{UW}/timemap-queue-*.tsv')+glob.glob(f'{UW}/cdx*queue*.tsv'):
    try:
        for line in open(f,encoding='utf-8',errors='ignore'):
            for u in re.findall(r'https?://\S+',line): known.add(norm(re.sub(r'^https://web\.archive\.org/web/\d+(id_)?/','',u)))
    except OSError: pass

# ---- THE URL HALF (hook c649, lane FRONTFIX1, 2026-11-15) -----------------------------------------------------------
# The mirror of the step above: that one takes a RETIRED row's url to the timemap queue; this one takes a public address
# the WORKSHOP'S OWN QUEUES already carry under a row's exact name back onto a row that reads url null -- the gap the
# Janitor named on SCRA, whose queue rows stood at priority -6 while its frontier row had no address at all. Written
# only where every one of these holds, so nothing is ever guessed:
#   the row reads url null; its name is UNIQUE in frontier.json (no name twin); a queue row names that frontier row
#   EXACTLY (row_name == the row's name, never a looser join); and exactly ONE public address stands under that name.
# A PERSONAL ACCOUNT PAGE IS NEVER SERVED (D704, and FRONTSYNC1's own reading): a ~user, /users/ or /members/ path, or
# an address carrying a withheld marker, is dropped before the count, so a row whose only attested address is personal
# keeps url null. The queue files are the ones the step above already reads, by their own row_name column.
_c649_PERSONAL=re.compile(r'/~|/users?/|/members?/|withheld|\[.*?\]')
_c649_qfiles=[f'{UW}/cdx-ration-queue.tsv',f'{UW}/fetch-plan.tsv',f'{UW}/direct-collect-queue.tsv'] \
    + sorted(glob.glob(f'{UW}/timemap-queue-*.tsv')) + sorted(glob.glob(f'{UW}/cdx*queue*.tsv'))
_c649_rcount={}
for _r in fr:
    if isinstance(_r,dict) and _r.get('name'): _c649_rcount[_r['name']]=_c649_rcount.get(_r['name'],0)+1
_c649_want={}
for _r in fr:
    if not isinstance(_r,dict) or not _r.get('name') or _r.get('url'): continue
    if _c649_rcount[_r['name']]!=1: continue
    _c649_want[_r['name']]=_r
_c649_found={}; _c649_owner=None
if _c649_want:
    import csv as _c649_csv
    for _f in list(dict.fromkeys(_c649_qfiles)):
        try:
            with open(_f,encoding='utf-8',errors='ignore') as _fh:
                _rd=_c649_csv.reader(_fh,delimiter='\t'); _hdr=next(_rd,None) or []
                if 'row_name' not in _hdr: continue
                _ni=_hdr.index('row_name')
                _ui=next((_hdr.index(c) for c in ('prefix_url','original_url','url') if c in _hdr),None)
                if _ui is None: continue
                for _row in _rd:
                    if len(_row)<=max(_ni,_ui): continue
                    _nm=_row[_ni].strip().strip('"'); _u=_row[_ui].strip()
                    if _nm not in _c649_want or not _u.lower().startswith('http'): continue
                    _u=_u.rstrip('$').rstrip('*').rstrip()
                    if _c649_PERSONAL.search(_u): _c649['refused_url_personal']+=1; continue
                    _c649_found.setdefault(_nm,{}).setdefault(norm(_u),_u)
        except OSError: pass
for _nm in sorted(_c649_found):
    _us=_c649_found[_nm]
    if len(_us)!=1:
        _c649['refused_url_many']+=1
        print('url not written:',repr(_nm),'| the workshop queues carry',len(_us),'public addresses under this exact name')
        continue
    _u=next(iter(_us.values()))
    # the row's own NAME often carries its address ("Bad Blood Wrestling (badblood.8m.com, 1999)"); a queue address on
    # another tenant CONTRADICTS it, and the row's own words win (lane FRONTSYNC1 refused exactly this pair by hand)
    _nb=set()
    for _m in _c649_NAMEADDR.finditer(_nm): _nb |= _c649_tenants('http://'+_m.group(1),_nm)
    _nb={k for k in _nb if k}
    if _nb and not (_nb & _c649_tenants(_u,_nm)):
        _c649['refused_url_name_addr']+=1
        print('url not written:',repr(_nm),'|',_u,"is not the address the row's own name carries"); continue
    # an address ANOTHER frontier row already carries is that row's, never this one's (lane FRONTFIX2, 2026-11-15: a
    # 2026-09-06 timemap line carried https://97rpt.com/ under "High Octane Wrestling (HOW)" from the redirect GAVELS
    # D857 ruled does not make HOW XPRO; the verified-alive XPRO row carries 97rpt.com, and registry-validate flags the
    # pair under v124(d)). Keys are the same tenant keys as the join, so a shared free host never counts on its own.
    if _c649_owner is None:
        _c649_owner={}
        for _r in fr:
            if isinstance(_r,dict) and _r.get('url') and _r.get('name'):
                for _k in (_c649_tenants(_r['url'],_r['name']) or {norm(_r['url'])}): _c649_owner.setdefault(_k,_r['name'])
    _ow=sorted({_c649_owner[_k] for _k in (_c649_tenants(_u,_nm) or {norm(_u)}) if _k in _c649_owner} - {_nm})
    if _ow:
        _c649['refused_url_other_row']+=1
        print('url not written:',repr(_nm),'|',_u,'is already the address of another frontier row:',repr(_ow[0])); continue
    if not dry: _c649_want[_nm]['url']=_u
    _c649['urls']+=1
    print(f'{"would write" if dry else "wrote"} url: {_u} ({_nm!r})')
print('URL HALF: %d url(s) written | refused %d (more than one public address under the exact name), %d (the address '
      'contradicts the one the row\'s own name carries) | %d queue line(s) dropped as a personal account page'
      % (_c649['urls'],_c649['refused_url_many'],_c649['refused_url_name_addr'],_c649['refused_url_personal']))

seen=set(); n=0; carry=[]; held_now=[]
for pid,name,st in hits:
    if name in seen: continue
    seen.add(name); n+=1; print(f'{"would set" if dry else "set"} held: {name!r} ({st}) <- wing {pid}')
    u=byname[name].get('url')
    if u and norm(u) not in known: known.add(norm(u)); carry.append((name,u,pid))
    held_now.append((name,pid))
    if not dry:
        wing=[x.get("name") for x in ps if isinstance(x,dict) and x.get("id")==pid][0]
        _c649_undo.append((name,byname[name].get('status'),byname[name].get('notes')))   # hook c649
        byname[name]['status']='held'
        byname[name]['notes']=(byname[name].get('notes') or '').rstrip()+f' Held as {wing} ({TODAY}).'
for name,u,pid in carry: print(f'{"would queue" if dry else "queued"} unmined url: {u} ({name} -> {pid})')
if not dry and carry:
    new=not _os.path.exists(Q)
    with open(Q,'a',encoding='utf-8') as fh:
        if new: fh.write('priority\trow_name\toriginal_url\twhy\n')
        for name,u,pid in carry: fh.write(f'3\t{name}\t{u}\tfrontier row retired on promotion to {pid} ({TODAY}); its url not yet mined\n')
# ---- HUB-EDGES-CARRY (hook c334) + MINTED-WINGS (hook c338): identifying hub sightings -> community-presence edges ---
# Before frontier.json is written: if the edges cannot be carried, no row is held this run (each is tried again next
# run); if frontier.json then fails, the edges already landed are deduped by (a, b, nature) on the re-run.
# Two sources, ONE rule (hub_edges.py's edges_for):
#   (a) the rows THIS run held (above), the c334 case: a wing promoted off the frontier by a provenance claim or pointer;
#   (b) MINTED-WINGS (c338): every frontier row already status held/mined whose wing resolves by a museum-recorded join
#       (held_as, a wing's frontier_row/frontier_rows pointer, a "Held as <wing> (date)" note) -- the accession-minted
#       wings, which never pass through (a). The rule, the endpoint test and the dedupe are the same, so a tree whose
#       edges are carried gets nothing new and the standing check hub-edges-carry reads 0.
AP=M+'affiliations.json'; hub_new=[]
_minted=[]
if True:
    try:
        sys.path.insert(0,_TOOLS); import hub_edges as _HE              # python -I drops the script's own dir
        _araw=open(AP,encoding='utf-8').read(); _A=json.loads(_araw); _arows=_A if isinstance(_A,list) else _A['affiliations']
        _eol='\n' if _araw.endswith('\n') else ''
        _ind=next((i for i in (1,2,4) if json.dumps(_A,ensure_ascii=False,indent=i)+_eol==_araw),None)
        if _ind is None: raise ValueError('affiliations.json does not round-trip at indent 1, 2 or 4; not rewritten')
        _ctx=_HE.Context(ps,fr,_arows,_HE.banned_re(_ROOT))
        # (b) MINTED-WINGS: the already-held/mined rows, in the file's own order, after the rows held above
        _done={nm for nm,_ in held_now}
        for r in fr:
            if not isinstance(r,dict) or r.get('status') not in ('held','mined') or not r.get('community_presence'): continue
            nm=r.get('name')
            if not nm or nm in _done: continue
            w=_ctx.join(r)
            if not w: continue                      # no recorded join: README debt 1, a reading, never a guess
            _done.add(nm); _minted.append((nm,w))
        for name,pid in held_now+_minted:
            r=byname.get(name) or next((x for x in fr if isinstance(x,dict) and x.get('name')==name),None)
            if not r or not r.get('community_presence'): continue
            es,sk=_ctx.edges_for(r,pid)
            for e in es:
                _ctx.have.add(_HE.edge_key(e)); hub_new.append(e)
                print(f'{"would carry" if dry else "carried"} hub edge: {pid} -> {e["b"].get("id") or e["b"].get("name")} ({e["period"]})')
            for h,why in sk:
                if why!='edge already held': print(f'hub sighting left alone: {name!r} / {h!r}: {why}')
        if hub_new and not dry:
            _arows.extend(hub_new); _tmp=AP+'.c338tmp'
            with open(_tmp,'w',encoding='utf-8') as fh: fh.write(json.dumps(_A,ensure_ascii=False,indent=_ind)+_eol)
            _os.replace(_tmp,AP)
    except Exception as _e:
        print(f'HUB-EDGES-CARRY FAILED ({type(_e).__name__}: {_e}); no frontier row is held this run'); hub_new=[]; n=0
        # hook c649: the url half can still write frontier.json this run, so "no frontier row is held" must be true on
        # the rows in hand too -- each goes back to the status and notes it had before the hold pass touched it.
        for _nm,_st,_nt in _c649_undo:
            _row=byname.get(_nm)
            if _row is None: continue
            if _st is None: _row.pop('status',None)
            else: _row['status']=_st
            if _nt is None: _row.pop('notes',None)
            else: _row['notes']=_nt
        _c649_undo=[]
print('hub edges carried on promotion:',len(hub_new),'| minted/already-held rows offered:',len(_minted))
if not dry and (n or _c649['urls']): json.dump(F,open(M+'frontier.json','w',encoding='utf-8'),indent=1,ensure_ascii=False); open(M+'frontier.json','a').write('\n')
print('frontier rows retired on promotion:',n,'| unmined urls carried to the timemap queue:',len(carry))
print('hook c649 | held by the address join:',_c649['held'],'| urls written:',_c649['urls'],'| refusals:',{k:v for k,v in _c649.items() if k.startswith('refused')})
