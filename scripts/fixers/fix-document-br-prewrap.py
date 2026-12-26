#!/usr/bin/env python3
"""fix-document-br-prewrap (hook c597, lane BRFIX2, 2026-11-06; reworks the HELD c596 so no Usenet paragraph gap is lost;
board cards served-doc-br-prewrap 2026-10-23 and builders-document-br-newline-1106).
style.css's `.document { white-space: pre-wrap; }` (style.css line 735-736) makes a newline inside a served document a
line break, so a `<br>` immediately followed by a newline draws TWO breaks: one blank line on screen. The house form is
plain newlines inside the one `<div class="document">`, "no markup needed beyond the wrapping div itself" (docs/PROCESS.md,
"The served-page output shape"; "the words never change", CURATION #verbatim-serving). Presentation only (invariant 4).
THE RULE, one <br> run at a time (measured at HEAD f08dc02, 2026-11-06, every .document of promotions/ and memorials/;
c597-PROOF.txt has the numbers and the pages read). A run of k tags that ends at a newline:
  (1) after a line of MORE than 90 characters of text (fix-br-newline v2's paragraph-line test) that is NOT followed by a
      blank line (a line with no text: a real blank line or a '<br>'-only line) -> k+1 newlines, a real blank line: the
      SAME gap under pre-wrap, in the house form. On those lines the doubled break is the only thing drawing the paragraph
      gap: the Usenet captures lost nearly all blank lines (250 of 1,607 rspwf posts carry one), the builders joined each
      source line with '<br>\n', the reflow joined the hard wrap, and v2 kept this break ON PURPOSE; the website and
      forum text served the same way (league-of-champions, dream-wrestling-federation, pwa-pioneer, osw-online, the
      foroactivo lang= builds) shows the same shape.
  (2) on a newsgroup/usenet wing (promotions.json medium), after a > 90-character line that IS followed by a blank line ->
      also k+1 newlines (those pages render exactly as before);
  (3) any other run -> k newlines (c596's rule): a break before a blank line is the doubled one (the blank still draws
      the gap: the CC hub / forum builds' '<br>\n<br>\n' between posts, `A<br>\n<br>\nB` -> `A\n\nB`), and a break
      after a line of 90 or fewer is v2's own rule (a card row, a form field or an un-reflowed line, double-spaced by the
      builder: `A<br>\nB` -> `A\nB`, one break as the source drew it).
No paragraph gap after a > 90-character line is lost anywhere; a page whose every run is case (1) or (2) renders
exactly as it does now.
A `<br>` with text after it on the same line is a single break already and is left alone. Text outside a .document div
is never read. Markup only: no letter, entity, link or redaction span changes. Idempotent (its output carries no
<br> + newline). Supersedes fix-br-newline.py's pass (window.sh B), which then finds nothing. Refuses while a gate runs."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
import glob, html, json, re, sys
M = f'{_ROOT}'
if _live_running('scripts/gate[.]sh|[n]pm run gate', _ROOT):
    print('fix-document-br-prewrap: a gate is running — skipped'); sys.exit(0)
OPEN = re.compile(r'<div\b[^>]*\bclass\s*=\s*"([^"]*)"[^>]*>', re.I)
DIVTAG = re.compile(r'<(/?)div\b[^>]*>', re.I)
RUN = re.compile(r'((?:<br\s*/?>[ \t]*)+)(?=\r?\n)', re.I)
BR = re.compile(r'<br\s*/?>', re.I)
TEST = re.compile(r'<br\s*/?>[ \t]*\r?\n', re.I)
TAG = re.compile(r'<[^>]+>')
LIMIT = 90                                          # fix-br-newline v2's paragraph-line test, unchanged
USENET_MEDIA = ('newsgroup', 'usenet')

def doc_spans(s):
    """(start, end) of every .document div's INNER text, matched by div depth; a nested one inside another is dropped"""
    out = []; last = 0
    for m in OPEN.finditer(s):
        if 'document' not in m.group(1).split(): continue
        if m.end() < last: continue
        depth = 1
        for t in DIVTAG.finditer(s, m.end()):
            depth += -1 if t.group(1) else 1
            if depth == 0:
                out.append((m.end(), t.start())); last = t.start(); break
    return out

def line_text(s, end):
    """the visible text of the line that ends at index `end` (tags stripped, entities decoded, trimmed)"""
    a = s.rfind('\n', 0, end) + 1
    return html.unescape(TAG.sub('', s[a:end])).strip()

def next_is_blank(body, end):
    """True when the line after the newline at `end` (the newline that closes a <br> run) carries no text"""
    j = end + (2 if body.startswith('\r\n', end) else 1)
    k = body.find('\n', j)
    nxt = body[j:] if k < 0 else body[j:k]
    return k >= 0 and html.unescape(TAG.sub('', nxt)).strip() == ''

def fix_text(s, usenet=False):
    """returns (new_text, tags_folded, runs_kept_as_blank_line, runs_folded_to_k)"""
    spans = doc_spans(s)
    if not spans: return s, 0, 0, 0
    parts = []; last = 0; n = kept = folded = 0
    for a, b in spans:
        body = s[a:b]
        if not TEST.search(body): continue
        def sub(m):
            nonlocal n, kept, folded
            k = len(BR.findall(m.group(1))); n += k
            if len(line_text(body, m.start())) > LIMIT and (usenet or not next_is_blank(body, m.end())):
                kept += 1
                return '\n' * k                     # + the newline after the run: k+1 breaks, the gap as drawn now
            folded += 1
            return '\n' * (k - 1)                   # + the newline after the run: k breaks in all
        parts.append(s[last:a]); parts.append(RUN.sub(sub, body)); last = b
    if not n: return s, 0, 0, 0
    parts.append(s[last:])
    return ''.join(parts), n, kept, folded

_MEDIA = None
def medium_of(path):
    """the wing's promotions.json medium ('' for memorials or a wing not in promotions.json)"""
    global _MEDIA
    if _MEDIA is None:
        _MEDIA = {}
        try:
            for p in json.load(open(f'{M}/data/promotions.json', encoding='utf-8')).get('promotions', []):
                if isinstance(p, dict) and p.get('id'): _MEDIA[p['id']] = (p.get('medium') or '').strip().lower()
        except (OSError, ValueError):
            pass
    rel = _os.path.relpath(path, M).split(_os.sep)
    return _MEDIA.get(rel[1], '') if len(rel) > 2 and rel[0] == 'promotions' else ''

def pages():
    for pat in ('promotions/*/*/*.html', 'promotions/*/*.html', 'memorials/*/*.html', 'memorials/*.html'):
        yield from glob.glob(f'{M}/{pat}')

if __name__ == '__main__':
    pg = 0; fixed = 0; same = 0
    for p in pages():
        s = open(p, encoding='utf-8', errors='surrogateescape').read()
        if 'document' not in s or not TEST.search(s): continue
        t, n, kept, folded = fix_text(s, medium_of(p) in USENET_MEDIA)
        if n:
            open(p, 'w', encoding='utf-8', errors='surrogateescape').write(t); pg += 1; fixed += n; same += folded == 0
    print(f'fix-document-br-prewrap: pages {pg} ({same} render exactly as before) | <br> + newline folded {fixed}')
