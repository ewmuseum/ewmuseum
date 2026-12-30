#!/usr/bin/env python3
"""c1003-withhold-local.py -- hook c1003 (g), lane SRCLINK1, 2026-12-28.

THE RULING (the coordinator, 2026-12-28 05:40, item g; GAVELS D1020): where a
listed page's message id reads like a MAIL ADDRESS, the part before the at-sign
is WITHHELD -- in the page and in the data row alike, by the house's own marker --
and nothing else of it is printed anywhere.

ITS OWN PASS, NOT PART OF THE MEND.  A redaction never rides a fix: this runs
before the affected page's part lands, and the mend's own fixer never touches a
message id.  The two are separable and separately reversible.

WHAT IT DOES, per page named in ops/source-link-withhold-local.txt:
  * the row: msg_id becomes "[detail withheld]@<host>" -- the house marker, the
    at-sign and the host, the local part gone.  Every other key is untouched.
  * the page: the one Source row renders
        <group>, message <span class="redacted">[detail withheld]</span>@<host>
    which is what the patched fix-provenance-block.py render_source_row writes
    from that row, so the page and the registry say the same thing and a
    regeneration cannot put the local part back.
NOTHING OF THE LOCAL PART IS PRINTED: not to the terminal, not to the report, not
to any list.  Only counts and page paths.  No privacy file is read.

IDEMPOTENT: a row already carrying the partial marker is left alone, and a second
run writes nothing.  Atomic: temp file and rename, trailing newline kept.
"""
import argparse, json, os, re, sys

NO_ADDRESS = "[no public address]"          # the c1003 plain-form marker, as the mend writes it
WITHHELD_MID = "[detail withheld]"
WITHHELD_SPAN = '<span class="redacted">[detail withheld]</span>'
# hook c1003 (g), second half: the mask the CAPTURED POSTING'S OWN headers carry.  Its own
# data-withheld="contact" so the provenance block counts it in its own "Contact details" row
# (hook c288's precedent) and never a second time as a redaction.
CONTACT_SPAN = '<span class="redacted" data-withheld="contact">[detail withheld]</span>'
SRC_DD = re.compile(r"(<dt>Source</dt>\s*<dd>)([\s\S]*?)(</dd>)", re.I)
# the posting's own id headers, as L-CONTACT-MSGID reads them
GG = re.compile(r"^https://groups\.google\.com/g/([^/]+)/c/([^/]+)/m/([^/]+)$")
THREAD_ID = re.compile(r"^[A-Za-z0-9_-]{6,24}$")
ANCHOR = re.compile(r'<a\s+href="([^"]*)"\s*>([\s\S]*?)</a>', re.I)


def is_fabricated(url):
    """True when this url puts something that is not a Groups thread id in /c/ (the mend's own test)."""
    m = GG.match(str(url or "").replace("&amp;", "&"))
    return bool(m) and not THREAD_ID.match(m.group(2))


HDR = re.compile(r"^(\s*(?:Message-ID|References|In-Reply-To)\s*:)([^\n]*)$", re.I | re.M)


def esc(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--museum")
    ap.add_argument("--list")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    # STANDING MODE: no arguments.  scripts/ops/preflight.sh runs every ORDER.txt fixer that
    # way, at every landing, and ORDER.txt names this pass BEFORE the mend's own fixer -- so
    # the page can never land with its contact detail unmasked.
    if not a.museum:
        here = os.path.dirname(os.path.abspath(__file__))           # <museum>/scripts/fixers
        a.museum = os.path.dirname(os.path.dirname(here))
    if not a.list:
        a.list = os.path.join(a.museum, "ops", "source-link-withhold-local.txt")
    if not os.path.exists(a.list):
        print("[withhold] %s is not there; nothing to do" % a.list)
        return 0

    pages = [("/" + l.strip().split("\t")[0].lstrip("/")) for l in open(a.list, encoding="utf-8")
             if l.strip() and not l.lstrip().startswith("#")]
    if not pages:
        print("[withhold] the list names no page; nothing to do")
        return 0

    # TIED TO A LANDING, AND CHEAP ONCE DONE.  scripts/fixers/ORDER.txt names this pass
    # before the fixer, so preflight runs it at EVERY landing and the masked page can never
    # land unmasked -- SRCLINK1V's point that nothing scheduled it.  To cost nothing on the
    # landings after the first, the PAGES are read before the registry: when every listed
    # page already carries the contact mask and no plain id on its Source line, there is
    # nothing to do and the 61 MB registry is never opened.
    todo = []
    for pg in pages:
        fp = os.path.join(a.museum, pg.lstrip("/"))
        if not os.path.exists(fp):
            todo.append(pg)                      # let the registry read report it
            continue
        txt = open(fp, encoding="utf-8", errors="replace").read()
        srcline = "".join(m.group(0) for m in SRC_DD.finditer(txt))
        # done = the mask is on the page AND in the Source line AND the fabricated link is
        # gone from it.  (The href carries the local part too, so a page that still has one
        # is not finished however well the label reads.)
        linked = [h for h, _label in ANCHOR.findall(srcline) if is_fabricated(h)]
        done = CONTACT_SPAN in txt and WITHHELD_MID in srcline and not linked
        if not done:
            todo.append(pg)
    if not todo:
        print("[withhold] every listed page already carries the mask; the registry was not opened")
        print("[withhold] no character of any local part was printed by this run")
        return 0

    reg = os.path.join(a.museum, "data", "documents.json")
    had_nl = open(reg, "rb").read().endswith(b"\n")
    d = json.load(open(reg, encoding="utf-8"))
    rows = d.get("documents", d) if isinstance(d, dict) else d

    n_rows = n_pages = already = n_hdr = n_urls = 0
    for r in rows:
        if not isinstance(r, dict) or str(r.get("page") or "") not in pages:
            continue
        for s in (r.get("sources") or []):
            if not isinstance(s, dict) or s.get("kind") != "newsgroup":
                continue
            mid = str(s.get("msg_id") or "")
            if "@" not in mid:
                continue
            if mid.split("@")[0] == WITHHELD_MID:
                already += 1
                continue
            local, _, host = mid.partition("@")
            new_mid = WITHHELD_MID + "@" + host
            # the page first, from the row's own id, then the row
            fp = os.path.join(a.museum, str(r["page"]).lstrip("/"))
            if os.path.exists(fp):
                txt = open(fp, encoding="utf-8").read()
                want_plain = "message " + esc(mid)
                want_span = "message " + WITHHELD_SPAN + esc("@" + host)
                hits = 0

                def dd(m):
                    nonlocal hits
                    inner = m.group(2)
                    # THE LINK COMES OFF FIRST (SRCLINK1V's fourth reading, A and B).  The
                    # local part stands in the href as well as in the label, so masking the
                    # label alone left it on the page.  The anchor is unwrapped to its own
                    # words -- the same one-span edit the mend's own fixer makes, and the row
                    # below takes the marker in the same pass, so href, mask and notice all
                    # change together in ONE landing instead of waiting for the mend to reach
                    # this page (line 942 of 1,251: about the thirteenth).
                    def unwrap(am):
                        nonlocal hits
                        if not is_fabricated(am.group(1)):
                            return am.group(0)
                        hits += 1
                        return am.group(2)

                    inner = ANCHOR.sub(unwrap, inner)
                    if want_plain in inner:
                        hits += 1
                        inner = inner.replace(want_plain, want_span)
                    return m.group(1) + inner + m.group(3)

                new = SRC_DD.sub(dd, txt)

                # THE SAME MASK IN THE POSTING'S OWN HEADERS (the ruling, 2026-12-28).
                # The id also stands in the captured posting's Message-ID / References /
                # In-Reply-To headers.  Only the LOCAL PART is replaced, inside those header
                # lines only; the at-sign, the host, the angle brackets and every other line
                # of the document are untouched.  The page then declares it: the provenance
                # block's own "Contact details" row says one contact detail is withheld.
                def hdr(hm):
                    nonlocal hdr_hits
                    val = hm.group(2)
                    for form in (esc(local), local):
                        if form and form in val:
                            val = val.replace(form, CONTACT_SPAN)
                            hdr_hits += 1
                    return hm.group(1) + val

                hdr_hits = 0
                new = HDR.sub(hdr, new)
                n_hdr += hdr_hits

                if (hits or hdr_hits) and not a.dry:
                    tmp = fp + ".c1003tmp"
                    with open(tmp, "w", encoding="utf-8") as fh:
                        fh.write(new)
                    os.replace(tmp, fp)
                if hits or hdr_hits:
                    n_pages += 1
                else:
                    print("[withhold] note: %s carries no plain id on its Source line "
                          "(already unlinked or already masked); the row is still masked" % r["page"])
            if not a.dry:
                s["msg_id"] = new_mid
                # AND THE ROW'S URL, IN THE SAME PASS (the ruling: page AND data).  The
                # fabricated address holds the local part twice over, in /c/ and in /m/, and
                # it would have stood in data/documents.json until the standing mend reached
                # this page -- about the thirteenth landing.  The page is on the first list,
                # so _c1003_noaddress already covers the marker here and no law moves.
                if is_fabricated(s.get("url")):
                    s["url"] = NO_ADDRESS
                    n_urls += 1
            n_rows += 1
            del local

    if n_rows and not a.dry:
        tmp = reg + ".c1003tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1, ensure_ascii=False)
            if had_nl:
                fh.write("\n")
        os.replace(tmp, reg)
        print("[withhold] rewrote %s (atomically; trailing newline %s)"
              % (reg, "kept" if had_nl else "absent, as found"))

    print("[withhold] %spages named: %d   Source lines masked: %d   posting headers masked: %d   row msg_id(s) masked: %d   row url(s) marked: %d   "
          "already masked: %d" % ("(dry) " if a.dry else "", len(pages), n_pages, n_hdr, n_rows, n_urls, already))
    print("[withhold] no character of any local part was printed by this run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
