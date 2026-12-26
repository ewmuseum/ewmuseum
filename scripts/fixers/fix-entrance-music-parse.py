#!/usr/bin/env python3
"""Standing fixer (hook c337, 2026-10-14; board card keep-clean-standing; the Janitor 2026-10-14 asked whether we have
machinery so we never need another retroactive entrance-music sweep -- memory fixes-must-persist: "If we fix something
once it needs to persist").

THE DEFECT. The MUSIC waves (the workshop's desk/entrance-music-1013; EXTRACT-1, BACKFILL-1, PARSER-1, D584-1) split 3,243
titles and 3,100 artists out of the verbatim entrance_music values by one conservative parser. Nothing then ran that
parser again: the next accession's bio mine lands "'Enter Sandman' by Metallica" as verbatim only, and the structured
fields it would resolve cleanly stay empty until another hand sweep. The waves themselves left a documented backlog of
exactly this shape (wave-MUSIC-D584-1-1013/holdings/{PARSER-FIX-ROWS,AFTER-EXTRACT}.tsv: "waits for it").

THE FIX. For a tenure whose entrance_music is the structured object with a `verbatim` and NO `title` and/or no
`artist`, run THE SAME parse the waves ran and fill ONLY the absent subfield, ONLY where that parse resolves an
UNAMBIGUOUS SINGLE SONG:
  * the rule is the desk parser itself, imported, never re-typed (memory law-not-paraphrase; the hub_edges precedent):
    desk/entrance-music-1013/build/{emparse.py, canon.py, backfill.py} under WORKSHOP_ROOT. emparse.parse ->
    backfill.gate (the wave's own conservative gates) -> the BACKFILL build's self-credit rule (an "artist" that is
    the character's own name is the character's joke, not a band). With no workshop beside the museum (a clone) this
    fixer is a NO-OP and the committed values stand, exactly as fix-frontier-queue-year.py is.
  * THE TWO-THEME CHECK, as D584 fixed it (emparse `_second_theme`: an apostrophe inside a name, "Destiny's" and
    "Guns 'n' Roses", and a slash inside an initialism, "AC/DC", are the name; a double quote, a second "by" or a real
    separator are a second theme): a value naming two themes fills NOTHING. Classes multi_theme, ambiguous_dash,
    unparseable, nonsong and empty fill nothing -- SCHEMA is silent on two themes, and a doubtful split needs a
    reading, not a guess.
  * `corrected` is written ONLY per D584 (the Janitor 2026-10-13, "expand unambiguous abbreviations in corrected"):
    where the artist the row will hold is one of the abbreviations wave-MUSIC-D584-1-1013 decided EXPANDABLE (its
    build/build.py ABBREV table and holdings/ABBREVIATIONS.tsv: one act, the card's song its own). Anything that is an
    act's own name (AC/DC, ZZ Top, D12), or a short form that could be two acts, gets no `corrected` at all. The
    string's shape is backfill.build_corrected's, verbatim's own phrasing.
  * NEVER overwrites a filled subfield, and never touches `verbatim`: the printed words are the record. On a CARE
    RECORD this is ENRICHMENT ONLY (a field the card itself named is added; nothing is removed, reworded or replaced),
    which is the care rule, not an exception to it.

--dry lists what it would do and writes nothing. Idempotent: a filled subfield is never revisited. Prints COUNTS plus
one line per change."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
import glob
import json
import re
import sys

DRY = '--dry' in sys.argv
TAG = 'fix-entrance-music-parse'
BUILD = _os.path.join(_WORKSHOP, 'desk', 'entrance-music-1013', 'build')

# ---- D584's EXPANDABLE abbreviations, the only artists this fixer writes `corrected` for ----------------------------
# wave-MUSIC-D584-1-1013/build/build.py ABBREV, the `expand` rows only (holdings/ABBREVIATIONS.tsv prints the whole
# table with its reasons; a `leave` or `not-an-abbreviation` row is deliberately absent here). Expansions are the house
# canon spellings (desk build/canon-seed.txt), so an aggregate counts one act once.
ABBREV_EXPAND = {
    'nin': 'Nine Inch Nails',
    'icp': 'Insane Clown Posse',
    'gnr': "Guns N' Roses",
    'pm5k': 'Powerman 5000',
    'ozzy': 'Ozzy Osbourne',
    'snoop': 'Snoop Dogg',
}
FILLABLE = ('q_by', 'poss', 'a_dq', 'q_da', 'q_a', 'aq_t', 'bare_by', 'q_only', 'bare_dash_tl', 'bare_dash_al')

if not _os.path.isdir(BUILD):
    print(f'{TAG}: the desk parser ({BUILD}) is not beside this museum; nothing to do')
    sys.exit(0)
sys.path.insert(0, BUILD)
try:
    from emparse import parse
    from canon import Canon, key as _ckey
    from backfill import gate, build_corrected
except Exception as e:                                             # a half-copied workshop must never half-fill rows
    print(f'{TAG}: the desk parser did not import ({type(e).__name__}: {e}); nothing to do')
    sys.exit(0)
C = Canon()


def self_credit(ent, p):
    """the BACKFILL build's own rule: an `artist` that is the character's/unit's own name is its joke, not a band."""
    if not p.get('artist') or C.is_artist(p['artist']):
        return p
    ak = _ckey(p['artist'])
    nm = ent.get('name') or ''
    names = [nm, re.split(r'\s+[—–-]\s+', nm)[0]]
    names += [(x.get('name') if isinstance(x, dict) else x) for x in (ent.get('aka') or [])]
    nks = {_ckey(x) for x in names if isinstance(x, str)}
    if any(len(nk) >= 3 and (ak == nk or ak.startswith(nk)) for nk in nks):
        p = dict(p, title=None, artist=None, cls='nonsong')
    return p


# ---- hook c497 (lane ENRICHFIX, 2026-10-25): THIS FIXER'S ENRICHMENT, AS A LIBRARY. A correction row on a tenure's
# entrance_music or entrance_music_later is built against the live value; before it lands this fixer may enrich that
# live value (title / artist / corrected parsed from verbatim), and the row's `old` no longer equals live: L-WILLLAND
# refused wave-EN-PWA-P26-1025 and held wave-MV-BACKFILL-11-1025 at window 675 on 4 rows (2026-10-25). So
# apply-shard-paths.py and land-check.py's L-WILLLAND exec this file up to the closing mark below (never import it:
# the shard loop would run) and judge such a row with c497_row_view(): both compare modulo THIS enrichment and can
# never drift from it. The shard loop below calls em_additions() for every value, exactly as it parsed inline before.
def em_additions(ent, em):
    """(the parse, the subfields this fixer adds to one entrance_music object): an empty dict adds nothing"""
    verb = em.get('verbatim')
    if not (isinstance(verb, str) and verb.strip()) or (em.get('title') and em.get('artist') and em.get('corrected')):
        return {}, {}
    p = self_credit(ent, gate(parse(verb, C.is_artist), C, verb))
    add = {}
    if p.get('cls') in FILLABLE:
        if p.get('title') and not em.get('title'):
            add['title'] = p['title']
        if p.get('artist') and not em.get('artist'):
            add['artist'] = p['artist']
    t_for = em.get('title') or add.get('title')
    a_for = em.get('artist') or add.get('artist')
    if a_for and not em.get('corrected') and p.get('cls') in FILLABLE:
        exp = ABBREV_EXPAND.get(re.sub(r'[^a-z0-9]', '', (a_for or '').lower()))
        if exp:
            corr = build_corrected(t_for, a_for, exp)
            if corr and corr != em.get('verbatim'):
                add['corrected'] = corr
    return p, add


def enriched(ent, v, many):
    """a copy of v as this fixer leaves it: an entrance_music object (many False) or a list of them
    (entrance_music_later, many True) with every subfield em_additions() adds, added; any other value as it is"""
    import copy
    v = copy.deepcopy(v)
    for em in (v if many and isinstance(v, list) else [v]):
        if isinstance(em, dict):
            em.update(em_additions(ent, em)[1])
    return v


def c497_row_view(kind, rec, toks, old, new, cur):
    """(old, new) as apply-shard-paths.py and L-WILLLAND judge one path row. Only a characters or units row on
    tenures[i].entrance_music, tenures[i].entrance_music_later or tenures[i].entrance_music_later[k] (the values the
    shard loop below enriches) whose live value `cur` is neither `old` nor `new` is looked at: a `cur` equal to `new`
    modulo this enrichment is `new` already, (old, cur); one equal to `old` modulo it lands `new` with the same
    enrichment, (cur, enriched new); every other row comes back as it is (and stays refused)"""
    t = list(toks)
    if kind not in ('characters', 'units') or not isinstance(rec, dict) or cur == old or cur == new:
        return old, new
    if not (len(t) in (3, 4) and t[0] == 'tenures' and type(t[1]) is int
            and (t[2:] in (['entrance_music'], ['entrance_music_later'])
                 or (len(t) == 4 and t[2] == 'entrance_music_later' and type(t[3]) is int))):
        return old, new
    many = len(t) == 3 and t[2] == 'entrance_music_later'
    ec = enriched(rec, cur, many)
    if ec == enriched(rec, new, many):
        return old, cur
    if ec == enriched(rec, old, many):
        return cur, enriched(rec, new, many)
    return old, new
# ---- end c497 library (everything below is the fixer's own shard loop; apply-shard-paths.py and L-WILLLAND exec only the part above)


n_t = n_a = n_c = n_rows = n_left = 0
for f in sorted(glob.glob(f'{_ROOT}/data/shards/*/characters.json') + glob.glob(f'{_ROOT}/data/shards/*/units.json')):
    raw = open(f, encoding='utf-8').read()
    doc = json.loads(raw)
    ents = doc if isinstance(doc, list) else (doc.get('characters') or doc.get('units') or [])
    eol = '\n' if raw.endswith('\n') else ''
    ind = next((i for i in (1, 2, 4) if json.dumps(doc, ensure_ascii=False, indent=i) + eol == raw), None)
    touched = []
    for ent in ents:
        if not isinstance(ent, dict):
            continue
        for i, t in enumerate(ent.get('tenures') or []):
            if not isinstance(t, dict):
                continue
            # hook c428 (lane LATERTHEME): a tenure's later themes (entrance_music_later, entrance_music's own object
            # shape plus first_page) are filled by the same rule, entry by entry; first_page is never touched.
            _later = t.get('entrance_music_later')
            _ems = [(f'tenures[{i}]', t.get('entrance_music'))] + [
                (f'tenures[{i}].entrance_music_later[{k}]', x) for k, x in enumerate(_later if isinstance(_later, list) else [])]
            for _where, em in _ems:
                if not isinstance(em, dict):
                    continue                                       # a bare legacy string is a shape migration, not this
                verb = em.get('verbatim')
                if not (isinstance(verb, str) and verb.strip()):
                    continue
                if em.get('title') and em.get('artist') and em.get('corrected'):
                    continue
                p, add = em_additions(ent, em)  # hook c497: the parse above, one rule shared with apply-shard-paths.py and L-WILLLAND
                if not add:
                    n_left += 1
                    continue
                n_rows += 1
                n_t += 'title' in add
                n_a += 'artist' in add
                n_c += 'corrected' in add
                print(f'{TAG}: {"would fill" if DRY else "filled"} {ent.get("id")}.{_where} '
                      f'[{p.get("cls")}] {verb!r} -> ' + ', '.join(f'{k}={v!r}' for k, v in sorted(add.items())))
                if not DRY:
                    em.update(add)
                    touched.append(ent.get('id'))
    if touched and not DRY:
        if ind is None:
            print(f'{TAG}: REFUSED {f}: it does not round-trip at indent 1, 2 or 4; {len(touched)} row(s) left alone')
            continue
        tmp = f + '.c337tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            fh.write(json.dumps(doc, ensure_ascii=False, indent=ind) + eol)
        _os.replace(tmp, f)
print(f'{TAG}: {"would fill" if DRY else "filled"} {n_rows} entrance_music value(s) '
      f'({n_t} title, {n_a} artist, {n_c} corrected) | left alone {n_left} (no unambiguous single song, '
      f'or nothing absent the parse resolves)')
