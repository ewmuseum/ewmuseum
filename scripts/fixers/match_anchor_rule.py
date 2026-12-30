#!/usr/bin/env python3
"""match_anchor_rule — THE ONE RULE for a link that lands on the exact match.

The Janitor's D1085, 28 December 2026: "yes, put them on, without the winners".
Lane JUMP1 measured the rule over 1,204 match rows of ten forms (its PLAN.txt and
tie5.tsv); lane JUMPBUILD1 built it.  The fixer that stamps the pages
(stamp-match-anchors.py) and the gate check that reads them back (scripts/validate.mjs)
BOTH read this file, so the rule lives in one place -- the shape fixers/reign_end_rule.py
already set.

WHAT IS PUT ON A PAGE, and only this:
  THE ANCHOR.  On a <p>-wrapped document the <p> that is already there takes id="m3" and
  no new markup exists at all.  On a pre-wrap document -- 97.3% of the 65,365 served
  documents, plain text inside <div class="document"> with no element in it -- an EMPTY
  <span class="ln" id="m3"></span> stands at the HEAD of the line.  It holds no text node.
  THAT IS NOT A STYLE CHOICE, IT IS LOAD-BEARING (lane JUMPBUILD1, measured 28 December):
  hook c999 wraps each table or drawing of a reading document in <span class="mono"> with
  Range.surroundContents, which THROWS when the range only partly contains an element, and
  c999 then gives up on the WHOLE block and sends it back to the typewriter font the
  Janitor cannot read (D1094).  A span WRAPPING the line is exactly such an element
  whenever that line opens or closes a held stretch -- 5 of 539 certain anchors do, and on
  cswa/fish-fund-xi-night-two-1996 the whole 202 KB document fell back, silently.  An empty
  span cannot be cut: no range boundary can fall inside a node with no children.
  THE MARK the reader arrives on is drawn BESIDE the line by style.css, ::before and
  ::after on that empty box -- a brass rule in the margin and a wash that fades out.
  THE NIGHT'S MATCHES.  One <details class="card-jumps"> in a patched marker block
  immediately above the document div, so a regen rewrites it and never doubles it.

WHAT IS NEVER PUT ON A PAGE.  Not one word, sign or entity of a served document (invariant
4, CURATION #verbatim-serving): every stamp is an empty element or an attribute, and the
block's own textContent is the same before and after, which lane JUMPBUILD1 measured in
three browser engines over the ten forms.  No winner and no result in the list (D1085).

WHERE A MATCH BEGINS IS NOT WORKED OUT HERE ANY MORE: IT IS READ (lane JUMPTABLE1,
2026-12-28, on the Janitor's "this really doesn't seem to be working the way we're doing
it").  Five rounds of rules -- an opening line, a billing, a call, an end told and
agreeing with the row, a first move, no trailer between -- reached 7.1 matches in a
hundred, and half the matches failed at the first test because no line on the page looks
like an opening.  Shows were typed by hundreds of people in hundreds of ways.  A person
reading the show sees at once where a match begins: JUMPREAD1 put forty shows in front of
two readers each and they placed 209 of the 219 matches that have a place at all, and
JUMPREADV1, reading the full pages, found 206 right, 3 a little early and NONE wrong.

So the readers find the place and this rule only CHECKS AND LINKS it.  Every opening test
and every end test is gone.  What comes in is ops/match-anchors-places.tsv -- a line of
its own for each placed match, carrying the line's EXACT TEXT and which time that text
stands on its page, never a line number -- and all this rule does with it is:

  find that line on the page as it stands today (its own words, the right occurrence);
  check the match row is still the row the reader was shown (both sides, the winner, the
    order), because a corrected row is a place nobody has read;
  check nothing marked by the privacy machinery stands on the line;
  and put the anchor at its head.

ANY OF THOSE FAILING MEANS THE LINK GOES AND THE ROW IS LISTED FOR A NEW READING
(ops/match-anchors-reread.tsv).  A missing link costs a reader nothing; a wrong one costs
him the match he came for.

"""
import hashlib
import html as htmllib
import json
import os
import re
import unicodedata

DOC_OPEN = re.compile(r'<div\b[^>]*\bclass\s*=\s*"([^"]*)"[^>]*>', re.I)
DIVTAG = re.compile(r'<(/?)div\b[^>]*>', re.I)
P_BLOCK = re.compile(r"<(p|h2|h3|li|blockquote)\b[^>]*>(.*?)</\1>", re.S | re.I)
P_OPEN = re.compile(r"<(p|h2|h3|li|blockquote)\b", re.I)
TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")

# the lane's own markers, and the only thing this rule ever removes
# The block is written on its own lines, indented as the document div's own line is, and
# the strip takes that indent and the closing newline back with it, so a page that is
# stamped, stripped and stamped again is the same page BYTE FOR BYTE.  (Without the indent
# in the pattern the first strip ate the div's two spaces and every page drifted once --
# measured, lane JUMPBUILD1, 103 of 103 pages of one wing.)
NAV_BLOCK = re.compile(r"[ \t]*<!-- matchnav:start -->.*?<!-- matchnav:end -->\n", re.S)
LN_SPAN = re.compile(r'<span class="ln" id="m\d+"></span>')
OUR_ID = re.compile(r'(<(?:p|h2|h3|li|blockquote)\b[^>]*?) id="m\d+"', re.I)

# every shape the privacy machinery leaves on a served page (hook c208, D480)
REDACTED = re.compile(
    r'<span class="redacted">|\[(?:redacted|name withheld|detail withheld)[^\]]*\]')

COMMON = set(
    """the and for with from that this they them then there here your you his her
    him she match team title champion championship world heavyweight tag ring
    one two three four five six all new big red blue black white king man men""".split())

# A STIPULATION THAT GIVES THE END AWAY IS NOT SHOWN (D1085).  "Ladder Match" tells a
# reader what he is about to watch; "Winner takes the title" tells him how it ends.
RESULTY = re.compile(
    r"\b(def|defeats?|defeated|beats?|beaten|wins?|winner|winning|won|victor\w*|retains?"
    r"|retained|loses?|loser|lost|new champion|title change|vacat\w*|forfeit\w*"
    # the ones JUMPBUILD1V found getting through: a result told as a sentence
    r"|pins?|pinned|pinfall|taps?|tapped|tap out|submits?|submitted|submission"
    r"|advances?|advanced|eliminat\w*|survives?|draw|drawn|time ?limit|no ?contest|n\.?c\.?"
    r"|count-?out|counted out|disqualifi\w*|d\.?q\.?|double count|double pin|no winner"
    # and the three JUMPBUILD1V still found getting through in round 3 (ROUND 4, d)
    r"|changes? hands|turns? on|score a fall|falls? count|hand(?:s)? over"
    r"|ganador|vencedor|campe[oó]n nuevo|gana|venceu|empate)\b", re.I)


# --------------------------------------------------------------------------- the words
def fold(s):
    """the folding part alone -- quotes, accents, whitespace, case -- WITHOUT taking
    anything for a tag.  It exists because norm() must not be asked to read text that has
    already had its tags taken out: see line_key()."""
    s = s.replace("’", "'").replace("‘", "'")
    s = s.replace("“", '"').replace("”", '"')
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return WS.sub(" ", s).strip().lower()


def norm(s):
    """a line's own words, for the hash and for the cue search: tags out, entities back,
    accents folded, whitespace collapsed, lower case.  No line number and no offset, so a
    rebuild that moves a line cannot move its key."""
    s = htmllib.unescape(TAG.sub(" ", s))
    s = s.replace("’", "'").replace("‘", "'")
    s = s.replace("“", '"').replace("”", '"')
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return WS.sub(" ", s).strip().lower()


def plain(s):
    """the line as a reader sees it (tags out, entities back), its own spacing kept"""
    return htmllib.unescape(TAG.sub("", s))


def anchor_hash(text):
    """w + the first 10 hex of sha1 over the line's own normalised words.  THIS, not a line
    number, is what the gate compares: a re-mined document whose words changed is caught,
    and a document that was merely re-wrapped is not."""
    return "w" + hashlib.sha1(norm(text).encode("utf-8")).hexdigest()[:10]


def anchor_id(order):
    return "m%d" % int(order)


# --------------------------------------------------------------------------- the document
def doc_spans(s):
    """(start, end) of every .document div's INNER html, matched by div depth."""
    out, last = [], 0
    for m in DOC_OPEN.finditer(s):
        if "document" not in m.group(1).split():
            continue
        if m.end() < last:
            continue
        depth = 1
        for t in DIVTAG.finditer(s, m.end()):
            depth += -1 if t.group(1) else 1
            if depth == 0:
                out.append((m.end(), t.start()))
                last = t.start()
                break
    return out


def blocks_of(inner):
    """(kind, [(offset-into-inner, raw html)]).  A <p>-wrapped document anchors on its own
    elements; a pre-wrap document has none, so its unit is a LINE."""
    ps = list(P_BLOCK.finditer(inner))
    if len(ps) >= 5:
        return "element", [(m.start(), m.group(2)) for m in ps]
    out, pos = [], 0
    for line in inner.split("\n"):
        if line.strip():
            out.append((pos, line))
        pos += len(line) + 1
    return "line", out


PART_RE = re.compile(r"^(.*)-part-(\d+)\.html$")


def page_chain(root, page, owned=None):
    """`owned`: every served page some OTHER show of the registry registers as its own.
    A NIGHT POSTED IN PARTS IS SOMETIMES ONE SHOW AND SOMETIMES SEVERAL (the THIRD ORDER,
    2).  iiwf and euwc register each part of one night as its own show, so walking parts
    1..N from a "-part-6" show made it read -- and stamp, and write its list onto -- part
    1, which is another show's page, and that show stamped them back (JUMPBUILD1V, round
    2, fault 2: 25 pages lay in two or more shows' chains).  So the chain now starts at
    THIS show's own part and stops before any part another show owns.  A night registered
    as one show still gets its whole chain, because nobody else owns those parts."""
    return _chain(root, page, owned or ())


def _chain(root, page, owned):
    """A card posted to Usenet in seven parts is SEVEN served pages.  The show row names
    part 1 and its matches run on through the rest, so an anchor in part 3 is
    '...-part-3.html#m7' and never a fragment of part 1."""
    path = os.path.join(root, page.lstrip("/"))
    m = PART_RE.match(os.path.basename(path))
    if not m:
        return [path]
    stem, d, first = m.group(1), os.path.dirname(path), int(m.group(2))
    out = []
    for n in range(first, 60):                 # from THIS show's own part, never before it
        p = os.path.join(d, "%s-part-%d.html" % (stem, n))
        rel = "/" + os.path.relpath(p, root).replace(os.sep, "/")
        if n > first and rel in owned:
            break                              # the next part is another show's own page
        if os.path.exists(p):
            out.append(p)
        elif n > first:
            break
    return out or [path]


def rows_of(data, key):
    """a shard file is a bare array, but a few of the registries are still wrapped in an
    object ({"shows": [...]}), and a stray non-object row must never stop a gate."""
    if isinstance(data, dict):
        data = data.get(key) or []
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


# --------------------------------------------------------------------------- the names
def load_names(root):
    """id -> [name, *aka] for every character AND every unit.  THE UNITS MATTER TWICE: a
    tag team is a side of a match, so without them the list would print a registry id
    ("harlem-heat-ewa-email") where a reader expects "Harlem Heat"."""
    out = {}
    for kind in ("characters", "units"):
        p = os.path.join(root, "data", "%s.json" % kind)
        try:
            with open(p, encoding="utf-8") as f:
                rows = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(rows, dict):
            rows = rows.get(kind) or []
        for r in rows:
            if not isinstance(r, dict) or not r.get("id"):
                continue
            names = [r.get("name") or r["id"]]
            for a in (r.get("aka") or r.get("also_known_as") or []):
                if isinstance(a, str):
                    names.append(a)
                elif isinstance(a, dict) and a.get("name"):
                    names.append(a["name"])
            out[r["id"]] = names
    return out


def display(namemap, who):
    """what the list prints for one side-member.  NEVER AN ID: a row whose person the
    registry does not hold is why the gate's fourth check exists."""
    n = namemap.get(who)
    return n[0] if n else None


def variants(names):
    out = set()
    for n in names:
        n = norm(n)
        if len(n) < 3:
            continue
        out.add(n)
        if n.startswith("the "):
            out.add(n[4:])
        toks = [t for t in re.split(r"[^a-z0-9']+", n) if len(t) >= 4 and t not in COMMON]
        if len(toks) >= 2:
            out.add(toks[-1])              # the surname, where it is distinctive
    return out


# --------------------------------------------------------------------------- the places
# THE READERS' OWN ANSWERS, turned into something a page can be searched for by
# ops/match-anchors-places.tsv (lane JUMPTABLE1's intake).  One row a placed match:
#   show_id order sides winner page line_text nth sure reader pile ...
# `line_text` is the line as a reader sees it and `nth` says which time that text stands
# on that page -- "OPENING MATCH" stands four times on some cards.  THERE IS NO LINE
# NUMBER ANYWHERE: a line number dies the first time a document is re-mined or re-wrapped,
# and the whole point of the text-and-occurrence key is that it survives everything but a
# real change to the words.
PLACE_COLS = ("show_id", "order", "sides", "winner", "page", "line_text", "nth",
              "sure", "reader", "pile")


def line_key(raw):
    """what a place's line_text is compared against: the line as a READER sees it,
    folded.  norm() of the raw html would turn every tag into a space, so a line that
    carried <b> would not match the text a reader was shown; the comparison is therefore
    made on plain() first, and both the intake and this rule call this one function.

    IT FOLDS, IT DOES NOT STRIP TAGS AGAIN (JUMPTABLE1V, fault 3).  plain() has already
    taken the tags out and put the entities back, so a line whose own text is in angle
    brackets -- "<JOINED IN PROGRESS- 6:38 into the match>", written &lt;...&gt; in the
    page -- comes out of plain() looking exactly like a tag, and norm() then erased the
    whole line: its key was the empty string, and so was the key of every other bracket
    line on the page.  Both such places landed right today by luck of the count."""
    return fold(plain(raw))


def text_key(text):
    """the same key, for text that is already the reader's own (a place's line_text)."""
    return fold(text)


def row_sides(mt):
    """the row's own sides, as the intake wrote them down when the reader was shown it."""
    return " vs ".join("&".join(s) for s in (mt.get("sides") or []) if s)


def row_winner(mt):
    """the row's own outcome: the winning side's index, or the declared result.  IT IS
    PART OF THE KEY, not of the list: no winner is ever shown (D1085).  A corrected
    winner means the row the reader judged is not this row, so the link goes."""
    w = mt.get("winner_side")
    if isinstance(w, int) and 0 <= w < len(mt.get("sides") or []):
        return str(w)
    r = (mt.get("result") or "").strip().lower()
    return r if r in ("draw", "no-contest", "double-pin") else ""


def load_places(path):
    """ops/match-anchors-places.tsv -> {show id: [row dicts]}, in the file's own order.
    A file that is not there is not an error: no show has a place, and no page is
    stamped.  That is also the switch (the SECOND ORDER, 4) at its gentlest."""
    out = {}
    try:
        f = open(path, encoding="utf-8")
    except OSError:
        return out
    with f:
        head = None
        for raw in f:
            cells = raw.rstrip("\n").split("\t")
            if head is None:
                head = cells
                continue
            if len(cells) < len(head):
                continue
            r = dict(zip(head, cells))
            if r.get("show_id"):
                out.setdefault(r["show_id"], []).append(r)
    return out


def places_rows(show, namemap, docs, places):
    """(kind, status, rows, lost).  `docs` is [(basename, the document div's inner html,
    where that inner html starts in the page)], one for EVERY document div of every part,
    in the order a reader meets them -- which is the order the sheets numbered the lines
    in.  (The tie read only the first div of each page; a page can carry twenty-two, and
    with only the first, seventeen of the trial's places looked as though their line had
    gone.)  The offset in each row is therefore the offset INTO THE PAGE, ready for
    stamp_page.  `places` is this show's rows of the places file.

    rows are the same shape the fixer and the gate have always read --
    (order, tier, base, offset, word hash, text, the billing's order of the sides, class)
    -- so nothing downstream changes: the anchor, the list, the four gate checks and the
    sidecar are JUMPBUILD1's, untouched.  `lost` is what the row is listed for a new
    reading by: (order, reason), which the fixer writes to ops/match-anchors-reread.tsv.

    WHAT A CHANGED PAGE OR ROW DOES (the order, (4)).  Three ways a place can stop being
    a place, and all three end the same way -- no link, and the row goes on the list:
      the-line-is-gone      the line's own words are no longer on that page (re-mined,
                            corrected, withheld), or not that many times
      the-row-has-changed   the sides, the winner or the order are not what the reader
                            was shown
      under-a-marker        the privacy machinery has since marked that line"""
    if not docs:
        return None, "NO-DOC", [], []
    kind, blks = None, []
    for (base, inner, start) in docs:
        k, bs = blocks_of(inner)
        kind = kind or k
        blks.extend([(start + off, raw, base) for (off, raw) in bs])
    if len(blks) < 3:
        return kind, "ONE-BLOCK", [], []

    # every line of every page, by its own words, in the order they stand
    where = {}
    for n, (off, raw, base) in enumerate(blks):
        where.setdefault((base, line_key(raw)), []).append(n)

    def around(i):
        """the line above and the line below, folded: the rest of the key for a line whose
        own words are not enough (JUMPTABLE1V, fault 4)."""
        a = line_key(blks[i - 1][1])[:60] if i > 0 else ""
        b = line_key(blks[i + 1][1])[:60] if i + 1 < len(blks) else ""
        return a + "\x1f" + b

    by_order = {}
    for mt in (show.get("matches") or []):
        if isinstance(mt, dict):
            by_order[str(mt.get("order"))] = mt

    rows, lost, seen_at = [], [], []
    for p in places:
        order = p.get("order")
        mt = by_order.get(str(order))
        if mt is None:
            lost.append((order, "the-row-has-changed: no match of that order any more"))
            continue
        if row_sides(mt) != p.get("sides") or row_winner(mt) != (p.get("winner") or ""):
            lost.append((order, "the-row-has-changed: sides or winner"))
            continue
        base = os.path.basename(p.get("page") or "")
        key = text_key(p.get("line_text") or "")
        hits = where.get((base, key), [])
        try:
            nth = int(p.get("nth") or 1)
        except ValueError:
            nth = 1
        # A SHORT LINE THAT STANDS MORE THAN ONCE IS NOT A KEY (JUMPTABLE1V, fault 4).
        # "MAIN EVENT", "ONE ON ONE", "Sambo": 53 of 903 places sit on such a line, and
        # the text-and-count key cannot see a copy of it added or taken away ABOVE the
        # landing -- the count then silently names a different line, whose hash matches,
        # and nothing is listed.  So for those the key takes the lines on either side of
        # it as well, and if that still does not name ONE line, the place is not a link
        # and goes back to a reader.  A long line that stands once needs none of this.
        if len(hits) > 1 or (hits and len(key) < 12):
            want = "%s\x1f%s" % (p.get("before") or "", p.get("after") or "")
            narrowed = [i for i in hits if around(i) == want]
            if len(narrowed) != 1:
                lost.append((order,
                             "the-line-is-not-told-apart: %r stands %d time(s) on %s and "
                             "the lines around it fit %d of them; a reader must look again"
                             % (key[:40], len(hits), base, len(narrowed))))
                continue
            hits, nth = narrowed, 1
        if nth < 1 or nth > len(hits):
            lost.append((order, "the-line-is-gone: its words stand %d time(s) on %s, the "
                                "place wants number %d" % (len(hits), base, nth)))
            continue
        i = hits[nth - 1]
        off, raw, base = blks[i]
        if REDACTED.search(raw):
            lost.append((order, "under-a-marker"))
            continue
        # THE ANCHORS MUST STILL RISE DOWN THE PAGE (the gate's third check).  The intake
        # already keeps only landings that do, but a page that has moved can cross two of
        # them, and then neither is a link: in doubt no link.
        if seen_at and i <= seen_at[-1][0]:
            lost.append((order, "out-of-order: it now stands at or above match %s"
                                % seen_at[-1][1]))
            continue
        seen_at.append((i, order))
        # the seventh field was the order the sides stand in on the line itself.  The
        # list no longer uses any order but the alphabet (the ruling), so nothing is
        # read off the line any more and the field is None.  Its place in the row is
        # kept: the fixer, the sidecar and the gate all read these rows by position.
        rows.append((mt.get("order"), "certain", base, off, anchor_hash(raw),
                     plain(raw).strip(), None,
                     "reader/%s" % (p.get("sure") or "sure")))
    return kind, "OK", rows, lost


# --------------------------------------------------------------------------- the list
def side_label(namemap, side):
    """one side of a match, as the registry names it.  None when any member is unknown:
    the list never prints an id (the coordinator, 28 December)."""
    names = [display(namemap, w) for w in side]
    return " & ".join(names) if names and all(names) else None


def shown_stipulation(stip, sides):
    """A BAR, NOT A WISH (the SECOND ORDER, 3).  A stipulation is shown only when it tells
    a reader what he is about to watch.  Anything that tells him how it ended is left out,
    and JUMPBUILD1V found about thirty real ones getting through the first word list --
    "Bill Fury pinned Slicer with the Last Cut", "the champion pins Edge", "(no contest)",
    "Fifteen-minute time-limit draw", "both tap out at once ... both advance".  So the bar
    is three tests, and a stipulation must pass all of them:
      - no result word anywhere in it (the list below, widened);
      - SHORT: a real stipulation is a label ("Ladder Match", "Two out of three falls"),
        not a sentence.  48 signs;
      - IT NAMES NOBODY IN THE MATCH.  A stipulation that carries a wrestler's own name is
        telling the story, not naming the rules -- which is what catches the sentences no
        word list would."""
    stip = (stip or "").strip()
    if not stip or len(stip) > 48 or RESULTY.search(stip):
        return ""
    n = norm(stip)
    for side in sides or []:
        for who in (side or []):
            w = norm(who or "")
            if len(w) >= 4 and re.search(r"(?:^|[^a-z0-9'])" + re.escape(w) + r"(?:[^a-z0-9']|$)", n):
                return ""
    return stip


def nav_html(show, namemap, tied, orders=None, fold_over=8):
    """THE NIGHT'S MATCHES, above the document.  D1085: no winner, no result, "vs." and
    never "def.".  A match with no certain tie stands in the list as plain text, so the
    card is whole and nobody lands in the wrong place.  A show with no certain tie at all
    gets no list.

    THE ORDER OF THE NAMES IS ALPHABETICAL, ALWAYS (the coordinator's ruling, 28 December).
    It used to come from the anchored line, the match's own billing -- but counted over
    343 such lines the billing puts the WINNER FIRST in 216 of them, 63 in a hundred, so
    the order was quietly telling the reader who won.  The registry's own order is worse
    still.  Alphabetical carries nothing at all, which is the whole of what D1085 asks.

    IT IS READ, so it is set in the reading font, not in the typewriter (the coordinator,
    28 December; the Janitor's D1094).  Over `fold_over` matches it is folded on a phone
    behind its own summary; the stylesheet opens it on a wider screen."""
    rows, any_link = [], False
    orders = orders or {}
    for mt in show.get("matches") or []:
        order = mt.get("order")
        raw_sides = [s for s in (mt.get("sides") or []) if s]
        sides = [side_label(namemap, s) for s in raw_sides]
        if not sides:
            # A ROW WITH NO SIDES RECORDED AT ALL is not an id waiting to leak: it is a
            # match the record knows of and has no names for (a battle royal entered as
            # one row, a card line nobody has split).  Refusing the whole list for it
            # cost 24 of the trial's 207 places their link on five shows -- a match with
            # a good place and no link is a fault (the coordinator, 28 December).  The
            # card stays whole and the row says plainly what is missing.  The note goes
            # in the stipulation's own span, which is where the gate's fourth check
            # already looks for something that is not a name.
            aid0 = tied.get(order)
            if aid0:
                # AND IT IS STILL A LINK (JUMPTABLE1V, fault 2).  Fifteen anchors on seven
                # shows were stamped and never linked, because this row was printed as
                # plain text: a mark on a page no reader can reach, and the places are
                # good ones.  The note stands inside the link, in the stipulation's own
                # span, which the gate's fourth check strips before it looks for names.
                any_link = True
                href0 = aid0 if "#" in aid0 else "#" + aid0
                rows.append('    <li><a href="%s"><span class="jump-stip">the record does '
                            'not name the wrestlers of this match</span></a></li>' % href0)
            else:
                rows.append('    <li><span class="jump-stip">the record does not name the '
                            'wrestlers of this match</span></li>')
            continue
        if not all(sides):
            return ""                     # an id would show: no list at all rather than that
        # ALPHABETICAL, ALWAYS (the coordinator's ruling, 28 December, on JUMPTABLE1V's
        # count).  The list took the order of the names from the anchored line, on the
        # ground that a billing is written before anybody wins.  Measured, that line puts
        # the WINNER FIRST 216 times in 343 -- 63 in a hundred -- so the order itself was
        # telling the reader who won, which D1085 forbids: "without the winners".  The
        # names now stand in alphabetical order whatever the record or the page says, and
        # `orders` is kept only so that nothing calling this has to change.
        # and alphabetical by the first LETTER a reader sees: a nickname in quotation
        # marks ("Top Dog" Rick Styles) would otherwise sort before every plain name,
        # which reads as no order at all.
        sides = sorted(sides, key=lambda x: (re.sub(r"^[^a-z0-9]+", "", norm(x)), norm(x)))
        label = htmllib.escape(" vs. ".join(sides))
        stip = shown_stipulation(mt.get("stipulation"),
                                 [[display(namemap, w) or w for w in s] for s in raw_sides])
        tail = ""
        if stip:
            tail = ' <span class="jump-stip">%s</span>' % htmllib.escape(stip)
        aid = tied.get(order)
        if aid:
            any_link = True
            # A NIGHT POSTED IN PARTS HAS ONE LIST AND SEVERAL PAGES (the THIRD ORDER, 2).
            # The list stands on the show's first page; a match told in part 3 is anchored
            # on part 3, and "#m4" alone would take the reader nowhere at all -- four of
            # the trial's 207 places are exactly that (uew-1996 Sunday Night Heat, parts
            # 3, 5, 6 and 7).  The fixer hands such a match its own page's name with the
            # fragment, and a link within the page is the bare fragment as before.
            href = aid if "#" in aid else "#" + aid
            rows.append('    <li><a href="%s">%s</a>%s</li>' % (href, label, tail))
        else:
            rows.append("    <li>%s%s</li>" % (label, tail))
    if not rows or not any_link:
        return ""
    return ("<!-- matchnav:start -->\n"
            '<details class="card-jumps"%s>\n'
            "<summary>The night&rsquo;s matches (%d)</summary>\n"
            "  <ol>\n%s\n  </ol>\n</details>\n"
            "<!-- matchnav:end -->\n"
            % (" open" if len(rows) <= fold_over else "", len(rows), "\n".join(rows)))


# --------------------------------------------------------------------------- the stamp
def strip_page(s):
    """every mark this rule has ever left, and nothing else.  Stamping is strip-then-write,
    which is what makes the fixer idempotent and lets a re-tie move an anchor."""
    s = NAV_BLOCK.sub("", s)
    s = LN_SPAN.sub("", s)
    return OUR_ID.sub(r"\1", s)


def stamp_page(s, anchors, nav):
    """anchors: [(offset-into-the-page, id, kind)] for THIS page.  Returns the page with the
    anchors and the list on it.  The page is stripped first, so the offsets must have been
    measured on the stripped page."""
    out = []
    last = 0
    for (at, aid, kind) in sorted(anchors, key=lambda x: x[0]):
        out.append(s[last:at])
        if kind == "element":
            m = P_OPEN.match(s, at)
            if not m:
                continue
            out.append(m.group(0))
            out.append(' id="%s"' % aid)
            last = at + len(m.group(0))
        else:
            out.append('<span class="ln" id="%s"></span>' % aid)
            last = at
    out.append(s[last:])
    s = "".join(out)
    if nav:
        spans = doc_spans(s)
        if spans:
            at = s.rfind("<div", 0, spans[0][0])
            if at >= 0:
                ls = s.rfind("\n", 0, at) + 1
                indent = s[ls:at]
                if indent.strip():          # something else shares the line: leave it be
                    ls, indent = at, ""
                block = "".join(indent + ln + "\n" for ln in nav.rstrip("\n").split("\n"))
                s = s[:ls] + block + indent + s[at:]
    return s


def read_page_anchors(s):
    """what the gate reads back: {id: [(the line's own HTML, kind)]} for every anchor ON
    the page, and the list's own hrefs.  The line of an empty anchor is the line it stands
    at the head of, from just after the mark to the newline -- which is the line exactly as
    the fixer saw it before it stamped.  THE HTML, NOT THE READER'S TEXT, because both
    sides must hash the SAME thing: anchor_hash() turns a tag into a SPACE, so a line
    carrying <b> or a cross-reference link hashes differently once the tags have been
    taken out by another hand (9 freshly stamped CSWA anchors read 'stale' when this
    returned stripped text -- lane JUMPBUILD1, caught by the gate itself).  It is also what
    lets the redaction check see a <span class="redacted"> and not only a bare marker."""
    out, links = {}, []
    for m in re.finditer(r'<a href="#(m\d+)"', s):
        links.append(m.group(1))
    for (a, b) in doc_spans(s):
        inner = s[a:b]
        for m in re.finditer(r'<span class="ln" id="(m\d+)"></span>', inner):
            nl = inner.find("\n", m.end())
            out.setdefault(m.group(1), []).append(
                (inner[m.end(): nl if nl >= 0 else len(inner)], "line"))
        for m in P_BLOCK.finditer(inner):
            mid = re.search(r'\bid="(m\d+)"', inner[m.start(): m.start(2)])
            if mid:
                out.setdefault(mid.group(1), []).append((m.group(2), "element"))
    return out, links
