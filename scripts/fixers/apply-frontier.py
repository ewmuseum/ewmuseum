# Apply a minting lane's frontier deltas: data/frontier-new-rows.json (append rows) and data/enrich-frontier-<x>.json (append notes to an existing row). Usage: apply-frontier.py <delta/data dir> [--dry]
# PROPOSED (L221, not applied): the full enrichment text always goes to the
# workshop log (the frontier log's <row-key>.md), verbatim, uncapped. The
# public `notes` field is touched only when the enrichment states a plain
# visitor-facing fact (no process marker in the note text) -- never the old
# "ENRICHED <date> (<label>):" framing, which is exactly the workshop
# narration the served-text rule bars from a field visitors' browsers fetch
# directly. This also removes the silent-loss bug: notes no longer needs the
# [:6000] cap to protect against runaway growth, because growth now goes to
# the log instead of accumulating in notes.
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import json,sys,os,subprocess,re,datetime
import hashlib as _c382_hl
def _c382_fp(n):  # hook c382 (lane TNMLOG, 2026-10-16, board card tnm-author-name): a frontier row's name never reaches a log
    # line (cycle logs are workshop files every lane reads; a rename that withholds a real name used to print it); log lines
    # cite it by privacy-lookup.py's fingerprint, sha1 of the stripped lower-cased name, first 8 hex. Rows carry no id field.
    return "fp:"+_c382_hl.sha1(str(n).strip().lower().encode("utf-8")).hexdigest()[:8]
def _c269_write(p, raw, obj, default_indent):
    """hook c269 (lane MERGE-EVIDENCE-WINDOW-A, 2026-10-10), c245's _c245_write for the window-A appliers: write a registry
    file only when its bytes change, in the file's OWN indent (memory registry-json-indent: promotions.json 2,
    collections.json and frontier.json 1), by an atomic rename. A window-A re-dump at indent 1 made merge_evidence refuse the
    same window's merged pairs ("refused-indent", merge-batch 2026-10-10 lines 122 and 172). True when written."""
    import os as _o, re as _r, json as _j
    m = _r.match(r"[\[{][ \t]*\n( +)\S", raw[:256])
    out = _j.dumps(obj, ensure_ascii=False, indent=len(m.group(1)) if m else default_indent) + "\n"
    if out == raw: return False
    tmp = "%s.c269.%d.tmp" % (p, _o.getpid())
    with open(tmp, "w", encoding="utf-8") as fh: fh.write(out)
    _o.chmod(tmp, _o.stat(p).st_mode & 0o7777); _o.replace(tmp, p); return True
sys.path.insert(0, f"{_TOOLS}")
from process_markers import PROCESS
D=sys.argv[1].rstrip("/"); dry="--dry" in sys.argv; M=f"{_ROOT}"
LOG_DIR=f"{_WORKSHOP}/frontier-log"
if not dry and _live_running("scripts/gate\\.sh", _ROOT): sys.exit("REFUSED: a gate is running")
P=f"{M}/data/frontier.json"; _c269_raw=open(P,encoding="utf-8").read(); fr=json.loads(_c269_raw); rows=fr["rows"]; by={r["name"]:r for r in rows}; added=[]; enriched=[]
p=f"{D}/frontier-new-rows.json"
if os.path.exists(p):
    _nr=json.load(open(p))  # 2026-10-01 (lane GATE-DETECTOR-FIX): the envelope {"rows": [...]} too, as the enrich branch below reads it (L394); wave-FW-HUB-H2-A/B/C crashed here every window since 189
    for r in (_nr["rows"] if isinstance(_nr, dict) and isinstance(_nr.get("rows"), list) else _nr):
        if r.get("name") in by: print("frontier row exists:",_c382_fp(r["name"])); continue
        r={k:v for k,v in r.items() if v is not None}   # 2026-10-01 D149: a null field reds the validator; absent is the right shape
        rows.append(r); added.append(r.get("name"))

def row_key(name):
    s=name.lower(); s=re.sub(r"[^a-z0-9]+","-",s).strip("-"); s=re.sub(r"-+","-",s)
    return (s or "row")[:80]

def log_append(name, label, text):
    # Verbatim, uncapped, workshop-side. Idempotent-friendly: always appends
    # a new dated section rather than rewriting the file, so a re-run of the
    # same delta directory (this script's own docstring says nothing about
    # dedup on notes today either) just adds a second identical section --
    # acceptable for a log, unlike the old behavior which could double up
    # inside the capped, served notes field.
    os.makedirs(LOG_DIR, exist_ok=True)
    path=f"{LOG_DIR}/{row_key(name)}.md"
    if not os.path.exists(path):
        with open(path,"w",encoding="utf-8") as f:
            f.write(f"# {name}\n\nFull enrichment history for this frontier row, verbatim. The public `notes` field on the row carries only visitor-facing facts; this file is the workshop record apply-frontier.py writes every enrichment to.\n\n")
    with open(path,"a",encoding="utf-8") as f:
        f.write(f"## {label}\n\n{text}\n\n")


# hook c217 (2026-10-09, lane FRONTIER-APPLIER): an enrich item may carry `status`, `held_as` and `url` alongside notes_replace
# or alone. held_as is a data/promotions.json wing id and goes only on a "held" row (the shape the held_as rows on file have);
# `url: null` removes a wrong address. Each field changes only when the row differs, so a re-run of the same wave is a
# no-op (no rewrite, no second log section); the frontier log notes each change once. An item that fails validation
# changes nothing on its row. (Before: a notes_replace item hit `continue` ahead of the setters, held_as had no setter and
# a url could not be cleared, so wave GCW-FRONTIER-FIX-1009 could correct only the notes.)
# hook c264 (2026-10-10, lane CORRECTIONS-1010-NIGHT): last_checked, last_activity, site_online and check_cadence are field
# keys too, type-checked in _set_fields (ISO date not after today; integer year 1970..this year; true/false; the validator's
# FRONTIER_CADENCE) and set only when the row differs in value and type. (Before: a notes_replace item's last_checked was
# dropped, and last_activity / site_online had no setter, so a row reopened as verified-alive kept a stale last_activity.)
# hook c668 (lane LIVECLOCK3, 2026-11-15): on these four keys, null means CLEAR THE FIELD, as it has meant on
# `url` since c217 and on `medium` / `kind` since c415. Before, c264's type check refused None ("has a bad value:
# None") and the whole entry was dropped with it, so a year that was never the row's own -- ewmuseum.com's
# last_activity 2026, printed by whoever holds the address now -- could be corrected to another year but never emptied.
# docs/SCHEMA.md's shape for a year nothing on the row dates is ABSENT, never null (its queue_year / queue_year_basis
# paragraph), which is the D149 line of 2026-10-01 above as well: "a null field reds the validator; absent is the right
# shape". A key the row does not carry is a no-op, as everywhere else in this setter.
_C264_KEYS=("last_checked","last_activity","site_online","check_cadence")
def _c264_ok(k, v):
    if k=="last_checked":
        if not (isinstance(v,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",v)): return False
        try: return datetime.date.fromisoformat(v)<=datetime.date.today()
        except ValueError: return False
    if k=="last_activity": return isinstance(v,int) and not isinstance(v,bool) and 1970<=v<=datetime.date.today().year
    if k=="site_online": return isinstance(v,bool)
    if k=="check_cadence": return v in ("weekly","monthly","quarterly")
    return False
# hook c415 (2026-10-19, lane FRONTKIND): `medium` and `kind` are field keys too. medium is one of the promotions media values
# (registry-validate.mjs MEDIUM_VALUES, the 2026-09-10 platform-only gavel); kind is one of frontier.json's own _kind_values
# (today "hub"); null removes the field (absent medium means web-era, absent kind means a promotion). Before: an item carrying
# either fell to the enrich branch, which set nothing and appended the item's JSON to the row's public notes.
_C415_KEYS=("medium","kind")
_C415_MEDIUM=("newsgroup","website","forum","bbs","fidonet","email","mail","online-service","chat","wiki","virtual-world","video","audio","social-media","game","in-person","other","unknown")
def _c415_ok(k, v):
    if k=="medium": return isinstance(v,str) and v in _C415_MEDIUM
    if k=="kind": return isinstance(v,str) and v in (fr.get("_kind_values") or ["hub"])
    return False
_FIELD_KEYS=("status","held_as","url","new_name")+_C264_KEYS+_C415_KEYS; _TARGET_KEYS=("target_row","target","name"); _WING_IDS=None
_WING_NAMES=None; _REN={"renamed":0,"already":0,"refused":0}  # hook c324 (lane FRONTIER-NAME-TAGS-1012): new_name renames a row; the counts are printed in the summary
def _fields_only(e):
    ks=[k for k in e if k not in _TARGET_KEYS]
    return bool(ks) and all(k in _FIELD_KEYS or k=="notes_replace" for k in ks) and any(k in e for k in _FIELD_KEYS)
def _wing_ids():
    global _WING_IDS
    if _WING_IDS is None:
        _p=json.load(open(f"{M}/data/promotions.json",encoding="utf-8")); _ps=_p if isinstance(_p,list) else (_p.get("promotions") or [])
        _WING_IDS={x.get("id") for x in _ps if isinstance(x,dict) and x.get("id")}
    return _WING_IDS
def _wing_names():  # hook c324: the promotions.json wing names (lower case), the other half of the rename-collision test
    global _WING_NAMES
    if _WING_NAMES is None:
        _p=json.load(open(f"{M}/data/promotions.json",encoding="utf-8")); _ps=_p if isinstance(_p,list) else (_p.get("promotions") or [])
        _WING_NAMES={str(x.get("name") or "").lower() for x in _ps if isinstance(x,dict) and x.get("name")}
    return _WING_NAMES
def _rn_refuse(tgt, why):  # hook c324: a refused rename prints one line, is counted, and changes nothing
    _REN["refused"]+=1; print("frontier field set refused:",_c382_fp(tgt),"| rename:",why); return False
def _rename_landed(tgt, e):  # hook c324: True only when the new name's log records THIS rename ("Was: <old>."), so a stale old name whose new name belongs to another row is refused, not swallowed
    nn=" ".join(e["new_name"].split()) if isinstance(e.get("new_name"),str) else ""
    if not nn or nn not in by: return False
    try: return f"Was: {tgt}." in open(f"{LOG_DIR}/{row_key(nn)}.md",encoding="utf-8").read()
    except OSError: return False
def _set_fields(row, e, tgt):
    new={}
    if e.get("notes_replace"):
        nt=str(e["notes_replace"]).strip()
        if nt!=(row.get("notes") or ""): new["notes"]=nt
    if e.get("status") not in (None,""):
        st=str(e["status"]).strip()
        if st not in (fr.get("_status_values") or []): print("frontier field set refused:",_c382_fp(tgt),"| unknown status",repr(st)); return False
        if st!=row.get("status"): new["status"]=st
    if "held_as" in e:
        ha=e["held_as"].strip() if isinstance(e["held_as"],str) else ""
        if not ha or ha not in _wing_ids(): print("frontier field set refused:",_c382_fp(tgt),"| held_as is not a wing id:",repr(e["held_as"])); return False
        if ha!=row.get("held_as"): new["held_as"]=ha
    if "url" in e:
        u=e["url"]
        if u is None:
            if "url" in row: new["url"]=None
        elif isinstance(u,str) and u.strip():
            if u.strip()!=row.get("url"): new["url"]=u.strip()
        else: print("frontier field set refused:",_c382_fp(tgt),"| url must be an address or null:",repr(u)); return False
    if "new_name" in e:  # hook c324: the row's own name. Guarded by the old name (the entry's target must be this row's name now, exactly) and by `old` (the notes the entry was built on, when it carries them); refused when empty, when another frontier row or a wing already has the name (case-insensitive); a row that already reads so changes nothing; the rename itself never touches queue_year, status or notes
        nn=" ".join(e["new_name"].split()) if isinstance(e["new_name"],str) else ""
        xk=[k for k in e if k not in _TARGET_KEYS and k not in _FIELD_KEYS and k not in ("notes_replace","old")]
        if xk: return _rn_refuse(tgt,"a rename carries only target, new_name, notes_replace, old and the field setters; also found "+repr(xk))
        if not nn: return _rn_refuse(tgt,"new_name must be a non-empty name: "+_c382_fp(e["new_name"]))
        if row.get("name")!=tgt: return _rn_refuse(tgt,"the row is named "+_c382_fp(row.get("name"))+", not "+_c382_fp(tgt)+" (the old name is not on file)")
        if e.get("old") is not None and str(e["old"]).strip()!=str(row.get("notes") or "").strip(): return _rn_refuse(tgt,"`old` is not the row's notes on file (stale premise)")
        if nn!=row.get("name"):
            if any(r2 is not row and str(r2.get("name") or "").lower()==nn.lower() for r2 in rows): return _rn_refuse(tgt,"new_name is another frontier row's name: "+_c382_fp(nn))
            if nn.lower() in _wing_names(): return _rn_refuse(tgt,"new_name is a wing's name: "+_c382_fp(nn))
            new["name"]=nn
    for k in _C264_KEYS:  # hook c264; hook c668: null clears the field
        if k not in e: continue
        v=e[k]
        if v is None:   # hook c668: "no year of its own" -- the field goes, it is never written null (SCHEMA: absent, never null)
            if k in row: new[k]=None
            continue
        if not _c264_ok(k,v): print("frontier field set refused:",_c382_fp(tgt),"|",k,"has a bad value:",repr(v)); return False
        if not (k in row and type(row[k]) is type(v) and row[k]==v): new[k]=v
    for k in _C415_KEYS:  # hook c415: validated first; one refusal changes nothing on the row; a value the row already has is a no-op
        if k not in e: continue
        v=e[k]
        if v is None:
            if k in row: new[k]=None
            continue
        if not _c415_ok(k,v): print("frontier field set refused:",_c382_fp(tgt),"|",k,"has a bad value:",repr(v)); return False
        if row.get(k)!=v: new[k]=v
    if new.get("held_as",row.get("held_as")) and new.get("status",row.get("status"))!="held":
        print("frontier field set refused:",_c382_fp(tgt),"| held_as needs status held, the row would read",repr(new.get("status",row.get("status")))); return False
    if not new: return False
    today=datetime.date.today().isoformat()
    if "notes" in new:
        log_append(tgt, f"NOTES REPLACED {today} (previous text)", str(row.get("notes") or "")); row["notes"]=new.pop("notes")
    if new:
        log_append(tgt, f"FIELDS SET {today}", "\n".join(f"- {k}: {row.get(k) if row.get(k) not in (None,'') else '(none)'} -> {v if v is not None else '(cleared)'}" for k,v in new.items()))
        old_nm=row.get("name")
        for k,v in new.items():
            if v is None: row.pop(k,None)
            else: row[k]=v
        if "name" in new:  # hook c324: the lookup table follows the row; the new name's log says where the old history is (and is what makes a re-run a no-op)
            by.pop(old_nm,None); by[new["name"]]=row; _REN["renamed"]+=1
            log_append(new["name"], f"NAME CHANGED {today}", f"Was: {old_nm}. Earlier history of this row is in the log named for the old name.")
    return True

# hook c472 (lane FRONTAPPLY, 2026-10-23, board card frontier-gewa-split): `community_presence_correct` removes or narrows a
# row's community_presence entries. Before, an applier could only append one (community_presence_add), so evidence that
# belongs to another fed (the GEWA row's rspwf 1996-2002 entry, which is the 1996-98 gewa wing's) could not leave the row.
# Item shape: {"target": <the row's exact name>, "community_presence_correct": [{"old": <the entry on file, whole>, "new":
# <the entry that replaces it, or null to remove it>}, ...]} and no other key. Each `old` must equal exactly one entry on
# file, every key and value (a drifted or duplicated entry is refused: re-take it from the live row); every op is checked
# before any change and one refusal changes nothing on the row. The frontier log records each op ("- was: <old>" then
# "  now: <new or (removed)>"); an op whose `old` is gone, whose log records it and whose `new` is on file (or null) is a
# no-op, so a re-run of the same wave lands nothing. notes, evidence_count and every other field stay; an emptied list
# drops the key (absent is the shape most rows have).
_CPC={"corrected":0,"already":0,"refused":0}
def _c472_canon(x): return json.dumps(x, ensure_ascii=False, sort_keys=True)
def _c472_refuse(tgt, why):  # hook c472: one line, counted; the row is left as it was
    _CPC["refused"]+=1; print("frontier community_presence correction refused:",_c382_fp(tgt),"|",why); return False
def _c472_entry(x): return isinstance(x,dict) and isinstance(x.get("hub"),str) and bool(x["hub"].strip())
def _c472_cp_correct(row, e, tgt):
    xk=[k for k in e if k not in _TARGET_KEYS and k!="community_presence_correct"]
    if xk: return _c472_refuse(tgt,"the item carries only a target and community_presence_correct; also found "+repr(xk))
    if row.get("name")!=tgt: return _c472_refuse(tgt,"the target must be the row's exact name (this row was found by prefix)")
    ops=e["community_presence_correct"]
    if isinstance(ops,dict): ops=[ops]
    if not isinstance(ops,list) or not ops: return _c472_refuse(tgt,"community_presence_correct must be a non-empty list of {old, new}")
    cp=list(row.get("community_presence") or [])
    try: log=open(f"{LOG_DIR}/{row_key(tgt)}.md",encoding="utf-8").read()
    except OSError: log=""
    done=[]; already=0
    for i,op in enumerate(ops):
        if not (isinstance(op,dict) and set(op)=={"old","new"}): return _c472_refuse(tgt,f"op {i}: needs exactly the keys old and new")
        old,new=op["old"],op["new"]
        if not _c472_entry(old): return _c472_refuse(tgt,f"op {i}: old must be a whole entry with a hub")
        if new is not None and not _c472_entry(new): return _c472_refuse(tgt,f"op {i}: new must be an entry with a hub, or null to remove")
        if new==old: return _c472_refuse(tgt,f"op {i}: new equals old")
        rec=f"- was: {_c472_canon(old)}\n  now: {_c472_canon(new) if new is not None else '(removed)'}"
        n=sum(1 for x in cp if x==old)
        if n==1:
            if new is not None and new in cp: return _c472_refuse(tgt,f"op {i}: new is already on file as another entry")
            j=next(k for k,x in enumerate(cp) if x==old)
            if new is None: cp.pop(j)
            else: cp[j]=new
            done.append(rec)
        elif n>1: return _c472_refuse(tgt,f"op {i}: old matches {n} entries on file, not one")
        elif rec in log and (new is None or new in cp): already+=1
        else: return _c472_refuse(tgt,f"op {i}: old is not on file and the log records no such correction (drift: re-take old from the live row)")
    _CPC["already"]+=already
    if not done: return False
    log_append(tgt, f"COMMUNITY PRESENCE CORRECTED {datetime.date.today().isoformat()}", "\n".join(done))
    if cp: row["community_presence"]=cp
    else: row.pop("community_presence",None)
    _CPC["corrected"]+=len(done); return True

# hook c558 (lane FRONTTAGS5, 2026-11-02; board card frontier-name-tags): `aka_correct` replaces a row's aka list whole, old
# asserted. Before, no applier set a frontier aka (an item carrying one fell to the enrich branch, which set nothing and logged
# or appended the item's JSON), so an importer tag left in an aka (rows[2967] "(living, 2026)") could not leave the row.
# Item shape: {"target": <the row's exact name>, "aka_correct": {"old": <the aka list on file, [] when the row has none>,
# "new": <the list that replaces it, [] to drop the field>}} and no other key. Both lists hold non-empty, trimmed strings;
# new has no duplicates and no entry equal to the row's own name (case-insensitive). Refused (one line, counted, the row
# left): a drifted old, an unchanged list, a non-list, any other key. The frontier log records the op ("- was:" / "  now:");
# an op whose old is gone, whose log records it and whose new is on file is a no-op. No other field changes; the summary
# line is printed only when an aka_correct item was read, so a run without one prints exactly what it printed before.
_AKC={"corrected":0,"already":0,"refused":0}
def _c558_refuse(tgt, why):  # hook c558: one line, counted; the row is left as it was
    _AKC["refused"]+=1; print("frontier aka correction refused:",_c382_fp(tgt),"|",why); return False
def _c558_list(x): return isinstance(x,list) and all(isinstance(a,str) and a.strip() and a==a.strip() for a in x)
def _c558_aka_correct(row, e, tgt):  # hook c558
    xk=[k for k in e if k not in _TARGET_KEYS and k!="aka_correct"]
    if xk: return _c558_refuse(tgt,"the item carries only a target and aka_correct; also found "+repr(xk))
    if row.get("name")!=tgt: return _c558_refuse(tgt,"the target must be the row's exact name (this row was found by prefix)")
    op=e["aka_correct"]
    if not (isinstance(op,dict) and set(op)=={"old","new"}): return _c558_refuse(tgt,"aka_correct needs exactly the keys old and new")
    old,new=op["old"],op["new"]
    if not _c558_list(old): return _c558_refuse(tgt,"old must be a list of non-empty, trimmed strings (the aka on file; [] when the row has none)")
    if not _c558_list(new): return _c558_refuse(tgt,"new must be a list of non-empty, trimmed strings ([] drops the field)")
    if len({a.lower() for a in new})!=len(new): return _c558_refuse(tgt,"new repeats an entry")
    if any(a.lower()==str(row.get("name") or "").lower() for a in new): return _c558_refuse(tgt,"new carries the row's own name (an aka records a label the name does not)")
    if new==old: return _c558_refuse(tgt,"new equals old")
    cur=row["aka"] if "aka" in row else []
    rec=f"- was: {_c472_canon(old)}\n  now: {_c472_canon(new)}"
    if cur!=old:
        try: log=open(f"{LOG_DIR}/{row_key(tgt)}.md",encoding="utf-8").read()
        except OSError: log=""
        if cur==new and rec in log: _AKC["already"]+=1; return False
        return _c558_refuse(tgt,"old is not the aka on file and the log records no such correction (drift: re-take old from the live row)")
    log_append(tgt, f"AKA CORRECTED {datetime.date.today().isoformat()}", rec)
    if new: row["aka"]=list(new)
    else: row.pop("aka",None)
    _AKC["corrected"]+=1; return True

for fn in sorted(os.listdir(D)):
    if (fn.startswith("enrich-frontier-") and fn.endswith(".json")) or fn == "frontier-corrections.json":  # 2026-09-26: frontier-corrections.json had no applier
        loaded=json.load(open(f"{D}/{fn}")); items=loaded if isinstance(loaded,list) else (loaded.get("rows") or loaded.get("enrichments") or loaded.get("corrections") or [loaded])  # L394 (2026-09-06): envelope files {"rows": [...]}
        for e in items:
          raw=str(e.get("target_row") or e.get("target") or e.get("name") or "")
          m=re.search(r'name="([^"]+)"',raw); tgt=m.group(1) if m else raw.strip(); row=by.get(tgt)
          if not row and tgt and "new_name" not in e: row=next((r for r in rows if r["name"].startswith(tgt+" ") or r["name"]==tgt),None)  # hook c324: a rename is found by its exact old name only
          if not row and "new_name" in e and _rename_landed(tgt,e): _REN["already"]+=1; continue  # hook c324: landed on an earlier run
          if not row and "new_name" in e: _rn_refuse(tgt,"no frontier row is named so, and no log records it renamed to "+_c382_fp(e["new_name"])); continue  # hook c324
          if not row: print("frontier target not found:",_c382_fp(tgt),"keys:",list(e.keys())[:6]); continue
          if "community_presence_correct" in e:  # hook c472: remove/narrow a community_presence entry (old/new); never the enrich branch
              if _c472_cp_correct(row, e, tgt): enriched.append(tgt)
              continue
          if "aka_correct" in e:  # hook c558: replace the row's aka list whole (old asserted); never the enrich branch
              if _c558_aka_correct(row, e, tgt): enriched.append(tgt)
              continue
          if e.get("notes_replace") or "new_name" in e or _fields_only(e):  # hook c324: an entry with new_name never reaches the enrich branch (which would append its JSON to the public notes)  # L339 (2026-09-06): a QA lane's full rewrite of a row's notes; the old text goes to the workshop log. hook c217: status/held_as/url ride with it or alone, each set only when the row differs
              if _set_fields(row, e, tgt): enriched.append(tgt)
              continue
          note=e.get("notes_append") or e.get("notes_addition") or e.get("note") or e.get("summary") or json.dumps({k:v for k,v in e.items() if k not in ("target_row","target","name")},ensure_ascii=False)[:800]
          today=datetime.date.today().isoformat()
          label=f"ENRICHED {today} (1997 census accession)"
          # ALWAYS log the full text, verbatim, workshop-side -- fixes the
          # cap silently dropping evidence (NCCW/WOW/IWF-WOW/GIWF-twin/WIWF
          # all hit the old [:6000] cap on notes; see wave-C90-L221/digest.md).
          log_append(tgt, label, str(note))
          # Touch PUBLIC notes ONLY for a plain visitor-facing fact -- never
          # the "ENRICHED <date> (<label>):" framing, and never when the note
          # text itself still carries a process marker (lane/wave-/COORDINATOR/
          # ledger/accession/census/msg_id/"distinct from"/etc -- the served-
          # text rule's own list, the workshop tools'
          # process_markers.py). A note that's ALL process narration (a
          # do-not-merge identity check, a citation-only correction) adds
          # nothing to what a visitor is told, so it earns no notes edit at
          # all -- the log is where it belongs, in full.
          if not PROCESS.search(note):
              sep=" | " if row.get("notes") else ""
              row["notes"]=((row.get("notes") or "")+sep+str(note).strip())
          if isinstance(e.get("memorial_linked"), bool): row["memorial_linked"] = e["memorial_linked"]  # 2026-09-26
          if isinstance(e.get("memorial"), str) and e["memorial"].strip(): row["memorial"] = e["memorial"].strip()  # 2026-10-06 (hook c92): the memorial id (a data/memorials.json id) rides with memorial_linked; it was dropped before
          for k in ("status","url","founded_year","country","language","first_seen_in","last_checked","observed_year","check_cadence"):  # 2026-09-26: + last_checked/observed_year/check_cadence  # L394 (2026-09-06): first_seen_in rewrites  # L349 (2026-09-06): country/language setters
              if e.get(k) not in (None,""): row[k]=e[k]
          if "held_as" in e or ("url" in e and e["url"] is None): _set_fields(row, {k:e[k] for k in ("status","held_as","url") if k in e}, tgt)  # hook c217
          if "last_activity" in e or "site_online" in e: _set_fields(row, {k:e[k] for k in ("last_activity","site_online") if k in e}, tgt)  # hook c264
          if "medium" in e or "kind" in e: _set_fields(row, {k:e[k] for k in _C415_KEYS if k in e}, tgt)  # hook c415
          if e.get("language_remove"): row.pop("language",None)  # L349: drop a language tag that has no country evidence
          cp=e.get("community_presence_add")
          if cp: row["community_presence"]=(row.get("community_presence") or [])+([cp] if not isinstance(cp,list) else cp)
          row["evidence_count"]=(row.get("evidence_count") or 0)+1
          enriched.append(tgt)
if not dry and (added or enriched): _c269_write(P,_c269_raw,fr,1)   # hook c269: the file's own indent (was a fixed indent), and only when the content changed
if any(_AKC.values()): print("frontier aka: corrected",_AKC["corrected"],"| already (no-op):",_AKC["already"],"| refused:",_AKC["refused"])  # hook c558
print("frontier community_presence: corrected",_CPC["corrected"],"| already (no-op):",_CPC["already"],"| refused:",_CPC["refused"])  # hook c472
print("frontier renames: renamed",_REN["renamed"],"| already renamed (no-op):",_REN["already"],"| refused:",_REN["refused"])  # hook c324
print("frontier rows added:",len(added),[_c382_fp(n) for n in added],"| enriched:",len(enriched),[_c382_fp(n) for n in enriched],"| dry:",dry)  # hook c382: counts and fingerprints, never names
