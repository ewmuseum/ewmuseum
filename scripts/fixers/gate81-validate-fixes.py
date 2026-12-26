#!/usr/bin/env python3
"""Gate 81 validate classes: served pages with empty hrefs or forum-relative hrefs (/fwc/…, index.php?…) copied from the source
— unwrap the anchor, keeping its text; data-doc-class values outside the v109(a) enum ("site") become "other". Museum pages
under promotions/ + the wave copies. Idempotent; gate-free window only."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import re, glob, subprocess, sys
M = f'{_ROOT}'; A = f'{_WORKSHOP}'
if _live_running("scripts/gate[.]sh", _ROOT): sys.exit("REFUSED: a gate is running")
ENUM = {'card','rp','roster','rules','news','staff','credits','guestbook','board','column','other','machine-translation'}
# empty, forum-relative (/fwc/…, index.php…, showthread.php…, ?…, #…) or any scheme-less, non-rooted href copied from the source.
# (2026-10-05, coordinator) never the chrome's own skip-link (href="#main-content", hook c78): unwrapping it on ~59k pages each
# preflight, only for the gate's chrome step to restore it, cost ~118k page writes a cycle since window 258.
bad = re.compile(r'<a\b(?![^>]*\bclass="skip-link")[^>]*\bhref="(?:|/fwc/[^"]*|index\.php[^"]*|/index\.php[^"]*|\?[^"]*|#[^"]*|(?![a-z]+:|/|mailto:)[^"]+)"[^>]*>(.*?)</a>', re.S)
# forum chrome images with relative src (quote icons, view-post buttons) are not part of the document
badimg = re.compile(r'<img\b[^>]*\bsrc="(?![a-z]+:|/|data:)[^"]*"[^>]*/?>', re.I)
cls = re.compile(r'data-doc-class="([a-z-]+)"')
# --- GATE81 NO-CHANGE MEMO (hook c770, lane FIXSCOPE7) ---
# READ ONLY WHAT CHANGED.  This step used to open every served page under museum/promotions/*/*/ and
# every page of every unlanded wave's delta, every preflight, and run three regexes over each:
# 2,512 s across cycles 849-869 (32 runs, mean 79 s, peak 280 s), for a tree where a few thousand
# pages change in a week.
#
# THE STEP IS A PURE FUNCTION OF THE FILE'S BYTES: the three regexes and the ENUM are literals in
# this file, and nothing else is read.  A page whose bytes produce no change (s3 == s) contributes
# NOTHING -- no write, and nothing to n or k (c > 0 implies s2 != s, since every branch of `bad` and
# `badimg` shortens the text, so a page that is not rewritten cannot have added to either counter).
# Those pages, and only those, are memoised by size and mtime_ns and skipped unread; every new,
# changed or once-rewritten page is read and processed exactly as before.  stdout and every written
# byte are what a full run produces.
#
# ANY DOUBT IS A FULL RUN: no memo, a header that is not this version, a signature that is not the
# md5 of THIS FILE's source (so any edit to any rule here re-reads the whole tree), another museum or
# workshop root, a line that does not parse, or any exception at all.  Per file, an entry is used
# only when size AND mtime_ns both match.  The memo is written once, atomically, at the END of a
# completed run, holding only the no-change files that run walked.  Every line about it goes to
# STDERR: stdout is unchanged.
import gzip as _gzip
import hashlib as _hashlib
MEMO_HEAD = '# c770 gate81-validate-fixes no-change memo v1'
MEMO_PATH = _os.environ.get('GATE81_NOCHANGE_MEMO') or f'{_SCRATCH}/gate81-validate-fixes.memo.gz'
def _memo_sig():
    try:
        with open(_os.path.abspath(__file__), 'rb') as fh: return _hashlib.md5(fh.read()).hexdigest()
    except Exception: return ''
MEMO_SIG = _memo_sig()
_memo = {}          # path -> (size, mtime_ns) of a file this step left untouched
_memo_out = {}      # what THIS run walked and left untouched; written at the end
_MEMO_HIT = [0, 0]  # replayed, read
def _memo_load():
    """Fill _memo, or return the reason every page is read instead."""
    if not MEMO_SIG: return 'this file could not be hashed'
    try:
        with _gzip.open(MEMO_PATH, 'rt', encoding='utf-8', newline='\n') as fh:
            if fh.readline().rstrip('\n') != MEMO_HEAD: return 'another memo version'
            h = fh.readline().rstrip('\n').split('\t')
            if len(h) != 7 or h[0] != 'sig' or h[1] != MEMO_SIG: return 'the fixer changed since the memo'
            if h[3] != M or h[5] != A: return 'the memo was written for other roots'
            for line in fh:
                p = line.rstrip('\n').split('\t')
                if not p[0]: continue
                if p[0] != 'F' or len(p) != 4: return 'a memo line is not an F row'
                _memo[p[1]] = (int(p[2]), int(p[3]))
    except FileNotFoundError: return 'no memo yet'
    except Exception as e: return f'the memo could not be read ({e})'
    return ''
MEMO_WHY = _memo_load()
MEMO_OK = not MEMO_WHY
if MEMO_WHY: print(f'  gate81 no-change memo: every page is read -- {MEMO_WHY} ({MEMO_PATH})', file=sys.stderr)
def _memo_save():
    if not MEMO_SIG: return
    try:
        _os.makedirs(_os.path.dirname(MEMO_PATH), exist_ok=True)
        tmp = MEMO_PATH + '.c770.new'
        with _gzip.open(tmp, 'wt', encoding='utf-8', compresslevel=1, newline='\n') as fh:
            fh.write(MEMO_HEAD + '\n')
            fh.write('\t'.join(['sig', MEMO_SIG, 'museum', M, 'workshop', A, str(len(_memo_out))]) + '\n')
            for _p in sorted(_memo_out):
                fh.write('F\t%s\t%d\t%d\n' % (_p, _memo_out[_p][0], _memo_out[_p][1]))
        _os.replace(tmp, MEMO_PATH)
        print('  gate81 no-change memo: %d page(s) replayed, %d read -> %s' % (_MEMO_HIT[0], _MEMO_HIT[1], MEMO_PATH), file=sys.stderr)
    except Exception as e:
        print(f'  gate81 no-change memo: NOT written ({e}); the next run reads every page', file=sys.stderr)
# --- end gate81 no-change memo (c770) ---
n = k = 0
for f in glob.glob(f'{M}/promotions/*/*/*.html') + glob.glob(f'{A}/*/waves/wave-*/delta/promotions/*/*/*.html') + glob.glob(f'{A}/usenet-retro/scratch-199*/wave-*/delta/promotions/*/*/*.html'):
    _st = None
    try: _st = _os.stat(f)
    except OSError: pass
    if MEMO_OK and _st is not None:
        _c = _memo.get(f)
        if _c is not None and _c[0] == _st.st_size and _c[1] == _st.st_mtime_ns:
            _memo_out[f] = _c; _MEMO_HIT[0] += 1; continue   # these bytes changed nothing last run
    _MEMO_HIT[1] += 1
    s = open(f, encoding='utf-8', errors='replace').read(); s2, c = bad.subn(r'\1', s); s2, ci = badimg.subn('', s2); c += ci
    def fixcls(m):
        return m.group(0) if m.group(1) in ENUM else 'data-doc-class="other"'
    s3, c2 = cls.subn(fixcls, s2)
    if s3 != s: open(f, 'w', encoding='utf-8').write(s3); n += c; k += (s3 != s2)
    elif _st is not None and '\t' not in f and '\n' not in f and '\r' not in f:
        _memo_out[f] = (_st.st_size, _st.st_mtime_ns)       # unchanged by these rules, at these bytes
print('empty/forum-relative anchors unwrapped:', n, '| doc-class values normalised on pages:', k)
# --- GATE81 NO-CHANGE MEMO SAVE (hook c770, lane FIXSCOPE7) ---
# The memo is written HERE and nowhere else: at the end of a run that completed, after every output
# this step produces.  A run that dies above leaves the previous memo (or none) in place and the next
# run reads every page it cannot match.
_memo_save()
# --- end gate81 no-change memo save (c770) ---
