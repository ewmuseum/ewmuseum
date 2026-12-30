"""reign_end_rule: does our own record contradict "still champion at the record end"?

THE FAULT (lane REIGNEND1, 2026-12-26): fix-end-how.py wrote end_how
"still-champion-at-record-end" over every empty end_how that carried no lost date, and 701
of the 5,872 rows that now say it are contradicted by a LATER reign of the same title in the
same wing -- our own record says the belt moved on, and the page's reader is told it did not.
SCHEMA.md "Reign endings" (line 1757): the enum is OPTIONAL and "Absent means unrecorded".
An unknown end is therefore written as nothing at all, never as a claim.

One module, imported by both halves of the mend (the precedent is gate_detect.py):
  * fixers/fix-end-how.py        -- never writes the claim over a contradicted row again
  * fixers/fix-still-champion-untrue.py -- mends the rows the old rule already wrote

THE RULE, read off the record's own fields and nothing else:

  JUDGED only when the row is a single-holder reign with an EXACT won date of a title that is
  neither vacant/held-up nor split/unified in its own words, and a LATER reign of the same
  title in the same shard carries an exact won date of its own. Everything else is set aside
  unjudged (counted, never touched): no won date (2,614 rows), a month/year/circa/"between"
  bound either side (750 + 381), co-holders (235), a vacant or held-up title (159 + 33), a
  split or unified title (24), a title retired or re-founded between the two reigns (19).

  CONTRADICTED -> the claim comes off and NOTHING REPLACES IT. Absent means unrecorded, which
  is what we have: the record shows the belt moved on and does not say how this reign ended.

  THE MEND NEVER WRITES A LOSS (the coordinator, 2026-12-26 23:29, on reader REIGNENDV's
  verdict). An earlier draft gave 144 of these rows `lost-in-match` where the next reign's own
  how/note put a defeat verb and this holder's name in one sentence. The reader found three it
  got wrong, each from a different hole: a row's own `end`/`end.source` says the title was
  dropped or vacated, not lost (65 of the 144 carried an `end`); an imprecisely dated reign of
  the same title can sit between this one and the "next" exact-dated one, so the sentence is
  about a different reign (43 of the 144 had one; chz-heavyweight-r004 is the worked case); and
  a name beside a defeat verb is not the object of it (pwa-pioneer-world-r021: the next holder
  replaced this one in the match and beat somebody else). A rule that needs prose to mean what
  it looks like is a guess. So this module only ever takes the untrue claim OFF. A real ending
  is a curator's reading of the record, written by hand, and fix-end-how.py's own older
  mappings -- a finish word, or a recorded lost date -- are untouched and still write it.

  A row whose own `how`/`note`/`source` SAYS the holder was champion when the record ends is
  LEFT EXACTLY AS IT IS, contradicted or not: the record's own words outrank this arithmetic,
  and a row that says both things is a conflict for a curator, not for a fixer.
"""
import re

TARGET = 'still-champion-at-record-end'

_EXACT = re.compile(r'\d{4}-\d{2}-\d{2}\Z')
_REFOUND = re.compile(r're-?(?:found|establish|activat|introduc|reviv|instat|creat|launch|born|new)', re.I)
_VACANT = re.compile(r'\bvacan|\bheld up\b', re.I)
_SPLIT = re.compile(r'\bsplit\b|\bunified\b|\bdivided\b', re.I)
# the row's own words for the claim itself -- these rows are left alone
_SAYS_STILL = re.compile(r'still (?:the )?champion|champion (?:when|at) the record ends|'
                         r'champion (?:when|at) the (?:record|archive|history) (?:ends|stops)|'
                         r'never lost (?:the|it|his|her|their)|held it (?:until|through) the (?:end|last)|'
                         r'last (?:known |recorded )?champion|final (?:known |recorded )?champion|'
                         r'no (?:later|further|subsequent) (?:reign|champion)|' + TARGET, re.I)


def _date(r, k):
    v = r.get(k)
    if isinstance(v, dict):
        return str(v.get('date') or ''), str(v.get('precision') or '')
    if isinstance(v, str):
        return v, ''
    return '', ''


def _exact(r, k='won'):
    d, p = _date(r, k)
    return d if (_EXACT.match(d) and p in ('exact', '')) else ''


def has_lost_date(r):
    """a REAL lost date -- "unknown" and "between ..." are the record saying it does not know"""
    d, _p = _date(r, 'lost')
    return bool(_EXACT.match(d))


def _text(r):
    return ' '.join(str(r.get(k) or '') for k in ('how', 'note', 'notes', 'label', 'source'))


def says_still_champion(r):
    """the row's own record claims the claim -- leave it be"""
    return bool(_SAYS_STILL.search(_text(r)))


def judge(r, same_title_rows):
    """-> ('absent', next_id) | (None, the reason this row is not judged)

    `same_title_rows` is every reign row of this row's own title in its own shard, this row
    included. Says only whether our own record contradicts the claim; never what the ending
    was. Reads fields only; writes nothing; the same answer every run.
    """
    holders = [h for h in (r.get('holder') or []) if isinstance(h, dict)]
    won = _exact(r)
    if not won:
        return None, 'no exact won date'
    if not holders:
        return None, 'no holder (vacant)'
    if len(holders) > 1:
        return None, 'co-holders'
    own = _text(r)
    if _VACANT.search(own):
        return None, 'vacant / held-up title'
    if _SPLIT.search(own):
        return None, 'split / unified title'
    later = [(d, i, x) for i, x in enumerate(same_title_rows)
             for d in [_exact(x)] if x is not r and d and d > won]
    later.sort(key=lambda z: (z[0], z[1]))
    if not later:
        return None, 'no later reign of this title'
    nxt = later[0][2]
    if any(x.get('end_how') == 'retired' for x in same_title_rows):
        return None, 'title retired in this lineage'
    if any(_REFOUND.search(_text(x)) for _d, _i, x in later if _d <= later[0][0]):
        return None, 'title re-founded in between'
    if _VACANT.search(_text(nxt)):
        return None, 'next reign starts from a vacancy'
    return 'absent', nxt.get('id')


def group_by_title(rows):
    g = {}
    for r in rows:
        if isinstance(r, dict):
            g.setdefault(r.get('title') or r.get('title_id'), []).append(r)
    return g
