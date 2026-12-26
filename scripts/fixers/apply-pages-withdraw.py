#!/usr/bin/env python3
"""apply-pages-withdraw.py <wave-dir> [--check] — withdraw served pages from the live site (hook c248, 2026-10-10).

THE OCCASION. The Janitor, 2026-10-10 (GAVELS, the IWA is living): "At the very least we could fix the dates and only serve
the comments to about it". A living promotion is never served (CURATION v75, v100); a wing whose promotion is found to be
alive keeps only the community's commentary about it. The house had no standing way for a WAVE to take a served page down:
the 2026-09-03 withdrawals (and BIOFILL's, 2026-10-02) ran the coordinator's own withdraw-pages.py on the live tree.

THE FILE. delta/data/pages-withdraw.json: [{page, wing, msg_id, reason}]
  page    "/promotions/<wing>/(archive|rp|news)/<file>.html", a page that is served now;
  wing    the wing that page belongs to (the path's own wing, and a promotions.json row);
  msg_id  a source identifier its documents.json row carries (sources[].msg_id, or .url/.identifier/.captured_at): the
          guard that the page withdrawn is the document the wave read, not a later page that took its name. A row none
          of whose sources carries any of those (only {"kind": "direct"}, hook c375; or only another kind, such as
          {"kind": "wayback"} or {"kind": "newsgroup", "newsgroup": ...}, hook c409) is named by the page's own bytes
          instead: msg_id "sha256:<64 lowercase hex>", equal to the sha256 of the served file at check and apply time;
  reason  why, in plain words (workshop record; never served).
  forward_to  OPTIONAL (hook c628, 2026-11-11; GAVELS 913 FORWARDS FOLLOW THE CLEANUP): the survivor's page path
          ("/promotions/<wing>/archive/<file>.html"), a page of the tree that no wave withdraws. A duplicate gone (its
          twin already serves) forwards there: scripts/fixers/forward-moved-pages.py writes the 301 once the page is
          gone. Refused here: a malformed path, the page itself, a page this file or another wave withdraws, a page
          not in the tree; and a page this file withdraws that another wave's forward_to names.

WHAT IT DOES, for each row, all or nothing:
  1. copies the page to the workshop's collect-never-serve/<wing>/ (a different file already there under that name is
     never overwritten: the copy takes a dated name beside it), reads the copy back byte for byte;
  2. removes the page from the museum tree (the chain's `git add -A` stages the removal; r2-sync prunes it);
  3. drops the page's documents.json row (the file's own indent; written once, through a temporary file).
  The wing's holdings pages are rebuilt from the directory by the gate's cross-reference build, so nothing else is edited.

WHAT IT REFUSES (nothing written; --check prints each as "PROBLEM: ..." and exits 1):
  - a malformed row, a page outside promotions/<wing>/(archive|rp|news)/, a wing with no promotions.json row;
  - a served page with no documents.json row, or whose row carries no source matching msg_id (a row with no identifier:
    whose bytes do not hash to its "sha256:" msg_id, or a malformed "sha256:" msg_id);
  - a page that is not served and was not withdrawn by this applier (no workshop copy, or its documents row remains);
  - a shard record of the wing (shows `page`, rps `served_url`, or any record naming the page) still citing the page,
    unless the same wave retires that record in delta/data/<kind>-retire.json (apply-shard-paths runs first in A3);
  - a page-corrections.json row of the same wave aimed at a page it also withdraws.
  A page already withdrawn (absent, its workshop copy present, no documents row) is "done" and skipped: idempotent.
HOLDINGS PAGES (hook c576, lane D825W5, 2026-11-03 by date; GAVELS D825, "withdrawn the house way (D773/D775)"). A wave that
  empties a wing (every served document withdrawn) may also name the wing's own holdings register,
  /promotions/<wing>/holdings.html and every /promotions/<wing>/holdings-*.html part, with msg_id "holdings:<wing>" (a
  holdings page has no documents.json row). cross-reference.mjs rebuilds a register only while the wing serves a document
  (or a joint-wing show), so an emptied wing's holdings pages would stay on disk linking the withdrawn pages and be linked
  from nowhere (gate 713); hook c532 moved hcw-2010's to collect-never-serve/hcw-2010/ by hand, and this is that act done
  by the wave. Refused: a holdings row for a wing this file leaves with a served document or a joint-wing show; a wing
  whose holdings pages are not all named; any other msg_id; a holdings page that carries a documents.json row. Copied to
  collect-never-serve/<wing>/ and removed like any other page; documents.json is not touched for them.
Env: MUSEUM_ROOT (default: the museum this script sits in), WORKSHOP_ROOT (default: <museum>/../archive).
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
import json, os, re, sys, shutil, filecmp, datetime
import hashlib  # hook c375

PAGE_RE = re.compile(r"^/promotions/([a-z0-9][a-z0-9-]*)/(archive|rp|news)/([A-Za-z0-9][A-Za-z0-9._-]*\.html)$")
KINDS = ("awards", "characters", "reigns", "rps", "shows", "titles", "units")
SHA_RE = re.compile(r"sha256:[0-9a-f]{64}")  # hook c375: a direct-only row's msg_id (re.fullmatch)
HOLD_RE = re.compile(r"^/promotions/([a-z0-9][a-z0-9-]*)/(holdings(?:-[a-z0-9-]+)?\.html)$")  # hook c576: an emptied wing's register


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check = "--check" in sys.argv[1:]
    if len(args) != 1: sys.exit("usage: apply-pages-withdraw.py <wave-dir> [--check]")
    W = args[0].rstrip("/"); F = f"{W}/delta/data/pages-withdraw.json"
    if not os.path.isfile(F): sys.exit(f"REFUSED: {F} not found")
    if not check and _live_running("scripts/gate\\.sh", _ROOT): sys.exit("REFUSED: a gate is running")
    M = _ROOT; probs = []
    try:
        rows = json.load(open(F, encoding="utf-8"))
    except Exception as e:
        print(f"PROBLEM: pages-withdraw.json does not parse ({e})"); print("PAGES-WITHDRAW 0 row(s): unreadable"); sys.exit(1)
    if not isinstance(rows, list) or not rows: probs.append("pages-withdraw.json must be a non-empty list of {page, wing, msg_id, reason}")
    rows = rows if isinstance(rows, list) else []
    promos = {p.get("id") for p in json.load(open(f"{M}/data/promotions.json", encoding="utf-8"))["promotions"] if isinstance(p, dict)}
    DP = f"{M}/data/documents.json"; DRAW = open(DP, encoding="utf-8").read(); DJ = json.loads(DRAW)
    docs_by_page = {}
    for r in DJ["documents"]:
        if isinstance(r, dict): docs_by_page.setdefault(r.get("page"), []).append(r)
    retired = set()
    for k in KINDS:
        rf = f"{W}/delta/data/{k}-retire.json"
        if os.path.isfile(rf):
            try: retired |= {(k, x.get("id")) for x in json.load(open(rf, encoding="utf-8")) if isinstance(x, dict)}
            except Exception: probs.append(f"delta/data/{k}-retire.json does not parse")
    pc_pages = set()
    pcf = f"{W}/delta/data/page-corrections.json"
    if os.path.isfile(pcf):
        try: pc_pages = {"/" + str(x.get("page", "")).lstrip("/") for x in json.load(open(pcf, encoding="utf-8")) if isinstance(x, dict)}
        except Exception: probs.append("delta/data/page-corrections.json does not parse")
    todo, done, seen = [], [], set()
    c628_fwd = []  # hook c628: (row, forward_to) of the rows that carry the optional forward_to; judged below
    hold_todo, hold_done = [], []  # hook c576: holdings pages, judged after every document row
    for i, r in enumerate(rows):
        tag = f"row {i}"
        if isinstance(r, dict) and "forward_to" in r: c628_fwd.append((r, r.pop("forward_to")))  # hook c628: optional
        if not isinstance(r, dict) or set(r) - {"page", "wing", "msg_id", "reason"} or not all(isinstance(r.get(k), str) and r.get(k).strip() for k in ("page", "wing", "msg_id", "reason")):
            probs.append(f"{tag}: needs exactly {{page, wing, msg_id, reason}}, each a non-empty string"); continue
        page = r["page"]; tag = page; m = PAGE_RE.match(page)
        hm = HOLD_RE.match(page)  # hook c576: a wing's holdings page (msg_id "holdings:<wing>"; no documents row)
        if hm and not m:
            if hm.group(1) != r["wing"]: probs.append(f"{tag}: the path's wing is {hm.group(1)}, the row says {r['wing']}"); continue
            if r["wing"] not in promos: probs.append(f"{tag}: no promotions.json row {r['wing']}"); continue
            if page in seen: probs.append(f"{tag}: named twice"); continue
            seen.add(page)
            if page in pc_pages: probs.append(f"{tag}: the same wave also corrects this page (page-corrections.json); a withdrawn page takes no correction")
            if r["msg_id"] != "holdings:" + r["wing"]:
                probs.append(f"{tag}: a holdings page is named by msg_id 'holdings:{r['wing']}' (it has no documents.json row; hook c576), not {r['msg_id'][:80]!r}"); continue
            if docs_by_page.get(page): probs.append(f"{tag}: a holdings page with a documents.json row (hook c576 takes only the gate's register)"); continue
            live = os.path.join(M, page.lstrip("/")); keep = os.path.join(_WORKSHOP, "collect-never-serve", r["wing"], hm.group(2))
            if os.path.lexists(live):
                if os.path.islink(live) or not os.path.isfile(live): probs.append(f"{tag}: not a regular file"); continue
                hold_todo.append((r, live, keep))
            elif os.path.isfile(keep): hold_done.append(page)
            else: probs.append(f"{tag}: not served and no workshop copy at collect-never-serve/{r['wing']}/{hm.group(2)}: not withdrawn by this applier")
            continue
        if not m: probs.append(f"{tag}: not a /promotions/<wing>/(archive|rp|news)/<file>.html page"); continue
        if m.group(1) != r["wing"]: probs.append(f"{tag}: the path's wing is {m.group(1)}, the row says {r['wing']}"); continue
        if r["wing"] not in promos: probs.append(f"{tag}: no promotions.json row {r['wing']}"); continue
        if page in seen: probs.append(f"{tag}: named twice"); continue
        seen.add(page)
        if page in pc_pages: probs.append(f"{tag}: the same wave also corrects this page (page-corrections.json); a withdrawn page takes no correction")
        live = os.path.join(M, page.lstrip("/")); keep = os.path.join(_WORKSHOP, "collect-never-serve", r["wing"], m.group(3))
        drows = docs_by_page.get(page, [])
        if os.path.lexists(live):
            if os.path.islink(live) or not os.path.isfile(live): probs.append(f"{tag}: not a regular file"); continue
            if len(drows) != 1: probs.append(f"{tag}: served, with {len(drows)} documents.json row(s) (exactly one expected)"); continue
            ids = set()
            for s in drows[0].get("sources") or []:
                if isinstance(s, dict): ids |= {str(s.get(k)) for k in ("msg_id", "url", "identifier", "captured_at") if s.get(k)}  # hook c290: a Wayback-only source matches by its capture date
            # hook c375: a row whose sources are ONLY {"kind": "direct"} carries no identifier at all; its page is named by its
            # own bytes, msg_id "sha256:<64 lowercase hex>" equal to the served file's sha256 now. Any other msg_id on such a
            # row, and every other row, takes the unchanged path below.
            _srcs = drows[0].get("sources")
            # hook c409: widened from ONLY {"kind": "direct"} to any row none of whose sources (each a dict) carries an
            # identifier (only {"kind": "wayback"}, a bare newsgroup name, ...): the same sha256 test names its page.
            if isinstance(_srcs, list) and _srcs and all(isinstance(s, dict) for s in _srcs) and not ids and r["msg_id"].startswith("sha256:"):
                if not SHA_RE.fullmatch(r["msg_id"]):
                    probs.append(f"{tag}: msg_id {r['msg_id'][:80]!r} is not sha256:<64 lowercase hex> (a direct-only row is named by its page's sha256)"); continue
                with open(live, "rb") as _fh: _h = hashlib.sha256(_fh.read()).hexdigest()
                if r["msg_id"] != "sha256:" + _h:
                    probs.append(f"{tag}: its documents.json row carries no source identifier (hook c409) and the page's bytes do not hash to {r['msg_id']} (is this still the document the wave read?)"); continue
                todo.append((r, live, keep)); continue
            if r["msg_id"] not in ids and not any(r["msg_id"] in x for x in ids):
                probs.append(f"{tag}: its documents.json row carries no source {r['msg_id']} (is this still the document the wave read?)"); continue
            todo.append((r, live, keep))
        else:
            if drows: probs.append(f"{tag}: not served, but its documents.json row remains (withdrawn by hand? judge it before re-running)"); continue
            if not os.path.isfile(keep): probs.append(f"{tag}: not served and no workshop copy at collect-never-serve/{r['wing']}/{m.group(3)}: not withdrawn by this applier"); continue
            done.append(page)
    # hook c576: a wing's holdings pages go only with its last served document (and no joint-wing show), all of them together
    if hold_todo:
        import glob as _c576_glob
        _c576_docs = {r["page"] for r, _, _ in todo} | set(done)
        _c576_named = {r["page"] for r, _, _ in hold_todo} | set(hold_done)
        _c576_joint = None
        for wing in sorted({HOLD_RE.match(r["page"]).group(1) for r, _, _ in hold_todo}):
            base = os.path.join(M, "promotions", wing)
            left = [f"/promotions/{wing}/{sub}/{n}" for sub in ("archive", "rp", "news") if os.path.isdir(os.path.join(base, sub))
                    for n in sorted(os.listdir(os.path.join(base, sub))) if n.endswith(".html")]
            left = [p for p in left if p not in _c576_docs]
            if _c576_joint is None:
                _c576_joint = []
                for sf in sorted(_c576_glob.glob(os.path.join(M, "data", "shards", "*", "shows.json"))):
                    try: st = open(sf, encoding="utf-8").read()
                    except OSError: continue
                    if '"also_promotions"' in st: _c576_joint += [s for s in json.loads(st) if isinstance(s, dict) and s.get("also_promotions")]
            joint = [s for s in _c576_joint if wing in (s.get("also_promotions") or []) and s.get("promotion") != wing
                     and s.get("collected") is not False and s.get("page") and ("shows", s.get("id")) not in retired
                     and "/" + str(s.get("page")).lstrip("/") not in _c576_docs]
            if left or joint:
                probs.append(f"/promotions/{wing}/holdings*.html: the wing keeps {len(left)} served document(s)" + (f" and {len(joint)} joint-wing show(s)" if joint else "")
                             + " once this file lands; the gate rebuilds its holdings pages, which are withdrawn only with a wing left with none (hook c576)")
            on_disk = {f"/promotions/{wing}/{n}" for n in os.listdir(base) if HOLD_RE.match(f"/promotions/{wing}/{n}")}
            if on_disk - _c576_named:
                probs.append(f"/promotions/{wing}/: holdings page(s) {sorted(on_disk - _c576_named)[:3]} not named in this file; a wing's holdings pages are withdrawn together (hook c576)")
    # shard records still citing a page this file withdraws (any string value equal to the page path)
    wp = {r["page"] for r, _, _ in todo} | set(done)
    def cites(o):
        if isinstance(o, str): return o.split("#")[0] in wp
        if isinstance(o, dict): return any(cites(v) for v in o.values())
        if isinstance(o, list): return any(cites(v) for v in o)
        return False
    for wing in sorted({PAGE_RE.match(p).group(1) for p in wp}):
        for k in KINDS:
            sp = f"{M}/data/shards/{wing}/{k}.json"
            if not os.path.isfile(sp): continue
            for rec in json.load(open(sp, encoding="utf-8")):
                if isinstance(rec, dict) and cites(rec) and (k, rec.get("id")) not in retired:
                    probs.append(f"data/shards/{wing}/{k}.json {rec.get('id')}: still cites a withdrawn page; retire it in the same wave ({k}-retire.json) or re-point it first")
    # ---- c628 (hook c628, lane C628HOOK1, 2026-11-11; GAVELS 913): forward_to, judged against this file, the other
    # waves' pages-withdraw.json files (same folder) and the tree; and no page this file withdraws is another's target.
    _c628_to = re.compile(r"^/(?:[A-Za-z0-9][A-Za-z0-9._-]*/)*[A-Za-z0-9][A-Za-z0-9._-]*\.html$")
    _c628_mine = {str(x.get("page")) for x in rows if isinstance(x, dict)}
    _c628_wd, _c628_tg = set(), set()
    _c628_root = os.path.dirname(os.path.abspath(W))
    for _c628_n in (sorted(os.listdir(_c628_root)) if os.path.isdir(_c628_root) else []):
        _c628_f = os.path.join(_c628_root, _c628_n, "delta", "data", "pages-withdraw.json")
        if not _c628_n.startswith("wave-") or os.path.join(_c628_root, _c628_n) == os.path.abspath(W) or not os.path.isfile(_c628_f): continue
        try: _c628_rr = json.load(open(_c628_f, encoding="utf-8"))
        except Exception: continue
        for _c628_x in (_c628_rr if isinstance(_c628_rr, list) else []):
            if isinstance(_c628_x, dict):
                _c628_wd.add(str(_c628_x.get("page")))
                if isinstance(_c628_x.get("forward_to"), str): _c628_tg.add(_c628_x["forward_to"])
    for _c628_r, _c628_t in c628_fwd:
        _c628_g = str(_c628_r.get("page"))
        if not isinstance(_c628_t, str) or not _c628_to.match(_c628_t): probs.append(f"{_c628_g}: forward_to must be a /<path>.html page path (hook c628)")
        elif _c628_t == _c628_g: probs.append(f"{_c628_g}: forward_to names the withdrawn page itself (hook c628)")
        elif _c628_t in _c628_mine or _c628_t in _c628_wd: probs.append(f"{_c628_g}: forward_to {_c628_t} is itself withdrawn ({'by this file' if _c628_t in _c628_mine else 'by another wave'}); name the page that serves (hook c628)")
        elif not os.path.isfile(os.path.join(M, _c628_t.lstrip("/"))): probs.append(f"{_c628_g}: forward_to {_c628_t} names no page of the tree (hook c628)")
    for _c628_p in sorted(_c628_mine & _c628_tg): probs.append(f"{_c628_p}: another wave's forward_to names this page; withdrawing it would leave that forward with no target (hook c628)")
    todo += hold_todo; done += hold_done  # hook c576: the holdings pages join the copy-then-remove pass below
    for p in probs: print(f"PROBLEM: {p}")
    print(f"PAGES-WITHDRAW {len(rows)} row(s): to withdraw {len(todo)}, already withdrawn {len(done)}, problems {len(probs)}")
    if probs: sys.exit(1)
    if check or not todo: sys.exit(0)
    # ---- write: copies first (all read back), then the removals, then the one documents.json write
    stamp = datetime.date.today().isoformat()
    for r, live, keep in todo:
        os.makedirs(os.path.dirname(keep), exist_ok=True)
        dst = keep
        if os.path.exists(dst) and not filecmp.cmp(live, dst, shallow=False):
            n = 1
            while os.path.exists(f"{keep[:-5]}.withdrawn-{stamp}-{n}.html"): n += 1
            dst = f"{keep[:-5]}.withdrawn-{stamp}-{n}.html"
        if not os.path.exists(dst): shutil.copy2(live, dst)
        if not filecmp.cmp(live, dst, shallow=False): sys.exit(f"REFUSED: the workshop copy {dst} did not read back; nothing removed")
    for r, live, keep in todo: os.remove(live)
    gone = {r["page"] for r, _, _ in todo if not HOLD_RE.match(r["page"])}  # hook c576: a holdings page has no documents row
    if not gone:  # hook c576: only holdings pages this run; documents.json is left as it is
        print(f"apply-pages-withdraw: {os.path.basename(W)} withdrew {len(todo)} page(s) (copies in collect-never-serve/), documents.json rows dropped 0"); sys.exit(0)
    DJ["documents"] = [x for x in DJ["documents"] if not (isinstance(x, dict) and x.get("page") in gone)]
    ind = 1
    for line in DRAW.split("\n", 40)[1:]:
        if line.startswith(" "): ind = len(line) - len(line.lstrip(" ")); break
    tmp = DP + ".c248.tmp"
    open(tmp, "w", encoding="utf-8").write(json.dumps(DJ, ensure_ascii=False, indent=ind) + ("\n" if DRAW.endswith("\n") else ""))
    os.replace(tmp, DP)
    print(f"apply-pages-withdraw: {os.path.basename(W)} withdrew {len(todo)} page(s) (copies in collect-never-serve/), documents.json rows dropped {len(gone)}")


main()
