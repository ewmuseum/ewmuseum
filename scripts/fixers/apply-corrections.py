#!/usr/bin/env python3
"""Apply a lane's delta/data/registry-corrections.json to museum/data/promotions.json.
Rows: {slug, field, old, new, evidence?}. For field "closed"/"founded" also accepts a sibling row for "years"; if none, years is rebuilt from founded/closed dates (YYYY[–YYYY]). Usage: apply-corrections.py <corrections.json> [--dry]

2026-09-27 (job J48), three gaps closed — see the workshop's kit-j48/README.md:
  1. OLD-MATCHED. A row that REPLACES a value (the plain set, and "__REMOVE__") and carries `old` lands only where the
     live value still equals `old`; where it already equals `new` the row is reported already-correct and skipped; a
     stale `old` is printed and LEFT, and the script exits 1 so the window does not stamp the file .APPLIED
     (apply-affiliations-corrections.py's rule; apply-page-corrections.py's exit, J38d). A correction whose premise has
     moved is a ruling to re-take, not a write to force. Rows with no `old`, and the APPEND/MERGE shapes below, are
     untouched by the guard and behave exactly as before.
  2. OWN INDENT. promotions.json is rewritten in the indent it is committed at (2), not at 1 — a wrong indent once made
     a 356k-line diff (2026-09-26). The file is written only when its bytes actually change.
  3. provenance_notes[i].<key> — a field INSIDE an existing provenance record (the shape nothing could correct before;
     three restored `cwo` tokens waited on it). `old` is REQUIRED there. The index is a HINT: the record is found by its
     own content — its value at <key> equal to `old`, plus every key of an optional `record_match` {key: value} — so a
     record appended or removed since the filing cannot move the write onto its neighbour. Exactly one record must
     match, else the row is printed and left (exit 1); where the only match already reads `new` the row is skipped.
  4. sources[i].<key> and sources[i] (hook c292, 2026-10-12, board card ywa-sources-path) — shape 3 carried over to the
     promotion's own sources[]. A list `new` on "sources" only MERGES, so every packet of one walked board added one more
     entry with its own window. sources[i].<key> rewrites one field (the window) of ONE existing entry, found by its own
     content exactly as in 3 (`old` required, optional record_match, exactly one match; an entry already reading `new` is
     skipped). sources[i] with new "__REMOVE__" and `old` = the whole live entry drops that one entry: exactly one entry
     must equal `old`; none = already absent (skipped); the wing's only source is never removed (sources[] is never empty).
  Because a stale row now leaves the file unstamped, a later window RE-RUNS it: every shape in this script therefore has
  to be a no-op on its second run. The one that was not — a string `new` on provenance_notes, appended unconditionally —
  now skips a ruling whose text is already filed (compared against each record's own `claim`/`summary`, including the
  typed-record converter's truncated form), and every row that landed is recorded in `apply-corrections.PARTIAL` at the
  WAVE ROOT, beside READY/APPLIED (workshop, never under museum/, and never inside delta/data, where land-check would
  read it as data nothing lands), so a re-run skips it outright. That sidecar is removed the moment the file lands clean.
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import sys, json,sys,os,re,subprocess,hashlib
if _live_running("^(sh -c )?node scripts/(privacy-check|cross-reference|validate|registry-validate|build-data)", _ROOT): sys.exit("REFUSED: museum scripts running")
p=sys.argv[1]; dry="--dry" in sys.argv; M=f"{_ROOT}/data/promotions.json"
RAW=open(M,encoding="utf-8").read(); P=json.loads(RAW); rows=P if isinstance(P,list) else P["promotions"]; by={r["id"]:r for r in rows}
C=json.load(open(p)); C=(C.get("corrections") or C.get("rows")) if isinstance(C,dict) and isinstance(C.get("corrections") or C.get("rows"),list) else (C if isinstance(C,list) else [C]); touched=set()  # L311 filed a {"_schema_version","corrections":[…]} envelope
LANDED=[]; stale=0                                   # LANDED = every row that landed or was already correct (the years rebuild reads it, not C)
_wv=p.split("/delta/data/")[0] if "/delta/data/" in p else None
SIDE=(_wv+"/apply-corrections.PARTIAL") if _wv else (p+".PARTIAL")   # fingerprints of the rows that landed while the file stayed
                                                     # unstamped. At the WAVE ROOT, beside READY/APPLIED: inside delta/data it
                                                     # would itself raise land-check's L-NOAPPLIER (nothing reads it as data).
DONE=set()
if _os.path.exists(SIDE):
    try: DONE=set(json.load(open(SIDE,encoding="utf-8")))
    except Exception: DONE=set()
def fp(c): return hashlib.sha1(json.dumps(c,sort_keys=True,ensure_ascii=False).encode("utf-8")).hexdigest()
PN_PATH=re.compile(r"^provenance_notes\[(\d+)\]\.([A-Za-z_][A-Za-z0-9_]*)$")
SRC_PATH=re.compile(r"^sources\[(\d+)\](?:\.([A-Za-z_][A-Za-z0-9_]*))?$")   # hook c292: one entry of the promotion's sources[] (docstring 4)
def indent_of(text,obj):
    """The file's own indent, so a write is a one-row diff and not 356k lines (memory registry-json-indent, 2026-09-26).
    The first indented line's own width is tried first (one dump of a 14 MB file, not three), then 1/2/4."""
    cand=[]
    for line in text.split("\n",40)[1:]:
        if line.startswith(" "): cand=[len(line)-len(line.lstrip(" "))]; break
    for i in cand+[x for x in (2,1,4) if x not in cand]:
        if json.dumps(obj,ensure_ascii=False,indent=i)+("\n" if text.endswith("\n") else "")==text: return i
    return cand[0] if cand else 1
def already_filed(cur,text):
    # the ruling is already on the list: its own text, or the typed-record converter's truncated summary of it
    # (fix-provenance-notes.py rewrites {claim,evidence,grade} into {kind,…,summary}, and summary is shortened)
    for x in cur:
        if not isinstance(x,dict): continue
        for k in ("claim","summary"):
            v=x.get(k)
            if not isinstance(v,str): continue
            if v==text: return True
            if v.endswith("…") and len(v)>8 and text.startswith(v[:-1]): return True
    return False
# --- TYPED PROVENANCE AT MINT (2026-11-19, HOOK c798, lane TYPEDPN1) -------------------------------------
# THE ROOT. A string `new` on provenance_notes appends a RULING (the branch below). It used to append it as a
# LEGACY {claim, evidence, grade} record. The standing preflight fixer fix-provenance-notes.py (ORDER.txt line
# 38, wrapping convert-provenance-notes.py) types every legacy record it finds -- but the window lands waves
# AFTER preflight, so a record minted here stood live as legacy for a whole cycle, and land-check.py's
# provenance-notes block (its L-PNOTE rules) refuses any LATER wave on that wing that carries it forward.
# Window 873 minted one that way (jtf-squaretable provenance_notes[6], read live on 2026-11-19).
# THE FIX. The record is typed HERE, at mint, by the converter's OWN convert_entry -- imported from
# convert-provenance-notes.py, never a second copy of the classification, date, source, subject or summary
# rules -- so what the window lands is byte for byte what the next preflight would have produced from the
# legacy record, and nothing legacy is ever written live. The free `claim`/`evidence` text keeps its workshop
# home: convert_entry's own narrative goes to the wing's provenance-narrative file, as the converter files it.
_C798={}
def _c798_kit():
    """convert-provenance-notes.py by path (its file name is not an importable identifier); module, markers
    and this run's `recorded` fallback date cached. The converter's own module-level code only defines
    things -- its gate guard runs in main(), which is never called from here. No bytecode is written while
    it loads: the import would otherwise leave a .pyc of the converter and of provenance_classify under
    museum/scripts/fixers/__pycache__ (the window runs this applier with -I, which does not stop that)."""
    if not _C798:
        import importlib.util, datetime
        src=_os.path.join(_TOOLS,"convert-provenance-notes.py")
        spec=importlib.util.spec_from_file_location("c798_convert_provenance_notes",src)
        mod=importlib.util.module_from_spec(spec)
        _dwb=sys.dont_write_bytecode; sys.dont_write_bytecode=True
        try: spec.loader.exec_module(mod)
        finally: sys.dont_write_bytecode=_dwb
        _C798["mod"]=mod; _C798["markers"]=mod.pc.load_markers(_ROOT)
        _C798["as_of"]=datetime.date.today().isoformat()
    return _C798
def _c798_typed(legacy,wing_id):
    """(typed record, narrative) for one legacy {claim, evidence, grade}, from the converter's own function."""
    k=_c798_kit()
    record,narrative,_flagged=k["mod"].convert_entry(legacy,wing_id,k["markers"],k["as_of"])
    return record,narrative
def _c798_file_narrative(wing_id,idx,record,narrative):
    """The claim/evidence text, verbatim, in the wing's workshop narrative file (never under museum/), in
    convert-provenance-notes.py's own per-entry form. Best effort: the typed record has landed either way,
    and a workshop path that cannot be written must not fail a wave's landing."""
    try:
        d=_os.path.join(_WORKSHOP,"desk","provenance-narrative"); _os.makedirs(d,exist_ok=True)
        path=_os.path.join(d,f"{wing_id}.md"); new=not _os.path.exists(path)
        with open(path,"a",encoding="utf-8") as fh:
            if new:
                fh.write(f"# Provenance narrative -- {wing_id}\n\n")
                fh.write("Workshop-only. Full original `claim`/`evidence`/`note` text for every typed "
                         f"`provenance_notes[]` record minted on {wing_id}'s promotions.json row, written by "
                         "convert-provenance-notes.py's own convert_entry (PROVENANCE-NOTES-01) as the record "
                         "was minted -- by the preflight fixer fix-provenance-notes.py, or at mint by "
                         "apply-corrections.py (hook c798). Never served; lives under archive/, not museum/. "
                         "Each entry below is cross-referenced by its typed record's own index in "
                         "promotions.json.\n\n")
            fh.write(f"## entry {idx} -- kind={record['kind']} grade={record['grade']} recorded={record['recorded']}\n\n")
            fh.write(narrative+"\n\n")
    except Exception as e:
        print(wing_id,"provenance_notes: the typed record stands; its narrative could not be filed:",e)
# --- end typed provenance at mint (c798) -----------------------------------------------------------------
def yr(d): m=re.match(r"(\d{4})",str(d or "")); return m.group(1) if m else None
def norm(c):
    # window 67b (2026-09-06): lanes file rows keyed by "id" and in two extra shapes — {id, <field>: value} and {id, provenance_notes_append: text}
    # hook c143 (2026-10-08, lane APPLIER-DEBT): the unconditional setdefault INSERTED slug=None on a row that carries no
    # `id` (every {wing, record} row), and a slug KEY that is present-but-None then froze both fallbacks meant to catch it —
    # this function's own setdefault("slug", c.get("wing")) below, and the loop's `if "slug" not in c`. The row printed
    # "no such wing: None" and landed nothing. Set slug only from an id that is actually there.
    c=dict(c)
    if c.get("id") is not None: c.setdefault("slug",c["id"])
    if "field" not in c:
        if "provenance_notes_append" in c: c["field"]="provenance_notes"; c["new"]=c.pop("provenance_notes_append")
        elif isinstance(c.get("record"),dict) and ("wing" in c or "id" in c):
            # 2026-09-21: LANE-TEMPLATE-provenance-notes.md taught {wing, record} until today; this skipped 29 typed records
            # from eight landed waves. A {wing, record} row is one provenance record to append (list merge, never replace).
            c["field"]="provenance_notes"; c["new"]=[c.pop("record")]
            # hook c143: the 2026-09-21 fix above never actually landed a {wing, record} row — slug was already None by here, so
            # this setdefault was a no-op (the one wave that needed it worked around it by filing the wing as `id`). Set it.
            if c.get("slug") is None and c.get("wing") is not None: c["slug"]=c["wing"]
        else:
            ks=[k for k in c if k not in ("id","slug","evidence","grade","old","note","reason")]
            if len(ks)==1: c["field"]=ks[0]; c["new"]=c[ks[0]]
    return c
FPS=[fp(c) for c in C]                               # fingerprint the row AS FILED, before normalisation
C=[norm(c) for c in C]
missing_wings=set()
for _i,c in enumerate(C):
    if "slug" not in c:  # 2026-09-09: lanes sometimes key the wing as id/promotion/wing
        for k in ("id","promotion","wing","promotion_id"):
            if k in c: c["slug"]=c[k]; break
    if "field" not in c or "new" not in c: print("row skipped (no field/new):",{k:str(v)[:60] for k,v in c.items()}); continue
    if FPS[_i] in DONE: print(c.get("slug"),c.get("field"),": already landed by an earlier run of this file (.PARTIAL); skipped"); LANDED.append(c); continue
    if c.get("field") in ("founded","closed") and not isinstance(c.get("new"),dict):
        print(c.get("slug"),c.get("field"),": REFUSED — founded/closed take an object {date, precision, source}, not a string; carried as a provenance note instead"); c={"slug":c.get("slug"),"field":"provenance_notes","new":f"Note filed against {c.get('field')} (2026-09-05, shape refused): {c.get('new')}"}
    r=by.get(c["slug"])
    if not r: print("no such wing:",c["slug"]); missing_wings.add(c["slug"]); continue
    f=c["field"]; mpn=PN_PATH.match(str(f)); msrc=SRC_PATH.match(str(f))   # hook c292
    if not (mpn or msrc): print(c["slug"],f,":",json.dumps(r.get(f))[:80],"→",json.dumps(c["new"])[:80])
    if isinstance(r.get("provenance_notes"),str): r["provenance_notes"]=[{"claim":r["provenance_notes"],"evidence":"registry note","grade":"presumed"}]
    if msrc:
        # hook c292 (2026-10-12, board card ywa-sources-path): one entry of the promotion's own sources[] (docstring 4). The
        # index is a hint; the entry is found by its own content, as for provenance_notes[i].<key> below. Nothing else moves.
        idx=int(msrc.group(1)); key=msrc.group(2); ss=r.get("sources")
        if not isinstance(ss,list): print(c["slug"],f,": REFUSED — the wing has no sources list"); stale+=1; continue
        if "old" not in c: print(c["slug"],f,": REFUSED — a sources[i] row must carry `old` (nothing inside a source entry is written blind)"); stale+=1; continue
        if key is None:
            if c["new"]!="__REMOVE__" or not isinstance(c["old"],dict):
                print(c["slug"],f,': REFUSED — a whole sources[i] row only removes an entry (new "__REMOVE__", old = the whole live entry); a field inside one is sources[i].<key>'); stale+=1; continue
            hits=[i for i,s in enumerate(ss) if s==c["old"]]
            if not hits: print(c["slug"],f,": no entry equals this row's `old`: already absent; skipped"); LANDED.append(c); continue
            if len(hits)!=1: print(c["slug"],f,f": REFUSED — {len(hits)} identical entries equal this row's `old`; left for a ruling"); stale+=1; continue
            if len(ss)==1: print(c["slug"],f,": REFUSED — that entry is the wing's only source (sources[] is never empty); left for a ruling"); stale+=1; continue
            i=hits[0]
            if i!=idx: print(c["slug"],f,f": index moved {idx} -> {i} (matched on the entry's own content, which is the real key)")
            print(c["slug"],f,": removed the entry",json.dumps(ss[i].get("window"),ensure_ascii=False)[:80])
            ss.pop(i); touched.add(c["slug"]); LANDED.append(c); DONE.add(FPS[_i]); continue
        if c["new"]=="__REMOVE__": print(c["slug"],f,": REFUSED — a field inside a source entry is rewritten, never removed (sources[i] removes a whole entry)"); stale+=1; continue
        mt=c.get("record_match") or {}
        if not isinstance(mt,dict): print(c["slug"],f,": REFUSED — record_match must be an object of live entry fields"); stale+=1; continue
        ok=lambda s: isinstance(s,dict) and all(s.get(k)==v for k,v in mt.items())
        hits=[i for i,s in enumerate(ss) if ok(s) and s.get(key)==c["old"]]
        done=[i for i,s in enumerate(ss) if ok(s) and s.get(key)==c["new"]]
        if not hits and done:
            print(c["slug"],f,f": sources[{done[0]}].{key} already reads the corrected value; skipped"); LANDED.append(c); continue
        if len(hits)!=1:
            print(c["slug"],f,f": REFUSED — {len(hits)} source entr(y/ies) match this row's own `old` at .{key}"+("" if mt else " (and the row gives no record_match to narrow it)")+"; left for a ruling"); stale+=1; continue
        i=hits[0]
        if i!=idx: print(c["slug"],f,f": index moved {idx} -> {i} (matched on the entry's own content, which is the real key)")
        print(c["slug"],f,":",json.dumps(ss[i].get(key),ensure_ascii=False)[:80],"→",json.dumps(c["new"],ensure_ascii=False)[:80])
        ss[i][key]=c["new"]; touched.add(c["slug"]); LANDED.append(c); DONE.add(FPS[_i]); continue
    if mpn:
        # 2026-09-27 (J48): a field inside an EXISTING provenance record. Index is a hint; the record is identified by its
        # own content (its <key> equal to `old`, plus every key of an optional record_match), so a moved index cannot
        # hit the wrong record. `old` is required; exactly one record must match; nothing else is ever touched.
        idx=int(mpn.group(1)); key=mpn.group(2); pn=r.get("provenance_notes")
        if not isinstance(pn,list): print(c["slug"],f,": REFUSED — the wing has no provenance_notes list"); stale+=1; continue
        if "old" not in c: print(c["slug"],f,": REFUSED — a provenance_notes[i].<key> row must carry `old` (nothing inside a record is written blind)"); stale+=1; continue
        mt=c.get("record_match") or {}
        if not isinstance(mt,dict): print(c["slug"],f,": REFUSED — record_match must be an object of live record fields"); stale+=1; continue
        ok=lambda rec: isinstance(rec,dict) and all(rec.get(k)==v for k,v in mt.items())
        hits=[i for i,rec in enumerate(pn) if ok(rec) and rec.get(key)==c["old"]]
        done=[i for i,rec in enumerate(pn) if ok(rec) and rec.get(key)==c["new"]]
        if not hits and done:
            print(c["slug"],f,f": provenance_notes[{done[0]}].{key} already reads the corrected value; skipped"); LANDED.append(c); continue
        if len(hits)!=1:
            print(c["slug"],f,f": REFUSED — {len(hits)} provenance record(s) match this row's own `old` at .{key}"+(""  if mt else " (and the row gives no record_match to narrow it)")+"; left for a ruling"); stale+=1; continue
        i=hits[0]
        if i!=idx: print(c["slug"],f,f": index moved {idx} -> {i} (matched on the record's own content, which is the real key)")
        print(c["slug"],f,":",json.dumps(pn[i].get(key))[:80],"→",json.dumps(c["new"])[:80])
        pn[i][key]=c["new"]; touched.add(c["slug"]); LANDED.append(c); DONE.add(FPS[_i]); continue
    if f=="provenance_notes" and isinstance(c["new"],str):
        # a lane's string 'new' for the notes list is a RULING to append, never a replacement of the whole list (L20, 2026-09-05)
        cur=r.setdefault("provenance_notes",[])
        if already_filed(cur,c["new"]): print(c["slug"],f,": that ruling is already on the wing's notes; skipped"); LANDED.append(c); continue  # 2026-09-27 (J48): a re-run must not file it twice
        # --- PN GRADE (hook c761, lane PNGRADE1) ---
        # This record cites nothing: the append builds {claim, evidence, grade} and never a sources[].  An empty
        # sources[] is lawful ONLY at grade "presumed" (land-check's provenance-notes block; validate-provenance-
        # notes), so the old default "primary-source" minted a live note every later wave on the wing was refused
        # for (six repaired by hand, PNOTE1/PNREPAIR1).  A row that names its own grade keeps it; a row that carries
        # sources is left exactly as it was.
        _c761_grade=c.get("grade") or ("primary-source" if c.get("sources") else "presumed")
        # --- end pn grade (c761) ---
        _legacy={"claim":c["new"],"evidence":str(c.get("evidence") or "the lane's own digest (workshop record)"),"grade":_c761_grade}  # evidence never empty (preflight 69b)
        # --- TYPED AT MINT (hook c798, lane TYPEDPN1) --- the record the branch would have appended is typed
        # by convert-provenance-notes.py's own convert_entry before it goes on the list (helper block above).
        # A converter that cannot type it leaves the row for a ruling -- the file stays unstamped and the
        # window re-reads it -- because a legacy record live for a cycle is exactly what land-check.py then
        # refuses this wing's next wave for. An identical typed record already on the list is skipped.
        try: _rec,_narr=_c798_typed(_legacy,c["slug"])
        except Exception as _e:
            print(c["slug"],f,f": REFUSED — the provenance-notes converter could not type this ruling ({_e}); a legacy record is never written live, so the row is left for a ruling"); stale+=1; continue
        if _rec in cur: print(c["slug"],f,": that ruling is already on the wing's notes as this same typed record; skipped"); LANDED.append(c); continue
        cur.append(_rec); _c798_file_narrative(c["slug"],len(cur)-1,_rec,_narr)
        # --- end typed at mint (c798) ---
        touched.add(c["slug"]); LANDED.append(c); DONE.add(FPS[_i]); continue
    if c["new"]=="__REMOVE__":  # the corrections sentinel = delete the field (2026-09-06: 186 rows served a literal "__REMOVE__" qualifier)
        if f not in r: print(c["slug"],f,": already absent; skipped"); LANDED.append(c); continue
        if "old" in c and r.get(f)!=c["old"]: print(c["slug"],f,": STALE — the live value does not match this row's own `old`, so the field this row meant to remove is not the field that is there; left for a ruling"); stale+=1; continue
        r.pop(f,None); touched.add(c["slug"]); LANDED.append(c); DONE.add(FPS[_i]); continue
    if isinstance(r.get(f),list) and not isinstance(c["new"],list):  # LIST-FIELD APPEND (2026-09-08): a single object handed to a list field (sources) appends, never replaces the held list
        if c["new"] not in r[f]: r[f].append(c["new"])
    elif isinstance(c["new"],list) and (isinstance(r.get(f),list) or r.get(f) is None) and f in ("provenance_notes","sources","community_presence","aliases","aka"):
        # 2026-09-13: a list `new` MERGES — every item not already held is appended; the live list is never replaced by a
        # wave's snapshot (several waves append claims to the same wing in one chain; a replacement dropped the others').
        cur=r.get(f) or []
        # --- TYPED AT MINT, LIST ROWS (2026-11-19, HOOK c802, lane TYPEDPN1; hook c798's helper block) ------
        # A wave may file a provenance record in a list row in the LEGACY {claim, evidence, grade} shape (the
        # {wing, record} shape above becomes exactly such a row). Appended as filed, it stood live as legacy
        # until the next preflight's fix-provenance-notes.py, and land-check.py's provenance-notes block
        # refuses the wing's next wave for it -- the defect hook c798 closed for a string `new`, by the arm
        # c798 left alone. Live cases: jtf-squaretable (wave ACC-LIVEDEAD-P1-1116) and mbc-1998 (wave
        # ACC-JTF-Z7-P3FEDS-1111). Each legacy-shaped item is typed by the converter's own convert_entry
        # (c798's _c798_typed) BEFORE the merge test, so the test compares typed records too; an item already
        # typed is merged unchanged; sources, community_presence, aliases and aka never reach this. A
        # converter that cannot type an item leaves the WHOLE row for a ruling and merges nothing.
        _c802=[]
        for item in c["new"]:
            if f=="provenance_notes" and isinstance(item,dict) and "claim" in item:
                try: _rec,_nar=_c798_typed(item,c["slug"]); _c802.append((_rec,_nar,item))
                except Exception as _e:
                    print(c["slug"],f,f": REFUSED — the provenance-notes converter could not type a record this row carries ({_e}); a legacy record is never written live, so the whole row is left for a ruling"); _c802=None; break
            else: _c802.append((item,None,item))
        if _c802 is None: stale+=1; continue
        for item,_narr,_filed in _c802:
            # held either way: the typed record on the list, or the legacy one the wing still carries from
            # before this hook (the merge test must not append a typed twin of a record already there)
            if item not in cur and _filed not in cur:
                cur.append(item)
                if _narr is not None: _c798_file_narrative(c["slug"],len(cur)-1,item,_narr)
        # --- end typed at mint, list rows (c802) ------------------------------------------------------------
        r[f]=cur
    else:
        # 2026-09-27 (J48): a REPLACE lands only where its own premise still holds. Idempotent, and a stale row is left.
        if "old" in c:
            if r.get(f)==c["new"]: print(c["slug"],f,": already reads the corrected value; skipped"); LANDED.append(c); continue
            if r.get(f)!=c["old"]: print(c["slug"],f,": STALE — the live value does not match this row's own `old`; left for a ruling (the premise moved: re-take the ruling against the live value)"); stale+=1; continue
        r[f]=c["new"]
    touched.add(c["slug"])
    LANDED.append(c); DONE.add(FPS[_i])
    if c.get("evidence"):
        pass  # served-text rule (the Janitor 2026-09-05/10): no audit-trail claim in served provenance_notes; the correction file is the receipt
for s in touched:
    r=by[s]
    # rebuild years ONLY when a date field actually LANDED (L283: 634 name/qualifier rows must not touch years; J48: a
    # refused founded/closed row must not rebuild years off a premise that did not land). An explicitly filed years row
    # anywhere in the file still suppresses the rebuild, landed or not.
    if not any(c.get("slug")==s and c.get("field")=="years" for c in C) and any(c.get("slug")==s and c.get("field") in ("founded","closed") for c in LANDED):
        a=yr((r.get("founded") or {}).get("date")); b=yr((r.get("closed") or {}).get("date"))
        if a: r["years"]=a if (not b or b==a) else f"{a}–{b}"; print(s,"years →",r["years"])
unstamped=bool(stale or missing_wings)   # the window stamps only on exit 0; anything else means this file is read again
if not dry:
    OUT=json.dumps(P,ensure_ascii=False,indent=indent_of(RAW,P))+"\n"
    if OUT!=RAW:
        tmp=M+".j48.tmp"; open(tmp,"w",encoding="utf-8").write(OUT); _os.replace(tmp,M); print("written")
    else: print("no change")
    if unstamped and DONE: json.dump(sorted(DONE),open(SIDE,"w",encoding="utf-8"))       # what landed, so a re-run skips it
    elif not unstamped and _os.path.exists(SIDE): _os.remove(SIDE)                       # the whole file landed: no partial state left
# --- THE PAGE'S DEPTH ROW FOLLOWS A LANDED DEPTH CORRECTION (hook c919, lane WINGROW1, 2026-11-23) ---------------------
# THE GAP. A wing page's "Depth" row (<dt class="k">Depth</dt><dd>...</dd>) is written ONCE, when gen-wing-index.py (or the
# minting wave's own build) makes the page, and nothing after that re-stamps it: stamp-promotion-headers.mjs re-stamps the
# caption (wingcaption) from data/promotions.json on every chrome run, but the Depth row sits outside every marker. So a
# registry-corrections.json row {id, field: "depth", old, new} landed the registry value and left the page serving the old
# phrase -- the shape a wave files when it adds documents to a LIVE wing whose row says "a single surviving document"
# (WINGDOC1's re-point of the WPWA wave onto live wpwa-1998, 2026-11-23). THE FIX. For every depth row that landed here
# (or already read its `new`), the wing page's Depth row is re-pointed old -> new, matched on the row's own `old` exactly
# as gen-wing-index.py escapes it, exactly once, by an atomic rename in the page's own mode. A depth row with no `old` is
# not synced (nothing on the page is written blind); a page whose Depth row does not read `old` once is LEFT and printed
# (487 live pages already differ from their rows: that drift is a ruling, never this hook's to settle). Only the Depth
# row's <dd> changes; no other byte of the page. Non-fatal: the registry write stands either way, and a re-run of this
# file repeats the sync (the "already reads" branch keeps the row in LANDED). Dry runs print what they would write.
# KILL SWITCH: C919_OFF=1 in the environment, or WORKSHOP_ROOT/ops-scratch/C919-OFF (any file) -> no page is touched (as before c919).
def _c919_sync_depth_rows():
    if _os.environ.get("C919_OFF") == "1" or _os.path.exists(_os.path.join(_SCRATCH, "C919-OFF")):
        print("c919: kill switch set; wing pages' Depth rows left as they are"); return
    import html as _h
    esc = lambda s: _h.escape(str(s or ""), quote=False)
    seen = set()
    for c in LANDED:
        if c.get("field") != "depth" or not isinstance(c.get("new"), str) or not isinstance(c.get("old"), str): continue
        s = c.get("slug"); r = by.get(s)
        if s in seen or not r or r.get("depth") != c["new"]: continue
        seen.add(s)
        page = _os.path.join(_ROOT, "promotions", str(s), "index.html")
        if not _os.path.isfile(page): print(s, "depth: c919 no wing page to re-point; left"); continue
        t = open(page, encoding="utf-8").read()
        want = f'<dt class="k">Depth</dt><dd>{esc(c["new"])}</dd>'; was = f'<dt class="k">Depth</dt><dd>{esc(c["old"])}</dd>'
        if was not in t and t.count(want) == 1: print(s, "depth: c919 the page's Depth row already reads the corrected value"); continue
        if t.count(was) != 1:
            print(s, f"depth: c919 LEFT -- the page's Depth row does not read this row's `old` exactly once ({t.count(was)} match(es)); the page keeps its phrase for a ruling"); continue
        if dry: print(s, "depth: c919 would re-point the page's Depth row (dry)"); continue
        tmp = page + ".c919.%d.tmp" % _os.getpid()
        with open(tmp, "w", encoding="utf-8") as fh: fh.write(t.replace(was, want, 1))
        _os.chmod(tmp, _os.stat(page).st_mode & 0o7777); _os.replace(tmp, page)
        print(s, "depth: c919 the page's Depth row re-pointed")
try: _c919_sync_depth_rows()
except Exception as _e: print("c919: the Depth-row sync could not run (the registry write stands):", _e)
# --- end c919 -------------------------------------------------------------------------------------------------------------
if missing_wings: print("apply-corrections: wings not yet in the registry (file left unmarked):",sorted(missing_wings))
if stale: print(f"apply-corrections: {stale} row(s) left for a ruling (stale `old`, or a provenance record that could not be identified) — the file is NOT stamped .APPLIED; the window will re-read it"); sys.exit(1)
if missing_wings: sys.exit(2)
