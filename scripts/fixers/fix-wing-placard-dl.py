#!/usr/bin/env python3
"""fix-wing-placard-dl (hook c210, 2026-10-09; the Janitor's D466 "fix the launch list" -> finding C13 of the
adversarial review of 2026-10-09, "render the placard as a dl"). A wing's landing-page placard was ONE paragraph of
`<span class="k">Label</span> &nbsp; value<br>` rows, so a screen reader read the whole placard as a single run-on
line. This fixer turns that one paragraph into a definition list -- `<dl class="meta">`, with a
`<dt class="k">Label</dt><dd>value</dd>` pair per row -- inside the wing's own `<div class="placard">`, and nowhere
else.

THE MIXED SHAPE (hook c312, 2026-10-12; the Janitor: "why is the CWL's placard formatting broken, and how widespread
is this?"). 35 wings added 10-09..10-12 (cwl-2001, epic-2001, osf-2003, pwa-2011, mbwf-1992, rspwf-parody-1994,
vw-sacramento-2003, ywa-2010 ...) carry BOTH shapes at once: their hand-written page opened `<p class="meta">`, and
stamp-promotion-headers.mjs then wrote its own `<dt class="k">/<dd>` rows into the markers inside that paragraph. The
browser closes the `<p>` at the first `<dt>`, so those rows sit outside any list, `.placard dl.meta` never applies, the
two rows still in the old shape (Full name, Depth) render as loose inline text, and the paragraph's own `</p>` is left
stray. This fixer's first cut read a row as "everything from one `<span class="k">` to the next", which on a mixed
placard swallowed whole marker blocks into one `<dd>` (`<dd>...<br>...<dt>...</dd></dd>`) while its visible-text check
still passed. It reads ROWS now, not spans: an existing `<dt class="k">`/`<dd>` pair, a marker comment and an
old-shape span each END the row before them, so a value can never swallow the row after it.

WHAT IT TOUCHES: museum/promotions/*/index.html, the `<p class="meta">`/`<dl class="meta">` that sits directly inside
that page's `<div class="placard">` (one per wing page). The museum's other `<p class="meta">` and `<ul class="meta">`
placards -- character, title, award, figure, show and document pages, all stamped by cross-reference.mjs -- are a
different page type's markup and are not in this fixer's region at all. No prose, no caption, no epitaph, nothing
outside that one element.

NOT A WORD CHANGES. Per old-shape row: `<span class="k">` becomes `<dt class="k">`, the ` &nbsp; ` gap between label
and value is dropped (style.css's `.placard dl.meta dt::after` supplies it now, so the rendered gap is the same two
spaces), the value is wrapped in `<dd>` byte for byte, and the `<br>` that ENDED the row is dropped (the row break is
`.placard dl.meta dd + dt::before` now). A `<br>` INSIDE a value -- a hand-written multi-line row -- stays exactly
where it is, inside the `<dd>`. Rows already in the dt/dd shape are copied untouched, and the marker comments the
generator stamps between rows keep their places, so every row stays in the correct-shape order it is already in
(wingyears, wingfullname, wingscale, wingmedium, wingdiscipline, winglocation, wingfandom, winghousestyle, wingplay,
wingtier, then the wing's own hand rows).

MARKERS ARE NEVER MOVED OR MINTED. An old-shape row INSIDE a marker pair is converted in place like any other row
(hook c360, 2026-10-15). The first cut refused the whole page over one ("an old-shape row sits inside the wingyears
marker"), and that is why promotions/cdc-ose-2003/index.html -- minted by wave-ACC-OSE-CDC-1-1015 with its Ran,
Medium, Form and Tier rows written INSIDE the stamper's own marker pairs -- served a broken placard from the moment
it landed: this fixer left the whole page alone, and only a later gate's stamp-promotion-headers.mjs rewrote those
regions. Converting such a row is safe because that stamper never reads what is inside a marker region: it replaces
the region whole from the registry on every run (its own `current.replace(re, () => block)`), and the dt/dd pair
written here is byte for byte the shape it writes there itself. So the placard is one valid list the moment it lands,
and the next stamp comes out the same either way. A mixed page's "Full name" row sits in the wingfullname slot with no
wingfullname marker around it, and it stays unmarked here on purpose: on 25 of the 32 such wings the registry `name`
already contains the full name, so the stamper's own containment rule renders that slot EMPTY -- minting the marker
would delete a served row on the next gate. That gap is a registry question for the desk, not a formatting fix.

ITS OWN CHECK IS THE ROW LIST, not the visible text. Before and after, the placard is read as an ordered list of
(label, value html) rows; the conversion must leave that list identical -- same length, same labels in the same order,
each value byte-identical -- and the result must be strictly alternating dt/dd pairs with no `<span class="k">`, no
`<p class="meta">` and no nested `<dd>` left. The whole-placard visible text is compared too, as a belt. A page that
fails any check is left exactly as it was and named in the output.

IDEMPOTENT, so it is a standing fixer (scripts/fixers/ORDER.txt, with the page-cleanup fixers, before
gen-wing-index.py -- which already BORN-writes the dl shape) and not a one-shot: a placard that is already a
`<dl class="meta">` of dt/dd rows is skipped, and a wing page that arrives later in the old or the mixed shape (a
landed wave's own delta, a wing bootstrapped by hand) is healed by the next preflight.

Refuses to run while a gate is working, like every other standing fixer here.
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import glob, re, sys, html

M = f'{_ROOT}'
if _live_running('scripts/gate[.]sh|[n]pm run gate', _ROOT):
    print('fix-wing-placard-dl: a gate is running -- skipped'); sys.exit(0)

# The wing placard, and only the wing placard: the label the page carries, then its one meta block (paragraph or list).
PLACARD_RE = re.compile(
    r'(<div class="placard">\s*<span class="placard-label">Placard</span>\s*)'
    r'<(p|dl) class="meta">(.*?)</\2>(\s*</div>)', re.S)
# The three things that can start inside a placard. Each one ENDS the row before it, which is what keeps an old-shape
# row's value from swallowing the marker block or the dt/dd pair that follows it (the c210 nesting bug).
TOKEN_RE = re.compile(
    r'(?P<marker><!--\s*(?P<mname>[A-Za-z0-9_:-]+?):(?P<mside>start|end)\s*-->)'
    r'|(?P<pair><dt class="k">(?P<plabel>.*?)</dt>\s*<dd>(?P<pvalue>.*?)</dd>)'
    r'|(?P<old><span class="k">(?P<olabel>.*?)</span>)', re.S)
GAP_RE = re.compile(r'\A\s*&nbsp;\s*', re.S)
TAGS = re.compile(r'<[^>]+>')
# the dt/dd skeleton of a converted placard, for the strict-alternation check
SKEL_RE = re.compile(r'</?d[td]\b[^>]*>')


def visible(s):
    """The words a visitor reads, whitespace collapsed -- a `<br>` reads as a space either way."""
    return ' '.join(html.unescape(TAGS.sub(' ', s)).split())


def read_rows(inner):
    """One placard's inner html -> (rows, cuts, why).

    rows: [(label, value_html)] in document order, old-shape and dt/dd rows alike.
    cuts: [(start, end, label, value_html)] for the old-shape rows only -- the exact span to replace,
          ending where the row's own value ends (its trailing `<br>` and whitespace are not in it).
    why:  None, or the reason this placard is not understood (rows/cuts are then None).
    """
    toks = list(TOKEN_RE.finditer(inner))
    rows, cuts, open_marker = [], [], None
    for i, m in enumerate(toks):
        nxt = toks[i + 1].start() if i + 1 < len(toks) else len(inner)
        if m.group('marker'):
            if m.group('mside') == 'start':
                if open_marker:
                    return None, None, 'marker %s:start inside %s' % (m.group('mname'), open_marker)
                open_marker = m.group('mname')
            else:
                if open_marker != m.group('mname'):
                    return None, None, 'marker %s:end does not close %s' % (m.group('mname'), open_marker)
                open_marker = None
            continue
        if m.group('pair'):
            rows.append((m.group('plabel'), m.group('pvalue')))
            continue
        # an old-shape row: `<span class="k">Label</span> &nbsp; value<br>`
        # One inside a marker pair is converted in place too (hook c360): the stamper replaces a marker region
        # whole from the registry and never reads what is in it, so the dt/dd pair written here is the shape it
        # writes there itself. See this file's own MARKERS ARE NEVER MOVED OR MINTED note.
        seg = inner[m.end():nxt]
        gap = GAP_RE.match(seg)
        if not gap:
            return None, None, 'an old-shape row has no " &nbsp; " gap after its label'
        body = seg[gap.end():]
        value = body.rstrip()
        end = m.end() + gap.end() + len(value)
        if value.endswith('<br>'):
            value = value[:-len('<br>')].rstrip()
        elif nxt != len(inner):
            return None, None, 'an old-shape row does not end in <br>'
        if not value.strip():
            return None, None, 'an old-shape row has an empty value'
        rows.append((m.group('olabel'), value))
        cuts.append((m.start(), end, m.group('olabel'), value))
    return rows, cuts, None


def convert(inner, rows, cuts):
    """The same placard with every old-shape row rewritten as a dt/dd pair, in place."""
    out, at = [], 0
    for start, end, label, value in cuts:
        out.append(inner[at:start])
        out.append('<dt class="k">%s</dt><dd>%s</dd>' % (label, value))
        at = end
    out.append(inner[at:])
    return ''.join(out)


def well_formed(inner, rows):
    """The converted placard: strict dt/dd alternation, one pair per row, nothing of the old shape left."""
    if '<span class="k">' in inner:
        return 'a label span survived the conversion'
    if '<p class="meta">' in inner or '</p>' in inner:
        return 'a paragraph survived the conversion'
    skel = SKEL_RE.findall(inner)
    want = []
    for _ in rows:
        want += ['<dt class="k">', '</dt>', '<dd>', '</dd>']
    if skel != want:
        return 'the dt/dd skeleton is not %d strictly alternating pair(s) (%s)' % (len(rows), ' '.join(skel[:12]))
    return None


placards = done = already = nothing = 0
refused, notes = [], []
for p in sorted(glob.glob(f'{M}/promotions/*/index.html')):
    s = open(p, encoding='utf-8', errors='surrogateescape').read()
    hits = list(PLACARD_RE.finditer(s))
    if not hits:
        nothing += 1
        continue
    placards += 1
    if len(hits) != 1:
        refused.append((p, 'more than one wing placard on the page')); continue
    m = hits[0]
    inner = m.group(3)
    rows, cuts, why = read_rows(inner)
    if why:
        refused.append((p, why)); continue
    if not rows:
        refused.append((p, 'no placard rows found')); continue
    if m.group(2) == 'dl' and not cuts:
        already += 1; continue                      # already the settled shape -- untouched, every run
    new_inner = convert(inner, rows, cuts)
    # the close sits on its own line at the placard's own indent, like every correct wing's `</dl>`
    if not re.search(r'\n[ \t]*\Z', new_inner):
        pad = re.search(r'(\n[ \t]*)\Z', m.group(1))
        new_inner += pad.group(1) if pad else '\n    '
    bad = well_formed(new_inner, rows)
    if bad:
        refused.append((p, bad)); continue
    after, after_cuts, after_why = read_rows(new_inner)
    if after_why:
        refused.append((p, 'the converted placard does not read back (%s)' % after_why)); continue
    if after_cuts:
        refused.append((p, 'an old-shape row survived the conversion')); continue
    if [r[0] for r in after] != [r[0] for r in rows]:
        refused.append((p, 'the row labels or their order would change: %s -> %s'
                        % ([r[0] for r in rows], [r[0] for r in after]))); continue
    for (lb, bv), (la, av) in zip(rows, after):
        if bv != av:
            refused.append((p, 'the value of row "%s" would change' % lb)); break
    else:
        if visible(new_inner) != visible(inner):
            refused.append((p, 'the visible text would change')); continue
        labels = [r[0] for r in rows]
        dupes = sorted({l for l in labels if labels.count(l) > 1})
        if dupes:
            notes.append((p, 'two rows share a label: %s (carried over as they are)' % ', '.join(dupes)))
        block = m.group(1) + '<dl class="meta">' + new_inner + '</dl>' + m.group(4)
        open(p, 'w', encoding='utf-8', errors='surrogateescape').write(s[:m.start()] + block + s[m.end():])
        done += 1

print('fix-wing-placard-dl: wing placards %d | converted %d | already a list %d | pages with no placard %d | not understood %d'
      % (placards, done, already, nothing, len(refused)))
for p, why in notes:
    print('fix-wing-placard-dl: NOTE %s -- %s' % (p, why))
for p, why in refused:
    print('fix-wing-placard-dl: LEFT ALONE %s -- %s' % (p, why))
sys.exit(1 if refused else 0)
