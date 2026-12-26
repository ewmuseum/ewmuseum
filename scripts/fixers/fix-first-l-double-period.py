#!/usr/bin/env python3
"""Standing preflight fixer (hook c579, lane FIRSTLDOT2, 2026-11-03 by date; finding of lane FIRSTLDOT1, the workshop's desk/firstl-dot-1103/NOTES.md).
The First L. reducer used to leave the page's own sentence period after its reduced span, so a served page printed a
doubled mark: <span class="name-shortened">Ben D.</span>. (843 hits on 624 pages at museum HEAD a4a3f2bc874). The doubled
mark is our reducer's artifact, not the writer's text: this removes the stray period after the span and restores the
page's own single period.
Replaces exactly (<span class="name-shortened">[^<]{1,96}\\.)</span>\\.(?!\\.) with \\1</span> in served HTML under promotions/
and nothing else. "..." (a real ellipsis) is never touched; a plain-text 'Firstname X..' (no span) is never touched.
Standing, so a wave that lands later with the old reducer's shape is fixed at the next preflight. References only,
idempotent (a no-op once fixed). Bytes are read and written as they stand (no newline translation)."""
import os, re, sys
_ROOT = os.environ.get('MUSEUM_ROOT') or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAT = re.compile(r'(<span class="name-shortened">[^<]{1,96}\.)</span>\.(?!\.)')
hits = pages = 0
for dp, dn, fn in os.walk(os.path.join(_ROOT, 'promotions')):
    for n in fn:
        if not n.endswith('.html'): continue
        p = os.path.join(dp, n)
        if os.path.islink(p): continue
        try:
            with open(p, encoding='utf-8', newline='') as fh: s = fh.read()
        except UnicodeDecodeError: continue
        if '</span>.' not in s: continue
        t, k = PAT.subn(r'\1</span>', s)
        if k:
            tmp = p + '.c579new'
            with open(tmp, 'w', encoding='utf-8', newline='') as fh: fh.write(t)
            os.chmod(tmp, os.stat(p).st_mode & 0o7777); os.replace(tmp, p)
            hits += k; pages += 1
print(f'fix-first-l-double-period: {hits} doubled period(s) removed on {pages} page(s)')
