#!/usr/bin/env python3
"""Standing fixer (hook c336, 2026-10-14; board card keep-clean-standing; the Janitor 2026-10-14 asked whether we have
machinery so we never need another retroactive venue sweep -- memory fixes-must-persist: "If we fix something once it
needs to persist").

THE DEFECT. The venues registries (data/venues.json, data/places.json; hook c321, W0 of
the workshop's desk/venues-1012/PLAN.md) and the shows' venue_id edges were filled by waves W2-W4E. Nothing then read the
registry again: the next accession's cards print "Pepsi Center" or "Mid-South Coliseum" and their shows carry no
venue_id, so the registry quietly falls behind the collection and only another hand sweep catches up.

THE FIX. For a show that carries a verbatim `venue` and NO venue_id/venue_ids, set `venue_id` when ALL of these hold:
  1. the printed venue string, case/punctuation-normalised (norm(): lowercase, "&" -> "and", every non-alphanumeric
     run -> one space, a leading "the" dropped), EQUALS a data/venues.json row's `name` or one of its `aka[].name`.
     EQUALITY ONLY -- never fuzzy, never a prefix, never a spelling fold (Centre/Center is a spelling variant, which
     is a reading, not punctuation). Exactly ONE venue row may match: two rows sharing a normalised name are the
     PLAN's "a name alone is never an identity" case and are left alone.
  2. the card's own printed `city` is COMPATIBLE with the venue's `place`: one of the city's comma segments,
     normalised, equals the place row's normalised `name` -- or the card prints no city at all. A card whose city
     names another place is usually a STAGED RELOCATION (the United Center staged in Washington), which section 8g
     wants KEPT and receipted in the row's notes by a reading; this fixer never writes one.
  3. the building existed at the card's date, wherever the registry records a date to test: an `aka[].era.from` when
     the match came through that aka, and an `opened`/`closed` field if the registry ever carries one (PLAN.md section
     2's shape does not today, so this test is live but silent). A card dated before the evidence is left alone.
  4. a kind `fictional` or `unidentified` row is scoped per wing (section 8g), so it is written only to a show whose
     own `promotion` is in the row's `scope`. The same invented name in another fed is another row, never this one.
  5. the normalised string is NOT on the disposition ledger (see below).
A show that already carries venue_id or venue_ids is NEVER touched -- a reading already decided it. `venue` and `city`
are never changed: they are staged geography, verbatim (docs/SCHEMA.md, THE SHOW VENUES WAVE).

THE DISPOSITION LEDGER. desk/venues-1012/DISPOSITIONS.tsv (WORKSHOP_ROOT), the W4E holdings ledger
(wave-VENUES-W4E-1014/holdings/NEXT.tsv) copied to a stable workshop path. Every string in its `strings` column
(slash-separated; a string carrying a slash over-splits, which only ever BLOCKS more) is one a venues verify already
disposed of -- HELD-JUDGEMENT, GENERIC-HELD, HELD-GARBAGE, FICTIONAL-OR-WING-BRANDED, PLACE-ONLY, FLAG-CITY -- and is
never mapped mechanically. ALL dispositions block: each one means "a reading decided this, not a name match".
ADDING A NEW DISPOSITION: append the row to DISPOSITIONS.tsv in the same 9 columns (tranche, disposition, n_shows,
strings, cities, wings, years, reason, show_ids) -- or, after the next venues wave, re-copy that wave's
holdings/NEXT.tsv over it and keep the appended rows. The file is the fixer's only blocklist, so it is FAIL-CLOSED:
with no DISPOSITIONS.tsv beside it (a clone with no workshop) the fixer maps nothing at all.

--dry lists what it would do and writes nothing. Idempotent: a second run finds no show lacking an id for a string it
just mapped. Prints COUNTS plus one line per change."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
import glob
import json
import re
import sys
import unicodedata

DRY = '--dry' in sys.argv
LEDGER = _os.path.join(_WORKSHOP, 'desk', 'venues-1012', 'DISPOSITIONS.tsv')
TAG = 'fix-venue-ids'


# ACCENT FOLDING (hook c460, 2026-10-22; board card venue-norm-accents, found by lane GAPFIX1). norm() stripped
# every non-ASCII letter to a word break, so "Pavilhao" with its tilde normalised to "pavilh o": the two sides of
# an equality garbled alike only while BOTH carried the same accent, so an accented printed form never equalled its
# unaccented spelling (and foreign city spellings missed the same way), and --list printed an unreadable string.
# Accents are now FOLDED before the stripping -- unicodedata NFKD, then every combining mark dropped -- so the two
# spellings of one name normalise alike. This is punctuation-level folding, NOT a spelling fold (Centre/Center is
# still a reading, never matched here); a letter NFKD does not decompose (o-slash, l-stroke, eszett, ae) is still a
# word break, exactly as before. The fold applies to BOTH sides of every comparison this function feeds -- the
# registry name/aka index, the card's own string, the disposition ledger and the city test -- so it only ever adds
# a match between two spellings of the same name, and a string the ledger disposed of under one spelling now
# blocks its other spelling too. Nothing here touches a show that already carries a venue_id.
# ONE FUNCTION, TWO FILES: this norm() stands verbatim in museum/scripts/fixers/fix-venue-ids.py and in
# the workshop's tools/coordinator-2026-09-03/venue-unmapped-check.py -- the check must count what the fixer would map.
def norm(s):
    s = (s or '').strip().lower().replace('&', ' and ')
    s = ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))  # hook c460
    s = re.sub(r'[^a-z0-9]+', ' ', s).strip()
    return re.sub(r'^the ', '', s)


def rows_of(path, key):
    d = json.load(open(path, encoding='utf-8'))
    return d[key] if isinstance(d, dict) else d


def show_date(s):
    d = s.get('date')
    if isinstance(d, dict):
        d = d.get('date')
    return d if isinstance(d, str) and re.match(r'^\d{4}', d) else None


def ge(a, b):
    """a >= b on partial ISO dates ('1999' vs '1999-02-16'): compare on the shorter one's precision."""
    n = min(len(a), len(b))
    return a[:n] >= b[:n]


VEN = _os.path.join(_ROOT, 'data', 'venues.json')
PLA = _os.path.join(_ROOT, 'data', 'places.json')
if not (_os.path.exists(VEN) and _os.path.exists(PLA)):
    print(f'{TAG}: data/venues.json or data/places.json is not there yet; nothing to do')
    sys.exit(0)
if not _os.path.exists(LEDGER):
    print(f'{TAG}: the disposition ledger {LEDGER} is not beside this museum; FAIL-CLOSED, nothing mapped')
    sys.exit(0)

venues = [v for v in rows_of(VEN, 'venues') if isinstance(v, dict) and v.get('id')]
places = {p['id']: p for p in rows_of(PLA, 'places') if isinstance(p, dict) and p.get('id')}
byid = {v['id']: v for v in venues}

# name/aka -> {venue id: the matched aka row or None}
idx = {}
for v in venues:
    for a in [None] + [a for a in (v.get('aka') or []) if isinstance(a, dict)]:
        n = norm(v['name'] if a is None else a.get('name'))
        if n:
            idx.setdefault(n, {}).setdefault(v['id'], a)

blocked = set()
with open(LEDGER, encoding='utf-8') as fh:
    for ln in fh:
        if ln.startswith('#'):
            continue
        c = ln.rstrip('\n').split('\t')
        if len(c) < 4 or c[1] in ('disposition', ''):
            continue
        for s in c[3].split('/'):
            n = norm(s)
            if n:
                blocked.add(n)


# CITY NORMALISATION (hook c440, 2026-10-21; board card venue-fixer-saint-st). Rule 2 compares the card's printed city to the place
# name after norm(), so a card printing "Saint Louis, MO" never matched the place "St. Louis" (pwa-pioneer-friday-night-rampage-011808,
# Savvis Center, was mapped by hand). The same word in its two forms is folded on BOTH sides before the comparison, and only as the
# FIRST word of a name that has another word after it: St = Saint, Ste = Sainte, Mt = Mount, Ft = Fort (English). "St" in any other
# slot, and every other word, is left as printed. San / Santa / Santo are NOT folded to one another: they are different names
# (San Jose is not Santa Jose), so they match only where both sides already print the same word, which equality has always done.
# A fold only ever ADDS a match between two spellings of one word: whatever matched before still matches, and nothing here touches a
# show that already carries a venue_id (it is skipped before rule 2 is read).
CITY_FOLD = {'st': 'saint', 'ste': 'sainte', 'mt': 'mount', 'ft': 'fort'}


def cnorm(s):
    w = norm(s).split(' ')
    if len(w) > 1 and w[0] in CITY_FOLD:
        w[0] = CITY_FOLD[w[0]]
    return ' '.join(w)


def place_ok(show, v):
    city = show.get('city')
    if not (isinstance(city, str) and city.strip()):
        return True, 'no city printed'
    p = places.get(v.get('place') or '')
    if not p:
        return False, 'the venue row names no place to test the card\'s city against'
    want = cnorm(p.get('name'))   # hook c440 (was norm)
    segs = [cnorm(x) for x in city.split(',')]
    if want and want in segs:
        return True, 'city segment matches the place'
    # PLACE AKA + REGION-SUFFIXED CITY (hook c451, 2026-10-22; board card venue-fixer-place-aka). (a) a city segment that equals one of the
    # place row's aka names (strings or {name} rows) matches; (b) a comma-less city ("Los Angeles California") matches when its leading words
    # equal the place name and the REST is exactly the region or the country code the place row carries. "Columbus Georgia" against
    # Columbus, Ohio still fails. Only ever adds a match; a show with a venue_id is skipped before rule 2.
    for a in (p.get('aka') or []):
        an = cnorm(a.get('name') if isinstance(a, dict) else a)
        if an and an in segs:
            return True, 'city segment matches an aka of the place'
    if want and ',' not in city:
        cw, pw = segs[0].split(' '), want.split(' ')
        if len(cw) > len(pw) and cw[:len(pw)] == pw:
            rest = ' '.join(cw[len(pw):])
            if rest and rest in {cnorm(p.get(k)) for k in ('region', 'country') if p.get(k)}:
                return True, 'comma-less city is the place plus its own region or country'
    # hook c670 (lane VENUEMAP1, 2026-11-15; GAVELS 2026-10-27 CLARIFICATION, quoted in DISPOSITIONS.tsv line 753:
    # "a card naming a real building maps to it even when the date is outside its years", and LANE-STANDING's
    # CHILDREN AND VENUES (2): "hold a venue string only when the building cannot be told"). TWO punctuation-level
    # folds of the PRINTED CITY, each adding a match only where the card names no OTHER municipality than the
    # venue's own place. Found by the venue-unmapped standing check: six city refusals, three of them a card that
    # prints the place's own city in another form (Madison Square Garden and the Manhattan Center against the place
    # row New York City; Rosemont Horizon against Rosemont, printed 'Suburban Chicago').
    # (a) A TRAILING 'city' WORD on either side is dropped before the equality, exactly as c440 folds St/Saint:
    #     'New York, NY' matches the place New York City. The folded form must still carry TWO words, so a
    #     one-word segment never reaches a longer place name through it ('Guadalajara, Mexico' does NOT match the
    #     place Mexico City) and 'City of Industry' is untouched (its 'city' is not the last word).
    # (b) EVERY printed segment is a LOOSE LOCALITY DESCRIPTION ('Suburban Chicago', 'Greater Boston', 'the
    #     Toronto area'): the card names the country around a city, never a municipality, so there is nothing to
    #     contradict the place and this is rule 2's own 'or the card prints no city at all' case. One segment that
    #     IS a municipality still decides, so 'Sydney, Australia' against New Orleans stays refused -- a staged
    #     relocation is still a reading (PLAN section 8g), and this fixer still never writes one.
    # A fold only ever ADDS a match between two spellings of one place; a show that already carries a venue_id is
    # skipped long before rule 2 is read.
    def _bc(s):
        w = s.split(' ')
        return ' '.join(w[:-1]) if len(w) > 1 and w[-1] == 'city' else s
    _LOOSE = (r'^(suburban|greater|metro|metropolitan|downtown|outskirts of|just outside|outside|near)\b'
              r'|\b(area|areas|suburbs|outskirts)$')
    if want and len(_bc(want).split(' ')) > 1 and _bc(want) in [_bc(s) for s in segs]:
        return True, 'city segment matches the place on a trailing "city" fold (hook c670)'
    if segs and all(re.search(_LOOSE, s) for s in segs if s):
        return True, 'the printed city names no municipality, only a locality around one (hook c670)'
    return False, f'printed city {city!r} names another place than {p.get("name")!r} (a staged relocation needs a reading)'


def existed(show, v, aka):
    d = show_date(show)
    if not d:
        return True, 'the card states no date'
    era = (aka or {}).get('era') if isinstance(aka, dict) else None
    frm = (era or {}).get('from') if isinstance(era, dict) else None
    if isinstance(frm, str) and frm and not ge(d, frm):
        return False, f'the card ({d}) predates the aka era this name belongs to ({frm})'
    for k in ('opened', 'built', 'existed_from'):
        o = v.get(k)
        if isinstance(o, dict):
            o = o.get('date')
        if isinstance(o, str) and o and not ge(d, o):
            return False, f'the card ({d}) predates the building\'s recorded {k} ({o})'
    return True, 'date compatible'


n_set = n_blocked = n_amb = n_nomatch = n_place = n_date = n_scope = 0
for f in sorted(glob.glob(f'{_ROOT}/data/shards/*/shows.json')):
    raw = open(f, encoding='utf-8').read()
    doc = json.loads(raw)
    shows = doc['shows'] if isinstance(doc, dict) and 'shows' in doc else doc
    eol = '\n' if raw.endswith('\n') else ''
    ind = next((i for i in (1, 2, 4) if json.dumps(doc, ensure_ascii=False, indent=i) + eol == raw), None)
    changed = []
    for s in shows:
        if not isinstance(s, dict) or s.get('venue_id') is not None or s.get('venue_ids') is not None:
            continue
        vb = s.get('venue')
        if not (isinstance(vb, str) and vb.strip()):
            continue
        n = norm(vb)
        if not n:
            continue
        if n in blocked:
            n_blocked += 1
            continue
        hit = idx.get(n)
        if not hit:
            n_nomatch += 1
            continue
        if len(hit) > 1:
            n_amb += 1
            print(f'{TAG}: left alone {s.get("id")}: {vb!r} matches {len(hit)} venue rows '
                  f'({", ".join(sorted(hit))}) -- a name alone is never an identity')
            continue
        vid, aka = next(iter(hit.items()))
        v = byid[vid]
        if v.get('kind') in ('fictional', 'unidentified'):
            scope = v.get('scope')
            scope = [scope] if isinstance(scope, str) else list(scope or [])
            if s.get('promotion') not in scope:
                n_scope += 1
                print(f'{TAG}: left alone {s.get("id")}: {vb!r} -> {vid} is a {v.get("kind")} row scoped to '
                      f'{scope or "nothing"}, not to {s.get("promotion")!r}')
                continue
        ok, why = place_ok(s, v)
        if not ok:
            n_place += 1
            print(f'{TAG}: left alone {s.get("id")}: {vb!r} -> {vid}: {why}')
            continue
        ok, why = existed(s, v, aka)
        if not ok:
            n_date += 1
            print(f'{TAG}: left alone {s.get("id")}: {vb!r} -> {vid}: {why}')
            continue
        changed.append(s.get('id'))
        print(f'{TAG}: {"would set" if DRY else "set"} venue_id {vid} on {s.get("id")} '
              f'(venue {vb!r}, city {s.get("city") or "-"}, {"aka" if aka else "name"} match)')
        if not DRY:
            s['venue_id'] = vid
        n_set += 1
    if changed and not DRY:
        if ind is None:
            print(f'{TAG}: REFUSED {f}: it does not round-trip at indent 1, 2 or 4; '
                  f'{len(changed)} show(s) left unmapped ({", ".join(changed)})')
            n_set -= len(changed)
            continue
        tmp = f + '.c336tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            fh.write(json.dumps(doc, ensure_ascii=False, indent=ind) + eol)
        _os.replace(tmp, f)
print(f'{TAG}: {"would set" if DRY else "set"} {n_set} venue_id(s) | on the disposition ledger {n_blocked} | '
      f'no registry match {n_nomatch} | ambiguous name {n_amb} | city names another place {n_place} | '
      f'date {n_date} | out of scope {n_scope}')
