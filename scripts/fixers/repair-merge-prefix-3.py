#!/usr/bin/env python3
"""Third repair for MERGE-01 batch 1: the \\b repoint also rewrote page SLUGS that contained the retired id as a hyphen-bounded
segment (week-8-christian-sands-vs-castor-strife.html → week-8-christian-sands-gxw-2001-vs-…), leaving links and rps.json
citations pointing at pages that do not exist. For every path-like token containing a survivor id whose file is missing, if
swapping the survivor back to the retired id names an existing file, the reference is restored. Idempotent; refuses while a gate runs."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import re,glob,os,subprocess,sys
if _live_running("scripts/gate[.]sh", _ROOT): sys.exit("REFUSED: a gate is running")
M=f'{_ROOT}'; S=os.path.dirname(os.path.abspath(__file__))
pairs=[]
for f in glob.glob(f'{S}/merge-batch-*.log'):
    for l in open(f,encoding='utf-8'):
        p=l.rstrip('\n').split('\t')
        if len(p)>=4 and p[3].startswith('merged '): pairs.append((p[1],p[2]))
n=0; fixed=set()
survs={surv:ret for surv,ret in pairs}
pat=re.compile(r'[\w./-]*\b('+'|'.join(re.escape(x) for x in sorted(survs,key=len,reverse=True))+r')\b[\w.-]*\.html')  # hyphen IS a boundary here on purpose: the corruption sits inside slugs
# --- MERGE-PREFIX-3 NO-MATCH MEMO (hook c769, lane FIXSCOPE7) ---
# READ ONLY WHAT CHANGED.  This step used to open EVERY html file under the museum (176,280) and
# every data/**/*.json (19,537) on every window, whole: 3,224 s across cycles 849-869 (21 runs, mean
# 154 s, peak 230 s), for a tree where a few thousand files change in a week and only a handful can
# name a survivor id at all.
#
# WHETHER A FILE CAN CONTRIBUTE ANYTHING IS A PURE FUNCTION OF ITS BYTES AND THE SURVIVOR SET: with
# no survivor id in the bytes, or no `pat` match in them, sub() is never called, s2 is s, nothing is
# written, n does not move and nothing is added to `fixed`.  Only such files are memoised, by size
# and mtime_ns, and skipped unread.  A file whose bytes DO match `pat` is read and processed exactly
# as before, with both os.path.exists tests inside sub() re-run in full -- those depend on the tree,
# not on the file, so a matching file is never memoised.  The memo decides only "can these bytes
# matter at all", which the tree cannot change.  Both printed lines and every written byte are what a
# full run produces.
#
# ANY DOUBT IS A FULL RUN: no memo, a header that is not this version, a signature that is not the
# md5 of THIS FILE's source (so any edit to any rule here re-reads the whole tree), a RULE signature
# that is not the md5 of this run's survivor/retired pairs (so a new merge, or a new or withdrawn
# merge-batch log line, re-reads the whole tree), another museum or workshop root, a line that does
# not parse, or any exception at all.  Per file, an entry is used only when size AND mtime_ns both
# match.  The memo is written once, atomically, at the END of a completed run, holding only the files
# that run walked and could not matter.  Every line about it goes to STDERR: stdout is unchanged.
import gzip as _gzip
import hashlib as _hashlib
MEMO_HEAD = '# c769 repair-merge-prefix-3 no-match memo v1'
MEMO_PATH = _os.environ.get('MERGE_PREFIX3_NOMATCH_MEMO') or f'{_SCRATCH}/repair-merge-prefix-3.memo.gz'
def _memo_sig():
    try:
        with open(_os.path.abspath(__file__), 'rb') as fh: return _hashlib.md5(fh.read()).hexdigest()
    except Exception: return ''
def _rule_sig():
    try:
        return _hashlib.md5('\n'.join('%s\t%s' % (k, survs[k]) for k in sorted(survs)).encode('utf-8')).hexdigest()
    except Exception: return ''
MEMO_SIG = _memo_sig(); RULE_SIG = _rule_sig()
_memo = {}          # path -> (size, mtime_ns) of a file whose bytes could not matter
_memo_out = {}      # what THIS run walked and found could not matter; written at the end
_MEMO_HIT = [0, 0]  # replayed, read
def _memo_load():
    """Fill _memo, or return the reason every file is read instead."""
    if not MEMO_SIG or not RULE_SIG: return 'this run could not be fingerprinted'
    try:
        with _gzip.open(MEMO_PATH, 'rt', encoding='utf-8', newline='\n') as fh:
            if fh.readline().rstrip('\n') != MEMO_HEAD: return 'another memo version'
            h = fh.readline().rstrip('\n').split('\t')
            if len(h) != 9 or h[0] != 'sig' or h[1] != MEMO_SIG: return 'the fixer changed since the memo'
            if h[2] != 'rules' or h[3] != RULE_SIG: return 'the merge pairs changed since the memo'
            if h[5] != M or h[7] != _WORKSHOP: return 'the memo was written for other roots'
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
if MEMO_WHY: print(f'  merge-prefix-3 no-match memo: every file is read -- {MEMO_WHY} ({MEMO_PATH})', file=sys.stderr)
def _memo_save():
    if not MEMO_SIG or not RULE_SIG: return
    try:
        _os.makedirs(_os.path.dirname(MEMO_PATH), exist_ok=True)
        tmp = MEMO_PATH + '.c769.new'
        with _gzip.open(tmp, 'wt', encoding='utf-8', compresslevel=1, newline='\n') as fh:
            fh.write(MEMO_HEAD + '\n')
            fh.write('\t'.join(['sig', MEMO_SIG, 'rules', RULE_SIG, 'museum', M,
                                'workshop', _WORKSHOP, str(len(_memo_out))]) + '\n')
            for _p in sorted(_memo_out):
                fh.write('F\t%s\t%d\t%d\n' % (_p, _memo_out[_p][0], _memo_out[_p][1]))
        _os.replace(tmp, MEMO_PATH)
        print('  merge-prefix-3 no-match memo: %d file(s) replayed, %d read -> %s' % (_MEMO_HIT[0], _MEMO_HIT[1], MEMO_PATH), file=sys.stderr)
    except Exception as e:
        print(f'  merge-prefix-3 no-match memo: NOT written ({e}); the next run reads every file', file=sys.stderr)
# --- end merge-prefix-3 no-match memo (c769) ---
for f in glob.glob(f'{M}/**/*.html',recursive=True)+glob.glob(f'{M}/data/**/*.json',recursive=True):
    _st = None
    try: _st = os.stat(f)
    except OSError: pass
    if MEMO_OK and _st is not None:
        _c = _memo.get(f)
        if _c is not None and _c[0] == _st.st_size and _c[1] == _st.st_mtime_ns:
            _memo_out[f] = _c; _MEMO_HIT[0] += 1; continue   # these bytes cannot name a survivor id
    _MEMO_HIT[1] += 1
    try: s=open(f,encoding='utf-8').read()
    except Exception: continue
    if not any(x in s for x in survs) or not pat.search(s):
        # These bytes cannot matter: sub() is never called, s2 is s, nothing is written and neither
        # n nor `fixed` moves.  Remember them, so the next run need not read this file again.
        if _st is not None and '\t' not in f and '\n' not in f and '\r' not in f:
            _memo_out[f] = (_st.st_size, _st.st_mtime_ns)
        continue
    def sub(m):
        tok=m.group(0); surv=m.group(1); base=M if tok.startswith('/') else os.path.dirname(f)
        if os.path.exists(os.path.join(base,tok.lstrip('/'))): return tok
        cand=tok.replace(surv,survs[surv])
        if os.path.exists(os.path.join(base,cand.lstrip('/'))): fixed.add(tok); return cand
        return tok
    s2=pat.sub(sub,s)
    if s2!=s: open(f,'w',encoding='utf-8').write(s2); n+=1
print('files repaired:',n); print('slugs restored:',sorted(fixed)[:20])
# --- MERGE-PREFIX-3 NO-MATCH MEMO SAVE (hook c769, lane FIXSCOPE7) ---
# The memo is written HERE and nowhere else: at the end of a run that completed, after every output
# this step produces.  A run that dies above leaves the previous memo (or none) in place and the next
# run reads every file it cannot match.
_memo_save()
# --- end merge-prefix-3 no-match memo save (c769) ---
