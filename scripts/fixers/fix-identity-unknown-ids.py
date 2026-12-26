#!/usr/bin/env python3
"""Identity entries whose `with` ids do not exist: resolve through data/aliases.json, else drop the id (an entry left with no
ids is dropped, its note kept on the record); assertion "unresolved" becomes "presumed-same"; stale generated character
pages for aliased ids are removed. Museum shards + wave copies. Idempotent; gate-free window only.
Hook c141 (2026-10-08): a merged / presumed-same entry dropped because its id folded into THIS record (alias -> the record
itself) first files its note on the record's wing as a typed provenance_notes record (merge_evidence.py), as merge-character
now does; the fixer also keeps a shard in its own indent (it wrote every shard it touched at indent 1). ORDER.txt runs it twice:
after the merge-time repairs and again after apply-shard-enrich.py, whose identity_append rows can name a retired id."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
_TOOLS = _os.path.dirname(_os.path.abspath(__file__))
_NODEBIN = _os.environ.get('NODE_BIN') or ''
import json, glob, os, subprocess, sys
M = f'{_ROOT}'; A = f'{_WORKSHOP}'
if _live_running("scripts/gate[.]sh", _ROOT): sys.exit("REFUSED: a gate is running")
def load(p): return json.load(open(p, encoding='utf-8'))
import re, datetime
import merge_evidence as _me   # hook c141
def dump(p, d):
    # hook c141: the file's OWN indent (shards are 1, 2 or 4; a fixed 1 reflowed a whole indent-2 shard), as merge-character.py does
    _m = re.match(r'[\[{][ \t]*\n( +)\S', open(p, encoding='utf-8').read(256)); _i = len(_m.group(1)) if _m else 1
    json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=_i); open(p, 'a').write('\n')
known = set()
for f in glob.glob(f'{M}/data/shards/*/characters.json') + glob.glob(f'{M}/data/shards/*/units.json'):
    for r in load(f):
        if isinstance(r, dict) and r.get('id'): known.add(r['id'])
alias = {a['from']: a['to'] for a in load(f'{M}/data/aliases.json')['aliases']}
# hook c760 (lane CHAINREC1, 2026-11-18; card queue-first-machinery-1117). A WAVE'S OWN MINTS ARE KNOWN TO ITS OWN DELTA.
# `known` above is built from the LIVE shards alone, and the same set was then used to prune the WAVE COPIES this fixer
# also rewrites -- so every `with` id a wave MINTS ITSELF was dropped out of that wave's own delta, silently, before it
# landed. land-check's L-IDENTITY-TARGET (hook c125) rules the opposite way in so many words: an id is clean when it is
# "a live character/unit, ... minted by this wave [or] an alias `from`", and names THIS FIXER as what "drops the id
# silently" when it is not. The two disagreed and the fixer won. wave-ARQUIVO-FPWBK-P3-1110 lost eight reciprocal
# identity pairs between PAIRS OF ITS OWN PORTRAYALS this way (edge / john-cena / triple-h / randy-orton / big-show /
# shawn-michaels / chris-jericho raw-smackdown <-> wwe-hdclob, and kofi-kingston raw-smackdown <-> a-new-era-begins) in
# the 2026-11-16 11:29 pass, between its 11:05 rebuild and its 20:29 APPLIED; they are absent from the live record
# today. Its dependant P4 had stacked on the 11:05 delta through build/chainbase.py fourteen minutes earlier, so 16 of
# P4's identity corrections carried an `old` the live record could never hold, and the 11-18 02:04 queue land-check
# refused the wave on all 16 (L-WILLLAND).
# A WAVE COPY is now pruned against the live ids PLUS THAT WAVE'S OWN MINTS -- its delta characters/units, shard files
# and -append files alike, the same two kinds and two shapes this fixer already reads, read once per wave root. THE
# MUSEUM'S OWN SHARDS ARE PRUNED AGAINST THE LIVE IDS EXACTLY AS BEFORE: the per-file `live` flag below is hook c141's
# own, and `known` is still what a live shard is judged by. An id that no wave mints and no shard holds is still
# dropped exactly as before, and the alias resolution, the "unresolved" -> "presumed-same" rewrite, the dropped-entry
# note fold, hook c141's merge-evidence filing and hook c171's alias-page sweep are all untouched.
class _C760Ids:
    """IDFIXMEM1 (2026-12-22): the live ids and one wave's own mints, asked one after the other. It was `known | mine`: the whole
    live set copied once per wave root and kept, 8.3 GB in a landing run. Only `in` is ever asked of it."""
    __slots__ = ('live', 'own')

    def __init__(self, live, own):
        self.live = live
        self.own = own

    def __contains__(self, x):
        return x in self.live or x in self.own


_c760_cache = {}
def _c760_known(path):
    """The id set a WAVE COPY is pruned against: the live ids, plus the mints of the wave whose delta `path` sits in."""
    p = os.path.abspath(path); i = p.find('/delta/')
    if i < 0 or '/waves/wave-' not in p: return known
    root = p[:i]
    if root not in _c760_cache:
        mine = set()
        for g in ('delta/data/shards/*/characters.json', 'delta/data/shards/*/units.json',
                  'delta/data/characters-append-*.json', 'delta/data/units-append-*.json'):
            for wf in glob.glob(os.path.join(root, g)):
                try: W = load(wf)
                except Exception: continue
                if not isinstance(W, list): continue
                for r in W:
                    if isinstance(r, dict) and r.get('id'): mine.add(r['id'])
        _c760_cache[root] = _C760Ids(known, mine)   # IDFIXMEM1: asked, never copied
    return _c760_cache[root]
fixed = 0; dropped = 0; evid = []
_c831_waves = {}   # hook c831: {wave-copy path: (ids it would have normalised, entries it would have dropped)}
def resolve(x):
    x2 = alias.get(x, x)
    while x2 in alias: x2 = alias[x2]
    return x2
# ---- HOOK c832 (lane IDALIAS1, 2026-11-20): the kind of an alias TARGET -----------------------------------
# aliases.json carries from/to/note and NO kind field, so a promotion rename is told from a character rename by
# the TARGET'S OWN KIND. The promotion ids are read LAZILY and at most once per run: nothing is loaded unless an
# alias chain is actually walked past a hop that is not a live character/unit, so an ordinary pass costs nothing.
_c832_promos = None
def _c832_promotion(i):
    global _c832_promos
    if _c832_promos is None:
        try:
            _P = load(f'{M}/data/promotions.json')
            _P = _P['promotions'] if isinstance(_P, dict) else _P
            _c832_promos = {x['id'] for x in _P if isinstance(x, dict) and x.get('id')}
        except Exception:
            _c832_promos = set()
    return i in _c832_promos
for f in glob.glob(f'{M}/data/shards/*/characters.json') + glob.glob(f'{M}/data/shards/*/units.json') + glob.glob(f'{A}/*/waves/wave-*/delta/data/shards/*/characters.json') + glob.glob(f'{A}/*/waves/wave-*/delta/data/shards/*/units.json'):
    try: R = load(f)
    except Exception: continue
    if not isinstance(R, list): continue
    ch = False
    live = f.startswith(M + '/data/shards/'); wing = os.path.basename(os.path.dirname(f))   # hook c141: wave copies are not filed
    _known = known if live else _c760_known(f)   # hook c760: a live shard, the live ids; a wave copy, + that wave's own mints
    _c831_f0, _c831_d0 = fixed, dropped   # hook c831: what this file alone would change (a wave copy's share is reported, not counted)
    for r in R:
        if not isinstance(r, dict) or not isinstance(r.get('identity'), list): continue
        keep = []
        for e in r['identity']:
            if not isinstance(e, dict): continue
            if e.get('assertion') == 'unresolved': e['assertion'] = 'presumed-same'; ch = True; fixed += 1
            w = e.get('with') if isinstance(e.get('with'), list) else ([e['with']] if e.get('with') else [])
            w2 = []
            for x in w:
                # ---- HOOK c832 (lane IDALIAS1, 2026-11-20): A LIVE RECORD BEATS AN ALIAS ----
                # THE DEFECT. This loop resolved every `with` id through aliases.json FIRST and kept it only if the
                # RESOLVED id was known. aliases.json holds "rage" -> "rage-2006" ("promotion id renamed 2026-09-08:
                # the bare slug collided with a character") while `rage` is ITSELF a live character in
                # data/shards/xuw/characters.json -- so a live identity entry naming the live character `rage` was
                # resolved onto a PROMOTION id, found in no shard of characters or units, and dropped. Silently, every
                # preflight, in the live shards and in every wave copy alike: cycle 881 (05:37) and cycle 882 (07:03)
                # each took that id back out of wave-USENET-UEW-LF109G-1112's delta, which is how it was found. Hook
                # c171's own line in this file already recognises `rage` as both an alias id and a live character, and
                # land-check's L-IDENTITY-TARGET (hook c125) rules an id clean when it is a live character/unit, minted
                # by this wave, OR an alias `from` -- the law and this fixer disagreed and the fixer won.
                # THE RULING (the coordinator, 2026-11-20): A LIVE RECORD BEATS AN ALIAS.
                #   (1) an id that is itself a live character/unit id (`_known`: the live ids, plus that wave's own
                #       mints for a wave copy, hook c760) is KEPT AS IT STANDS and never resolved;
                #   (2) an alias only resolves an id that is NOT live; a hop that lands on a live id ends the chain,
                #       for the same reason;
                #   (3) a PROMOTION-RENAME alias never resolves a character/unit reference: a hop whose target is
                #       neither live nor anything but a promotion id stops the walk, so the id is judged on its own.
                # NOTHING ELSE MOVES: the `known`/`_known` sets, the self-reference drop, the counters, the dropped-entry
                # note fold, the "unresolved" -> "presumed-same" rewrite, hook c141's merge-evidence filing (its own
                # resolve() above is untouched) and hook c171's alias-page sweep are exactly as they were. An id that is
                # not live and whose alias chain reaches no live id is still dropped, exactly as before.
                if x in _known:
                    if x != r.get('id'): w2.append(x)
                    continue
                x2 = x
                for _c832_hop in range(16):   # the chain, bounded: the old `while` would spin forever on an alias cycle
                    if x2 not in alias: break
                    _c832_nx = alias[x2]
                    if _c832_nx not in _known and _c832_promotion(_c832_nx): break
                    x2 = _c832_nx
                    if x2 in _known: break
                if x2 in _known and x2 != r.get('id'): w2.append(x2)   # hook c760: _known, not the live-only set
            if w2 != w: ch = True; fixed += 1
            if w and not w2:
                note = e.get('note') or e.get('notes')
                # 2026-09-27: append once. A wave re-applied by A4 kept re-adding the same entry each window, and this line
                # appended its note each time (kitsune.notes held the ruling 16 times).
                if note and str(note).strip() not in (r.get('notes') or ''): r['notes'] = ((r.get('notes') or '') + ' ' + str(note)).strip()
                if live and e.get('assertion') in ('merged', 'presumed-same'):
                    for x in w:   # hook c141: an id that folded into this very record: file the note before the entry goes
                        if x != r.get('id') and resolve(x) == r.get('id'):
                            evid.append(_me.carry(M, A, r['id'], wing, x, [e], datetime.date.today().isoformat()).split(';')[0])
                dropped += 1; continue
            e['with'] = w2; keep.append(e)
        if len(keep) != len(r['identity']): ch = True
        r['identity'] = keep
    if not live:
        # ---- HOOK c831 (lane DELTAWRITER1, 2026-11-20): A WAVE COPY IS READ AND REPORTED, NEVER WRITTEN ----
        # THE INCIDENT. wave-USENET-UEW-LF109G-1112 was rebuilt by its own builder (rebuild-wave.sh) at
        # 2026-11-20 05:08 PST. At 05:37:48Z+8 -- 13:37:48Z in cycle 881's own log, 29 minutes after that
        # rebuild and inside cycle 881's preflight fixer pass (ORDER.txt line 95) -- THIS FIXER rewrote the
        # wave's delta/data/shards/uew-1996/characters.json (file mtime 05:37:56) and printed its whole run as
        # "identity ids resolved/normalised: 1". The one id was the bare `rage` in rage-uew-1996's
        # identity[0].with: 43 ids went in, 42 came out. The wave's READY had been voided by c799 on the 05:08
        # rebuild, so no lane and no hand step was holding this wave; window 881 then held LF109G as an L-SHAPE
        # against a delta no builder of that wave had written. The 06:49 rebuild restored the 43rd id, which is
        # how the two copies could be diffed at all (build/.delta-prev-20261120-064902 keeps the 42-id file).
        # WHY THE ID WENT: `rage` is a LIVE character in data/shards/xuw/characters.json AND an alias `from`
        # (aliases.json: "rage" -> "rage-2006", "promotion id renamed 2026-09-08: the bare slug collided with a
        # character"). The pruning loop resolves every with-id through the alias chain FIRST and keeps it only if
        # the RESOLVED id is in `_known`; rage-2006 is a promotion, so it is in no shard of characters or units
        # and the id was dropped. land-check's L-IDENTITY-TARGET (hook c125) rules the opposite way in so many
        # words -- an id is clean when it is a live character/unit, minted by this wave, OR AN ALIAS `from` --
        # and names this fixer as what "drops the id silently" when it is not. That defect is NOT what this hook
        # changes: it is reported to the coordinator, because it also governs the LIVE shards, where this fixer
        # still writes, and narrowing it there is a ruling about every live record, not about this wave.
        # WHAT THIS HOOK CHANGES, AND ONLY THIS. A BUILT WAVE'S DELTA IS WRITTEN ONLY BY ITS OWN BUILDER, through
        # rebuild-wave.sh. Hook c760 (lane CHAINREC1, 2026-11-18) had already found this fixer pruning wave copies
        # against ids their own waves mint, and widened the id set rather than standing the writer down; that left
        # a museum fixer editing, mid-cycle, a delta whose builder had finished and whose manifest marks every one
        # of these files BUILT. So the wave copies are still READ, still pruned in memory, and now REPORTED by
        # path on the fixer's own line -- and never dumped. Whether such an id may land is land-check's call at
        # queue time (L-IDENTITY-TARGET), which is where the law lives.
        # NOTHING ELSE MOVES: the live shards' `known` set, their pruning, the alias resolution, the
        # "unresolved" -> "presumed-same" rewrite, the dropped-entry note fold, hook c141's merge-evidence filing
        # and hook c171's alias-page sweep are untouched, and `fixed`/`dropped` keep counting live changes only.
        if ch: _c831_waves[f] = (fixed - _c831_f0, dropped - _c831_d0)
        fixed, dropped = _c831_f0, _c831_d0
        continue
    if ch: dump(f, R)
rm = 0
for a in alias:
    if a in known: continue   # hook c171 (adversarial review 1009, C10): an alias id that is ALSO a record in a shard (rage: a promotion renamed 2026-09-08, and a live character) keeps its page
    p = f'{M}/characters/{a}.html'
    if os.path.exists(p): os.remove(p); rm += 1
print('identity ids resolved/normalised:', fixed, '| entries dropped:', dropped, '| stale alias pages removed:', rm, '| evidence notes: filed %d, already present %d, not filed %d' % (evid.count('filed'), evid.count('present'), len(evid) - evid.count('filed') - evid.count('present')))
# hook c831: the wave copies this fixer no longer writes, by path, so a would-be prune is visible and not silent.
print('identity wave copies: %d read, 0 written (hook c831: a wave delta is written only by its own builder)' % len(_c831_waves))
for _c831_p in sorted(_c831_waves):
    print('  wave copy left as its builder wrote it: %s (would have normalised %d id(s), dropped %d entry(ies); land-check L-IDENTITY-TARGET rules at queue time)' % ((_c831_p,) + _c831_waves[_c831_p]))
