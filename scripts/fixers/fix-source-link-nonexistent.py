#!/usr/bin/env python3
"""fix-source-link-nonexistent.py -- hook c1003, lane SRCLINK1, 2026-12-28 (second cut,
after SRCLINK1V's verdict).  STAGED, NOT INSTALLED.

THE FAULT.  A Google Groups source url of the house form
    https://groups.google.com/g/<group>/c/<thread>/m/<msg_id>
is built by every wave build and by scripts/fixers/backfill-documents.py from the
store's thread id.  The Giganews census and the other backups hold no thread id,
so the builder falls back to the MESSAGE id in the thread slot.  Google's own walk
mints a thread id from [A-Za-z0-9_-] alone, 7 and 10 to 21 characters; a message
id is never one.  No such address has ever existed: three were asked once each on
2026-12-28 and all three answered "The requested conversation cannot be found."

THE MEND, per affected source:
  (a) the documents row: that one source's `url` becomes the house marker
      NO_ADDRESS, "[no public address]".  A DECLARED marker, not a missing key:
      an absent url cannot be told from a link a regeneration dropped, which is
      the thing D1020 (hook c1020) avoided by declaring its withhold in the entry.
  (b) the page: inside that page's provenance <dt>Source</dt><dd>, the one
      <a href="<the fabricated address>">...</a> is unwrapped to its own words --
      the exact difference between provenance-block.tpl's ROW source-newsgroup
      and ROW source-newsgroup-nourl.  Nothing else of the page is touched.

THE 22 ROWS WITH NO msg_id (the coordinator's ruling, 2026-12-28 05:40).  Twenty-two
listed rows carry the fabricated url but NO msg_id key at all, so their page already
renders ROW source-newsgroup -- "<group>" alone, no link.  RULED: the line gives the
group and the day only, plainly, and the fixer COUNTS THEM AS DONE.  So their row
takes the marker like the rest, their page needs no edit, and they are mended, not
skipped: the first cut missed them and exited 1 on every run for ever.  The day is
not added to the Source line -- it already stands on the block's own Document date
row, which is where the house keeps it.

A RUN STOPPED HALFWAY STARTS AGAIN BY ITSELF (the ruling; SRCLINK1V's finding B).
There is no --part and no count anywhere.  The work is read from THE PAGES' AND
ROWS' OWN STATE, every run:
  * a row needs work when its url is still a fabricated address;
  * a page needs work when a Source <dd> of it still holds an <a href> whose
    address is a fabricated one -- judged from the PAGE, never by comparing it to
    its row, so a page whose row is already marked is still recognised and
    finished.
The two halves are therefore independent and each is idempotent.  Stopped between
them, or inside either, the next run sees exactly what is left and does it.  The
registry is written by temp-file-and-rename, so a stop mid-write can never leave
it cut short, and its trailing newline is kept (the first cut dropped it -- a byte
outside the Source line, on every run).

A PAGE THAT IS NO LONGER THERE (finding D).  A listed row whose page has been taken
down is mended in the row and reported as a note.  It is not a failure and never
again rc 1 for ever.

THE PORTION.  --cap-pages / --cap-bytes take "the next pages not yet mended, up to
the cap", in the list's own order.  Run it again and it takes the next portion;
when none is left it does nothing and says so.  That is what the landing step in
scripts/fixers/ORDER.txt does at every landing until the list is done.

TWO TREES.  --museum mends a museum tree (the live one, or a scratch copy).
--wave mends a batch's own delta before it lands.

THE SECOND LIST IS NOT TOUCHED HERE.  79 pages carry the bare placeholder "x" in
the thread slot with a sound message id in /m/.  That is a different defect whose
mend is to REPAIR the link; ops/source-link-placeholder.txt names them, and
--list keeps this fixer off them.  ALWAYS PASS --list on a museum tree.
"""
import argparse, glob, hashlib, json, os, re, sys

NO_ADDRESS = "[no public address]"
WITHHELD_MID = "[detail withheld]"          # D1020's marker: never touched here

GG = re.compile(r"^https://groups\.google\.com/g/([^/]+)/c/([^/]+)/m/([^/]+)$")
# Google's own walk mints a thread id from these characters alone.  Measured over
# the 30,652 sound links at HEAD: lengths 7 and 10-21, 24,062 of them 11 and 6,391
# of them 12; the longest is 21 (the old <id>__<id> form).  {6,24} refuses no sound
# link, and refuses both a message id and the bare placeholder "x".
THREAD_ID = re.compile(r"^[A-Za-z0-9_-]{6,24}$")

SRC_DD = re.compile(r"(<dt>Source</dt>\s*<dd>)([\s\S]*?)(</dd>)", re.I)
ANCHOR = re.compile(r'<a\s+href="([^"]*)"\s*>([\s\S]*?)</a>', re.I)


def is_fabricated(url):
    """True when this url puts something that is not a Groups thread id in /c/.

    The bare placeholder "x" matches too, which is why --list exists: the second
    list's pages are a different mend and must not be unlinked."""
    m = GG.match(str(url or "").replace("&amp;", "&"))
    return bool(m) and not THREAD_ID.match(m.group(2))


# ---------------------------------------------------------------- the page half

def mend_page_text(text):
    """text with every Source-row anchor whose address is fabricated unwrapped to
    its own words.  Returns (new_text, n).  Read from the page alone."""
    n = 0

    def dd(m):
        nonlocal n
        inner = m.group(2)

        def anchor(am):
            nonlocal n
            if not is_fabricated(am.group(1)):
                return am.group(0)
            n += 1
            return am.group(2)

        return m.group(1) + ANCHOR.sub(anchor, inner) + m.group(3)

    return SRC_DD.sub(dd, text), n


def page_needs_work(text):
    return mend_page_text(text)[1] > 0


# ---------------------------------------------------------------- the registry

def registry_files(tree, wave):
    if wave:
        return sorted(f for f in glob.glob(os.path.join(tree, "delta", "data", "documents-append*.json"))
                      if not f.endswith(".APPLIED"))
    return [os.path.join(tree, "data", "documents.json")]


def row_list(d):
    return d.get("documents", d) if isinstance(d, dict) else d


def page_path(tree, wave, page):
    return os.path.join(tree, "delta", page.lstrip("/")) if wave \
        else os.path.join(tree, page.lstrip("/"))


def write_json_atomically(path, data, had_newline):
    """temp file, same directory, then rename: a stop can never cut the registry short."""
    tmp = path + ".c1003tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        if had_newline:
            fh.write("\n")
    try:
        import shutil
        shutil.copymode(path, tmp)
    except Exception:
        pass
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--museum", help="a museum tree (the live one, or a scratch copy)")
    g.add_argument("--wave", help="a wave directory (its delta/ is mended)")
    ap.add_argument("--cap-pages", type=int, default=75)
    ap.add_argument("--cap-bytes", type=int, default=4718592)   # 4.5 MiB; see CAP.md
    ap.add_argument("--list", help="the declared list of pages this ruling covers. ALWAYS PASS IT "
                                   "on a museum tree: without it the 79 pages of the SECOND list "
                                   "(the bare placeholder 'x', whose mend is to repair the link) "
                                   "would be unlinked instead.")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--report", help="write a TSV of what was mended")
    a = ap.parse_args()

    # ---- STANDING MODE: no arguments at all.
    # scripts/ops/preflight.sh runs every ORDER.txt fixer as `python3 -I <fixer>`, with
    # no arguments, at EVERY landing.  So with none this fixer finds the museum from its
    # own path and takes the next portion by itself: the first list until it is done,
    # then the second, then nothing at all.  That is the vehicle -- there is no --part,
    # no count kept anywhere, and no landing has to name which portion it is.
    if not a.museum and not a.wave:
        here = os.path.dirname(os.path.abspath(__file__))              # <museum>/scripts/fixers
        a.museum = os.path.dirname(os.path.dirname(here))
        for name in ("source-link-nonexistent.txt", "source-link-placeholder.txt"):
            cand = os.path.join(a.museum, "ops", name)
            if not os.path.exists(cand):
                continue
            a.list = cand
            print("[fix] standing: %s" % cand)
            rc = run(a, os.path.abspath(a.museum), False)
            # one portion a landing, whichever list it came from: stop as soon as this
            # run has done anything at all, or found work still waiting.
            if rc != 0 or DID[0] or LEFT[0]:
                return rc
        print("[fix] standing: both lists are complete; nothing to do")
        return 0
    return run(a, a.wave or a.museum, bool(a.wave))


LEFT = [0]
DID = [0]


def run(a, tree, wave):
    if not os.path.isdir(tree):
        print("no such tree: %s" % tree, file=sys.stderr)
        return 2

    allowed, order = None, []
    if a.list:
        for l in open(a.list, encoding="utf-8"):
            l = l.strip()
            if not l or l.startswith("#"):
                continue
            order.append("/" + l.split("\t")[0].lstrip("/"))
        allowed = set(order)

    # ---- 1. read the registry and find every row that still needs work
    regs = [(f, json.load(open(f, encoding="utf-8")), open(f, "rb").read().endswith(b"\n"))
            for f in registry_files(tree, wave) if os.path.exists(f)]
    row_work = {}        # page -> [(reg index, row index, src index)]
    pages_in_reg = {}
    off_list = set()
    for gi, (f, d, _nl) in enumerate(regs):
        for ri, r in enumerate(row_list(d)):
            if not isinstance(r, dict):
                continue
            pg = r.get("page") or ""
            for si, s in enumerate(r.get("sources") or []):
                if not isinstance(s, dict) or s.get("kind") != "newsgroup":
                    continue
                if str(s.get("url") or "").strip() == WITHHELD_MID:
                    continue                      # D1020: withheld by ruling, never ours
                if not is_fabricated(s.get("url")):
                    continue
                if allowed is not None and pg not in allowed:
                    off_list.add(pg)
                    continue
                row_work.setdefault(pg, []).append((gi, ri, si))
            pages_in_reg.setdefault(pg, True)

    # ---- 2. and every page that still needs work (read from the page, not the row)
    candidates = order if order else sorted(set(row_work) | set(pages_in_reg))
    page_work, missing = {}, []
    for pg in candidates:
        if allowed is not None and pg not in allowed:
            continue
        fp = page_path(tree, wave, pg)
        if not os.path.exists(fp):
            if pg in row_work:
                missing.append(pg)
            continue
        try:
            if page_needs_work(open(fp, encoding="utf-8", errors="replace").read()):
                page_work[pg] = fp
        except OSError:
            missing.append(pg)

    todo_all = [p for p in (order or sorted(set(row_work) | set(page_work)))
                if p in row_work or p in page_work]
    if off_list:
        print("[fix] %d page(s) carry such an address but stand on no list, so they are LEFT ALONE "
              "(the second list's mend is to repair the link): %s"
              % (len(off_list), "; ".join(sorted(off_list)[:4])))
    print("[fix] tree=%s (%s)" % (tree, "wave" if wave else "museum"))
    print("[fix] still to mend: %d page(s)  (%d with a row to mark, %d with a link to unwrap, "
          "%d whose page is gone)" % (len(todo_all), len(row_work), len(page_work), len(missing)))
    if not todo_all:
        LEFT[0] = 0
        print("[fix] nothing left to do -- every listed page is mended (idempotent; "
              "the landing step does nothing from here on)")
        return 0

    # ---- 3. the next portion, up to the cap, in the list's own order
    todo, b = [], 0
    for pg in todo_all:
        try:
            sz = os.path.getsize(page_path(tree, wave, pg))
        except OSError:
            sz = 0
        if todo and (len(todo) >= a.cap_pages or b + sz > a.cap_bytes):
            break
        todo.append(pg); b += sz
    print("[fix] this run takes the next %d page(s), %.1f MiB (cap %d pages / %.1f MiB); "
          "%d page(s) would be left for the next run"
          % (len(todo), b / 1048576.0, a.cap_pages, a.cap_bytes / 1048576.0, len(todo_all) - len(todo)))
    if a.dry:
        LEFT[0] = len(todo_all) - len(todo); DID[0] = 0
        print("[fix] (dry) nothing written")
        return 0

    # ---- 4. the pages first, then the registry, atomically.  Each half is judged
    #         from its own state, so a stop anywhere leaves the rest recoverable.
    rep, n_pages, n_links = [], 0, 0
    for pg in todo:
        fp = page_work.get(pg)
        if not fp:
            continue
        txt = open(fp, encoding="utf-8").read()
        new, n = mend_page_text(txt)
        if n == 0:
            continue
        before = hashlib.sha1(txt.encode()).hexdigest()[:12]
        tmp = fp + ".c1003tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(new)
        try:
            import shutil
            shutil.copymode(fp, tmp)
        except Exception:
            pass
        os.replace(tmp, fp)
        n_pages += 1; n_links += n
        rep.append((pg, before, hashlib.sha1(new.encode()).hexdigest()[:12], len(txt), len(new), n))

    n_rows, touched = 0, set()
    for pg in todo:
        for gi, ri, si in row_work.get(pg, []):
            src = row_list(regs[gi][1])[ri]["sources"][si]
            if src.get("url") != NO_ADDRESS:
                src["url"] = NO_ADDRESS
                n_rows += 1
                touched.add(gi)
    for gi in sorted(touched):
        f, d, nl = regs[gi]
        write_json_atomically(f, d, nl)
        print("[fix] rewrote %s (atomically; trailing newline %s)" % (f, "kept" if nl else "absent, as found"))

    print("[fix] mended this run: %d page(s) unlinked (%d link(s)), %d row url(s) marked %s"
          % (n_pages, n_links, n_rows, NO_ADDRESS))
    if missing:
        inside = [p for p in missing if p in todo]
        print("[fix] note: %d listed row(s) whose page is no longer served -- the row is mended, "
              "the page is not there to mend: %s" % (len(missing), "; ".join(sorted(missing)[:4])))
        del inside
    left = len(todo_all) - len(todo)
    LEFT[0] = left
    DID[0] = n_pages + n_rows
    print("[fix] %s" % ("%d page(s) left; run again for the next portion" % left if left
                        else "the list is complete after this run"))
    if a.report:
        with open(a.report, "w") as fh:
            fh.write("page\tsha1_before\tsha1_after\tbytes_before\tbytes_after\tlinks_unwrapped\n")
            for row in rep:
                fh.write("\t".join(str(x) for x in row) + "\n")
        print("[fix] report: %s" % a.report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
