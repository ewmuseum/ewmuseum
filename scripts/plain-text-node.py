#!/usr/bin/env python3
"""plain-text-node.py -- IS THIS CREDIT IN PLAIN PAGE TEXT? (lane KSTAND1, 2026-12-29)

THE ONE QUESTION, and the whole of it. privacy-check.mjs's rule-K standing arm (lane KSTAND1) may
read a credit as ALREADY PUBLISHED only where a reader of the page at HEAD could actually see it.
Three rounds of this lane answered that with a list of hiding shapes and then with a hand-written tag
walk, and reader KSTAND1V walked through both: a `</div>` inside a <script> or a <textarea>, a close
tag the browser ignores inside a table cell, text inside a tag, a quote never closed. THE
COORDINATOR'S RULING, 2026-12-29: a hand-made walker is not how a browser reads a page, so stop, and
let A REAL HTML5 PARSER answer it. html5lib stands in the system python's own dist-packages; nothing
is fetched and nothing is vendored.

HOW IT IS ASKED. The page's bytes AT HEAD arrive on stdin -- data, never code. argv carries the
credit's own text. The answer is one line on stdout:
    PLAIN                      a text node holds this credit and nothing hiding stands above it
    NOTPLAIN <why>             it does not, or something above it hides
    ERROR <why>                the question could not be answered at all
and the exit code is 0 for PLAIN, 1 for NOTPLAIN, 2 for ERROR. THE CALLER TREATS EVERYTHING THAT IS
NOT A CLEAN `PLAIN` -- NOTPLAIN, ERROR, a crash, a timeout, a missing html5lib -- AS NOT STANDING,
which is the old hard rule and a red the museum can answer by looking at the page.

WHAT COUNTS AS HIDING, on any ancestor of the text node:
  (a) a `hidden` attribute IN ANY FORM. The parser has already normalised them, so hidden, hidden="",
      hidden="hidden", HIDDEN and hidden="until-found" are one thing here.
  (b) ANY `style` attribute at all, whatever it says. Not a list of declarations: the list is what
      failed twice.
  (c) an element whose content a reader does not read as page text: the coordinator's own list, plus
      the rest of the fallback-content family, which is the same kind. Note that the parser makes
      <script>, <style>, <textarea> and <title> RAW TEXT by itself, so the reader's F1k is answered
      by the parser and not by this list.
  (d) a class, an id or a tag that THE MUSEUM'S OWN STYLESHEET hides. Read out of style.css at run
      time -- never a baked copy, so it cannot go stale -- taking only the SUBJECT of each rule that
      hides: the element the declaration actually hides, never an ancestor and never a :has()/:not()
      qualifier. This answers the reader's F1n(i), which was that ids were not read.
  (e) THE PAGE'S OWN STYLESHEET. A page carrying a <style> block, or a <link rel=stylesheet> to
      anything but the museum's own sheet, clears NOTHING: its CSS is not read here and doubt is not
      standing. That is the coordinator's own simplest answer to the reader's F1n(ii).
  (f) AN ELEMENT NAME THE MUSEUM'S PAGES NEVER USE. KEPT from the walker's own clause (c) although
      the ruling's list does not name it, and SAID SO HERE so it can be struck in a line: with a real
      parser an unknown element renders its text, so this is conservatism and not correctness. The
      vocabulary was measured over all 108,778 served pages (tagvocab.mjs). Pass --no-vocab to drop it.

Run:  python3 -B -I plain-text-node.py <the credit> [--css <style.css>] [--no-vocab] < page.html
"""
import os
import re
import sys

OK, NO, ERR = 0, 1, 2


def out(code, word, why=""):
    sys.stdout.write(word + (" " + why if why else "") + "\n")
    raise SystemExit(code)


# (c) the elements whose content is not page text
HIDE_ELEMS = frozenset((
    "script style template noscript iframe object svg math select textarea title head dialog "
    "video audio canvas embed applet frame frameset noframes param source track map area "
    "datalist optgroup option meta link base col colgroup rp").split())
# (f) the measured vocabulary (tagvocab.mjs, 108,778 served pages, 146 names)
PLAIN_ELEMS = frozenset((
    "a acting align also another asai aside b bang beep big blam blang blanggggggg bleep blockquote "
    "body br butler c camera caption ccllaannkk center chuckles chuckling clang code cough coughing "
    "craasshhhh crassshhhhhhhh dd details diana ding div dl dt em embed fade font footer form "
    "frankensteiner gag groan h1 h2 h3 h4 h5 h6 half-nelson he head header heavy hell holds hr html "
    "http: i img iminds input interrupting inverted jayla jobbo johnny just kee-rash kraaashhh left li "
    "link locutus main making marquee meta moments more nav night ol one opens p path pause pauses "
    "pccw points pre rect release ruf s script shock shooting sigh small smirking snicker snifffffffff "
    "somersault span standing strike strong suddenly summary sup svg table tank tbody td textarea th "
    "the thead thuddddddd thwack thwwwaaaaaaccckkkkk-klannnnnnggggg title tr tt "
    "tttthhhhwwwwaaaaaaaaaaaaaacckkkk turning u ul use waving whack wheeze within zzzzzzzttt "
    "zzzzzzzzttt zzzzzzzzzzttt zzzzzzzzzzttttt").split())

HIDES = (
    re.compile(r"(^|[;{\s])display\s*:\s*none", re.I),
    re.compile(r"(^|[;{\s])visibility\s*:\s*hidden", re.I),
    re.compile(r"(^|[;{\s])font-size\s*:\s*0(\D|$)", re.I),
    re.compile(r"(^|[;{\s])opacity\s*:\s*0(\D|$)", re.I),
    re.compile(r"(^|[;{\s])clip\s*:\s*rect\(\s*0[\s,]+0[\s,]+0[\s,]+0\s*\)", re.I),
    re.compile(r"(^|[;{\s])clip-path\s*:\s*inset\(\s*50%\s*\)", re.I),
    re.compile(r"(^|[;{\s])(?:left|top)\s*:\s*-\s*(?:[1-9][0-9]{2,}|9999)", re.I),
    re.compile(r"(^|[;{\s])height\s*:\s*1px[\s\S]{0,200}?(^|[;{\s])overflow\s*:\s*hidden", re.I),
)
RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
QUAL = re.compile(r":(?:has|not)\((?:[^()]|\([^()]*\))*\)", re.I)


def css_hiders(path):
    """the classes, ids and tags museum/style.css hides, by the SUBJECT of each hiding rule"""
    classes, ids, tags = set(), set(), set()
    with open(path, encoding="utf-8", errors="replace") as fh:
        css = re.sub(r"/\*[\s\S]*?\*/", " ", fh.read())
    for m in RULE.finditer(css):
        sel, body = m.group(1).strip(), m.group(2)
        if not sel or sel.startswith("@"):
            continue
        if not any(h.search(body) for h in HIDES):
            continue
        for part in sel.split(","):
            s = part.strip()
            if not s:
                continue
            depth, cut = 0, 0
            for i, c in enumerate(s):
                if c in "[(":
                    depth += 1
                elif c in "])":
                    depth -= 1
                elif depth == 0 and c in " >+~":
                    cut = i + 1
            subj = s[cut:].strip()
            if not subj or "::" in subj:
                continue
            probe = QUAL.sub(" ", subj)
            for c in re.findall(r"\.([A-Za-z_][A-Za-z0-9_-]*)", probe):
                classes.add(c.lower())
            for c in re.findall(r"#([A-Za-z_][A-Za-z0-9_-]*)", probe):
                ids.add(c.lower())
            for a in re.findall(r"\[([A-Za-z_][A-Za-z0-9_-]*)", probe):
                classes.add("[" + a.lower())
            bare = re.match(r"^([A-Za-z][A-Za-z0-9-]*)(?![-A-Za-z0-9])", probe)
            if bare and not re.search(r"[.#\[]", probe):
                tags.add(bare.group(1).lower())
    return classes, ids, tags


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def main():
    argv = sys.argv[1:]
    use_vocab = True
    css_path = None
    want_line = ""
    rest = []
    i = 0
    while i < len(argv):
        if argv[i] == "--no-vocab":
            use_vocab = False
        elif argv[i] == "--css" and i + 1 < len(argv):
            i += 1
            css_path = argv[i]
        elif argv[i] == "--line" and i + 1 < len(argv):
            i += 1
            want_line = norm(argv[i])
        else:
            rest.append(argv[i])
        i += 1
    if len(rest) != 1 or not rest[0].strip():
        out(ERR, "ERROR", "usage: plain-text-node.py <the credit> [--line <the credit's own line>]"
                          " [--css <style.css>] [--no-vocab] < page")
    want = norm(rest[0])
    # the line must really be the credit's own: a caller that passes one without the name in it
    # is asking a question nobody can answer, and a guess is not an answer.
    if want_line and want not in want_line:
        out(ERR, "ERROR", "the line given does not carry the credit")
    if css_path is None:
        css_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "style.css")
    try:
        import html5lib
    except Exception as e:                                   # noqa: BLE001
        out(ERR, "ERROR", "html5lib could not be imported (%s)" % type(e).__name__)
    try:
        raw = sys.stdin.buffer.read()
    except Exception as e:                                   # noqa: BLE001
        out(ERR, "ERROR", "the page could not be read (%s)" % type(e).__name__)
    try:
        classes, ids, tags = css_hiders(css_path)
    except Exception as e:                                   # noqa: BLE001
        out(ERR, "ERROR", "the stylesheet could not be read (%s)" % type(e).__name__)
    try:
        doc = html5lib.parse(raw, treebuilder="etree", namespaceHTMLElements=False)
    except Exception as e:                                   # noqa: BLE001
        out(ERR, "ERROR", "html5lib could not parse the page (%s)" % type(e).__name__)

    def tagname(el):
        t = el.tag
        if not isinstance(t, str):
            return ""
        return t.rsplit("}", 1)[-1].lower()

    # (e) the page's own stylesheet: then nothing clears
    for el in doc.iter():
        t = tagname(el)
        if t == "style":
            out(NO, "NOTPLAIN", "the page carries a <style> block of its own")
        if t == "link":
            rel = norm(el.get("rel", "")).lower()
            href = norm(el.get("href", ""))
            if "stylesheet" in rel and not re.match(r"^/style\.css(\?|$)", href):
                out(NO, "NOTPLAIN", "the page links a stylesheet that is not the museum's own")

    def hides(el):
        t = tagname(el)
        if t in HIDE_ELEMS:
            return "<%s>" % t
        if use_vocab and t and t not in PLAIN_ELEMS:
            return "an element name the museum's pages never use"
        for k in el.keys():
            kl = k.rsplit("}", 1)[-1].lower()
            if kl == "hidden":
                return "a hidden attribute"
            if kl == "style":
                return "a style attribute"
            if "[" + kl in classes:
                return "an attribute the museum's stylesheet hides"
        for tok in norm(el.get("class", "")).lower().split():
            if tok in classes:
                return "a class the museum's stylesheet hides"
        if norm(el.get("id", "")).lower() in ids and el.get("id"):
            return "an id the museum's stylesheet hides"
        if t in tags:
            return "a tag the museum's stylesheet hides"
        return None

    # F1o (reader KSTAND1V, round 5): THE CREDIT'S OWN LINE, NOT THE NAME ANYWHERE ON THE PAGE.
    # Asked about the name alone, this answered PLAIN whenever that name stood in any unhidden text
    # node of the page -- so a credit HIDDEN at HEAD was read as standing merely because the same
    # person is named in the story below it, which reopens the story-only case the rule exists to
    # keep hard. The caller now passes the HEAD LINE the credit sits on (--line, the gate's own plain
    # view of it), and a match must be ON THAT LINE: the text node holds the name, and some ancestor
    # of that node holds the WHOLE LINE in its own text. That ancestor test identifies the line; it
    # is not a second visibility test, because the chain down to the text node has already been
    # judged. THE TEXT NODE ITSELF must hold the line: reaching up the ancestors defeats it,
    # because <body>'s own text holds every line of the page, the hidden ones included -- which
    # is the fault over again by another road. Without --line the old question is asked, which
    # no caller does.
    def on_its_line(text):
        return (not want_line) or (want_line in norm(text))

    found = False

    def walk(el, chain):
        nonlocal found
        if found:
            return
        # A COMMENT IS NOT A TEXT NODE. ElementTree gives a comment (and a processing instruction) a
        # tag that is not a string, and its .text is the comment's own words -- which a reader never
        # sees. Reading that as page text is how a credit commented out at HEAD came back PLAIN.
        # Its .tail is the parent's content and is judged by the parent's own chain, below.
        is_el = isinstance(el.tag, str)
        why = hides(el) if is_el else "a comment"
        here = chain + [why] if why else chain
        if is_el and el.text and want in norm(el.text) and not here and on_its_line(el.text):
            found = True
            return
        for ch in list(el):
            walk(ch, here)
            if found:
                return
            # a tail belongs to THIS element's content, not the child's
            if ch.tail and want in norm(ch.tail) and not here and on_its_line(ch.tail):
                found = True
                return

    sys.setrecursionlimit(20000)
    try:
        walk(doc, [])
    except RecursionError:
        out(ERR, "ERROR", "the page nests deeper than this check will walk")
    except Exception as e:                                   # noqa: BLE001
        out(ERR, "ERROR", "the walk failed (%s)" % type(e).__name__)
    if found:
        out(OK, "PLAIN")
    out(NO, "NOTPLAIN", "no text node holds this credit, on its own line, with nothing hiding above it"
        if want_line else "no text node holds this credit with nothing hiding above it")


if __name__ == "__main__":
    main()
