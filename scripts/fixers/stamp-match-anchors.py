#!/usr/bin/env python3
"""stamp-match-anchors (lane JUMPBUILD1, 2026-12-28; the Janitor's D1085: "yes, put them
on, without the winners").  Puts THE NIGHT'S MATCHES above a show's served document and a
landing anchor at the line where each match begins, so a reader can go straight to the
match he came for instead of scrolling a 380 KB card.

THE PLACES ARE READ, NOT WORKED OUT (lane JUMPTABLE1, 2026-12-28).  Where a match begins
comes from ops/match-anchors-places.tsv, which carries what readers found line by line
(JUMPREAD1) and what the eye checked on the full pages (JUMPREADV1): 209 of the 219
matches that have a place at all, 206 right, 3 a little early, none wrong -- against 7.1
in a hundred for five rounds of rules.  This fixer no longer tries to recognise an
opening; it finds the line the places file names, checks it is still that line and that
the match row is still that row, and stamps it.

THE RULE IS NOT HERE.  fixers/match_anchor_rule.py holds it -- the places, the anchor
names, the list, the stamp -- and scripts/validate.mjs's gate check reads the same file,
so the fixer and the gate can never drift apart (the shape fixers/reign_end_rule.py set).

WHAT IT WRITES
  the served page   an EMPTY <span class="ln" id="m3"></span> at the head of the line a
                    match begins on (or id="m3" on the <p> already there), and one patched
                    <!-- matchnav:start --> block above the document div.  Not one word,
                    sign or entity of a served document changes: every stamp is an empty
                    element or an attribute (invariant 4).
  the show row      matches[].anchor = {id, page, w, tier, by} in data/shards/<promo>/
                    shows.json.  `w` is the sha1 of the LINE'S OWN WORDS, which is what the
                    gate compares: a re-mined document whose line changed is caught and
                    re-tied, and a document merely re-wrapped is not.
  ops/match-anchors-state.json
                    the sidecar: for every page it has stamped, the sha1 of the stripped
                    page, so an ordinary cycle re-ties only what a wave actually landed;
                    and the rollout's own place in the queue.
  ops/match-anchors-reread.tsv
                    WHAT A CHANGED PAGE OR ROW COSTS (lane JUMPTABLE1, (4) of its order).
                    A place whose line is no longer on its page, or whose match row has
                    been corrected, or whose line has since been marked by the privacy
                    machinery, loses its link that same run -- and is written here, with
                    the reason, so the show goes back to a reader.  The file is rewritten
                    whole each run from the places the fixer could not use, so a mended
                    place leaves it by itself and nobody has to tidy it.

THE SLOW WAY IN.  The first pass would change many thousands of served pages at once,
which is not a landing anybody can read.  So the fixer stamps A SET NUMBER OF PAGES A RUN
(ANCHOR_CAP, default 400), in the wing order of ops/match-anchors-wings.txt -- the sample
wings the Janitor has already seen first, then the rest.  Everything already stamped is
re-checked for free from the sidecar every run; the cap counts only pages this run WRITES,
so a quiet cycle costs nothing and the rollout always moves by a readable step.  Raising
the cap is one number and no code.

IDEMPOTENT.  Stamping is strip-then-write: every mark the rule has ever left comes off
first, so a second run on the same bytes writes the same bytes and the fixer reports 0.

Env: MUSEUM_ROOT; ANCHOR_CAP (pages a run, 0 = no limit); ANCHOR_WINGS (a comma list, for
a proof run on one wing); ANCHOR_PLACES (another places file, for a proof run).  Refuses
while a gate is running, like every standing fixer."""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(
    _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__))))
from gate_detect import live_running as _live_running   # noqa: E402
import hashlib, json, re, time                          # noqa: E402
import match_anchor_rule as R                           # noqa: E402

M = _ROOT
CAP = int(_os.environ.get('ANCHOR_CAP', '400'))
ONLY = [w.strip() for w in (_os.environ.get('ANCHOR_WINGS') or '').split(',') if w.strip()]
OFF = _os.environ.get('ANCHOR_OFF') == '1'
STATE = _os.path.join(M, 'ops', 'match-anchors-state.json')
WINGS = _os.path.join(M, 'ops', 'match-anchors-wings.txt')
NAMES_MOVED = True       # set in main(): have the registry's name files moved since last run?
PLACESP = _os.environ.get('ANCHOR_PLACES') or _os.path.join(
    M, 'ops', 'match-anchors-places.tsv')
PLACES = {}              # show id -> the readers' places for it, read once in main()
PLACES_MOVED = True      # has the places file itself moved since the last run?
LOST = {}                # show id -> [[order, why]] for the shows this run read


def sha(s):
    return hashlib.sha1(s.encode('utf-8', 'surrogateescape')).hexdigest()


def names_signature():
    """the two files the printed names come from, by size and mtime.  One stat each."""
    out = []
    for kind in ('characters', 'units'):
        p = _os.path.join(M, 'data', '%s.json' % kind)
        try:
            st = _os.stat(p)
            out.append([kind, int(st.st_mtime_ns), st.st_size])
        except OSError:
            out.append([kind, 0, 0])
    return sha(json.dumps(out))


def load_json(p, default):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_reread(lost_by_show):
    """ops/match-anchors-reread.tsv -- THE ROWS THAT MUST GO BACK TO A READER ((4) of
    lane JUMPTABLE1's order).  One line a lost place: the show, the match, and why its
    link went.  It is written whole every run from the sidecar's own record, so it is
    always the present state and never a log that grows; an emptied list is an empty
    file, never a missing one."""
    p = _os.path.join(M, 'ops', 'match-anchors-reread.tsv')
    rows = []
    for sid in sorted(lost_by_show or {}):
        for item in lost_by_show[sid] or []:
            rows.append('%s\t%s\t%s' % (sid, item[0], item[1]))
    _os.makedirs(_os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('show_id\torder\twhy\n')
        for r in rows:
            f.write(r + '\n')
    return len(rows)


def wing_order(shard_dir):
    """the rollout queue.  ops/match-anchors-wings.txt names the wings that go first, one a
    line (# comments ignored); every other wing follows it, the biggest holdings first, so
    the slow way in starts where a reader is most likely to be standing."""
    named = []
    try:
        with open(WINGS, encoding='utf-8') as f:
            for line in f:
                line = line.split('#')[0].strip()
                if line:
                    named.append(line)
    except OSError:
        pass
    rest = []
    for w in sorted(_os.listdir(shard_dir)):
        if w.startswith('_') or w in named:
            continue
        if _os.path.isdir(_os.path.join(shard_dir, w)):
            n = len(load_json(_os.path.join(shard_dir, w, 'shows.json'), []))
            rest.append((-n, w))
    return [w for w in named if _os.path.isdir(_os.path.join(shard_dir, w))] + \
           [w for (_n, w) in sorted(rest)]


def clean_pages(paths):
    """TAKE EVERY MARK OFF THESE PAGES (JUMPTABLE1V, fault 5).  A show that was stamped
    and is later passed over -- its row loses its matches or its page, its document is
    gone or has fallen to one block, two shows come to share its page -- used to keep its
    old list and its old anchors standing, with the gate no longer looking at them and
    ANCHOR_OFF no longer reaching them.  A page nobody stamps is a page nobody has marked:
    every skip goes through here first."""
    n = 0
    for p in paths:
        if not _os.path.exists(p):
            continue
        s0 = open(p, encoding='utf-8', errors='surrogateescape').read()
        s1 = R.strip_page(s0)
        if s1 != s0:
            open(p, 'w', encoding='utf-8', errors='surrogateescape').write(s1)
            n += 1
    return n


def stamp_show(show, namemap, state, owned):
    """one show, every part of it.  Returns (written_pages, rows_by_order, tiers).
    An empty rows_by_order means "this show has no anchors": the caller then takes the
    anchor rows off its matches, and the pages have already been cleaned here."""
    page = show.get('page') or ''
    if not page:
        return 0, {}, {}
    paths = [p for p in R.page_chain(M, page, owned) if _os.path.exists(p)]
    if not paths:
        return 0, {}, {}

    # THE SIDECAR, AND WHY AN ORDINARY CYCLE COSTS NOTHING.  Tying a show means reading
    # every page of it and walking its lines: 0.26 s a show measured, which over ~20,000
    # shows would be 87 minutes ON EVERY PREFLIGHT if it were done again each time.  So a
    # show whose pages have not moved (mtime and size, the cheap test, as the plan has it)
    # and whose own match rows have not changed is skipped whole -- which on an ordinary
    # cycle is all but the handful a wave landed.  A page edited by ANY hand, a fixer's or
    # a re-mine's, changes its mtime, so nothing can go stale behind this.
    want = []
    for p in paths:
        try:
            st = _os.stat(p)
        except OSError:
            return 0, {}, {}
        want.append([_os.path.relpath(p, M), int(st.st_mtime_ns), st.st_size])
    # THE ROW'S OWN CONTENT, ALL OF IT THE PROOF READS (ROUND 5, 3): both men, the WINNER
    # or the declared result, the order, and the stipulation the list prints.  It left the
    # winner out, so a corrected winner did not even reach the table test -- the show was
    # "held" and kept a link the text no longer proved (JUMPBUILD1V, round 4, 2).
    rowkey = sha(json.dumps([[m.get('order'), m.get('sides'), m.get('stipulation'),
                              m.get('winner_side'), m.get('result')]
                             for m in (show.get('matches') or [])], sort_keys=True))
    # AND THE NAMES THEMSELVES, when the registry's own name files have moved (JUMPBUILD1V,
    # fault 3). The rows key on ids, so when a name is LATER WITHHELD the ids do not change,
    # the pages do not change, and the old name would stand in the list for ever while the
    # gate reddened with nothing to mend it. The label key is only computed when
    # characters.json or units.json has actually moved, so an ordinary cycle never pays for
    # it and a cycle after a withholding re-stamps exactly the shows that print that name.
    labelkey = ''
    if NAMES_MOVED:
        labelkey = sha(json.dumps(
            [[R.side_label(namemap(), s) for s in (m.get('sides') or [])]
             for m in (show.get('matches') or [])], sort_keys=True))
    # AND THE ANCHOR ROWS AS THEY NOW STAND.  A wave, or any other hand, can change an
    # anchor row in shows.json while the pages sit still; the gate then reddens and the
    # show was "held", so no ordinary run ever mended it (JUMPBUILD1V, round 3, 5).  The
    # memo carries the rows' own key, so a row somebody else touched is tied again.
    ankey = sha(json.dumps([[m.get('order'), m.get('anchor')]
                            for m in (show.get('matches') or [])
                            if isinstance(m, dict) and m.get('anchor')], sort_keys=True))
    memo = state['pages'].get(show['id'])
    if memo and memo[:2] == [want, rowkey] and memo[3:4] == [ankey] \
            and not PLACES_MOVED \
            and (not NAMES_MOVED or memo[2:3] == [labelkey]):
        return 0, None, {}          # None: nothing moved, so the rows are left alone

    # EVERY DOCUMENT DIV OF EVERY PART, in the order a reader meets them: that is the
    # order the readers' sheets numbered the lines in, and one cswa page carries
    # twenty-two of them.
    raw, docs, path_of = {}, [], {}
    for p in paths:
        s = R.strip_page(open(p, encoding='utf-8', errors='surrogateescape').read())
        raw[p] = s
        base = _os.path.basename(p)
        path_of[base] = p
        for (a, b) in R.doc_spans(s):
            docs.append((base, s[a:b], a))
    if not docs:
        return clean_pages(paths), {}, {}    # no document: no marks either (fault 5)

    # THE PLACES, AND WHAT THEY COST.  Reading a show is now only: walk its blocks once,
    # look up the lines the places name, and check the rows.  There is no vocabulary and
    # no search for an opening, so a show costs about what reading its pages costs, and a
    # show with no place costs nothing at all -- it never gets this far.
    kind, status, rows, lost = R.places_rows(show, namemap(), docs,
                                             PLACES.get(show['id']) or [])
    if status != 'OK':                       # ONE-BLOCK, NO-DOC: no marks either (fault 5)
        return clean_pages(paths), {}, {}
    # EVERY RUN THAT READS A SHOW SAYS AFRESH WHAT IT LOST, the empty list included: a
    # show whose place has been mended leaves the re-reading list by itself.
    LOST[show['id']] = [[o, w] for (o, w) in lost]

    per_page, tied, anchors, tiers, orders = {}, {}, {}, {}, {}
    for mt in (show.get('matches') or []):
        if isinstance(mt, dict):
            tiers[mt.get('order')] = 'none'
    for (order, tier, base, off, h, text, seq, cls) in rows:
        tiers[order] = tier
        if tier == 'none' or base not in path_of:
            continue
        path = path_of[base]
        aid = R.anchor_id(order)
        anchors[order] = {'id': aid, 'page': '/' + _os.path.relpath(path, M).replace(_os.sep, '/'),
                          'w': h, 'tier': tier, 'by': cls}
        # the list stands on the show's FIRST page; a match anchored on a later part is
        # linked by that part's own name, or the link would lead nowhere (four of the
        # trial's places).  A link within the page stays the bare fragment.
        tied[order] = aid if path == paths[0] else '%s#%s' % (base, aid)
        orders[order] = seq                      # the billing's order, off that very line
        per_page.setdefault(path, []).append((off, aid, kind))

    nav = R.nav_html(show, namemap(), tied, orders)
    # NO LIST, NO ANCHORS (lane JUMPTABLE1).  nav_html gives nothing back when a side of
    # this show has no name in the registry -- the list would otherwise print an id, and
    # it never does (the coordinator, 28 December).  An anchor with no list is a mark on
    # a page no reader can reach: the page is left exactly as it was served.
    if not nav:
        anchors, per_page, tied = {}, {}, {}
        for o in tiers:
            tiers[o] = 'none'
    written = 0
    for p in paths:
        s = raw[p]
        out = R.stamp_page(s, per_page.get(p, []), nav if p == paths[0] else '')
        before = open(p, encoding='utf-8', errors='surrogateescape').read()
        if out != before:
            open(p, 'w', encoding='utf-8', errors='surrogateescape').write(out)
            written += 1
    # the memo is taken AFTER the writing, so it records the pages as they now stand
    done = []
    for p in paths:
        try:
            st = _os.stat(p)
        except OSError:
            return written, anchors, tiers      # no memo: it will simply be done again
        done.append([_os.path.relpath(p, M), int(st.st_mtime_ns), st.st_size])
    if not labelkey:
        labelkey = sha(json.dumps(
            [[R.side_label(namemap(), s) for s in (m.get('sides') or [])]
             for m in (show.get('matches') or [])], sort_keys=True))
    # the fourth part of the memo -- the anchor rows' own key -- is filled in by the
    # caller, AFTER it has written this run's anchors onto the rows; taken here it would
    # record the rows as they stood BEFORE the stamp and never match again.
    state['pages'][show['id']] = [done, rowkey, labelkey, None]
    return written, anchors, tiers


def main():
    if _live_running('scripts/gate[.]sh|[n]pm run gate', _ROOT):
        print('stamp-match-anchors: a gate is running — skipped')
        return 0
    shard_dir = _os.path.join(M, 'data', 'shards')
    if not _os.path.isdir(shard_dir):
        print('stamp-match-anchors: no data/shards — skipped')
        return 0
    # THE NAMES ARE READ ONLY IF THERE IS WORK.  data/characters.json and data/units.json
    # are 75,000 rows and cost about nine seconds to read, which on a cycle that landed
    # nothing would be nine seconds of preflight spent to decide there is nothing to do.
    _names = {}

    def namemap():
        if not _names:
            _names.update(R.load_names(M) or {'': []})
        return _names
    global NAMES_MOVED, PLACES_MOVED
    # THE PLACES FILE IS THE WHOLE INPUT.  No file, or an empty one, and no page is ever
    # stamped: the fixer is then a thing that takes marks off pages whose places have
    # gone, and nothing else.  Its own sha1 is kept in the sidecar, so a new reading --
    # a pile of answers taken in by the intake -- re-reads every show it touches and no
    # memo can hold an old place on a page.
    try:
        _ptext = open(PLACESP, encoding='utf-8').read()
    except OSError:
        _ptext = ''
    PLACES.update(R.load_places(PLACESP))
    state = load_json(STATE, {})
    state.setdefault('pages', {})
    state.setdefault('shows', {})
    state.setdefault('anchorkeys', {})
    stamped_now = []
    sig = names_signature()
    NAMES_MOVED = state.get('names_sig') != sig
    psig = sha(_ptext)
    PLACES_MOVED = state.get('places_sig') != psig
    t0 = time.time()
    wings = ONLY or wing_order(shard_dir)
    fresh = held = shared = pages = rows_certain = rows_likely = rows_none = 0
    new_pages = waiting = 0
    touched_wings = []

    # A PAGE THAT CARRIES MORE THAN ONE SHOW IS NOT A NIGHT, AND GETS NOTHING.
    # 171 served pages are named by two or more shows -- 943 shows in all, nearly every one
    # of them a "quick results" page holding a whole year of a fed's cards.  "The night's
    # matches" would be a lie on such a page, and the anchors of two shows on one page would
    # overwrite each other (strip-then-stamp: the last show would win, and the gate's first
    # check would redden for the rest).  They are passed over whole, and any mark an earlier
    # run left on them is taken off again.
    # THE COUNT IS OVER EVERY WING AT ONCE, not one wing at a time: JUMPBUILD1V found a page
    # that shows of TWO wings name (grw in-memory-of-the-fallen-1998-05-31), which a per-wing
    # count cannot see, and both wings would then stamp it in turn.
    by_page = {}
    for w in sorted(_os.listdir(shard_dir)):
        sp0 = _os.path.join(shard_dir, w, 'shows.json')
        if not _os.path.exists(sp0):
            continue
        for s in R.rows_of(load_json(sp0, []), 'shows'):
            if s.get('matches') and s.get('page') and s.get('id'):
                by_page.setdefault(s['page'], []).append(s['id'])
    # EVERY PAGE SOME SHOW OWNS, so a night registered part by part cannot walk into its
    # neighbour's page (the THIRD ORDER, 2).
    owned = set(by_page)

    for wing in wings:
        sp = _os.path.join(shard_dir, wing, 'shows.json')
        if not _os.path.exists(sp):
            continue
        doc = load_json(sp, [])
        shows = R.rows_of(doc, 'shows')
        changed = False
        for show in shows:
            if not show.get('matches') or not show.get('page') or not show.get('id'):
                # A SHOW THAT HAS LOST ITS MATCHES OR ITS PAGE AND WAS STAMPED BEFORE
                # (JUMPTABLE1V, fault 5): the old list and the old anchors would stand on
                # that page for ever, unwatched by the gate and out of ANCHOR_OFF's reach.
                # It is cleaned, its anchor rows come off, and it leaves the sidecar.
                if show.get('id') and show['id'] in state['shows']:
                    if show.get('page'):
                        pages += clean_pages(R.page_chain(M, show['page'], owned))
                    for mt in show.get('matches') or []:
                        if isinstance(mt, dict) and mt.pop('anchor', None) is not None:
                            changed = True
                    state['shows'].pop(show['id'], None)
                    state['pages'].pop(show['id'], None)
                    state.get('lost', {}).pop(show['id'], None)
                continue
            # THE WAY BACK (the SECOND ORDER, 4).  ANCHOR_OFF=1 takes every mark off every
            # page and every anchor row out of every shard, and empties the sidecar: the
            # pages go back to the bytes they were served as, and the gate's checks then
            # find nothing because there is nothing left to find.  Run it once and THEN
            # take the line out of ORDER.txt; that order matters, and the hook says so.
            if OFF:
                for mt in show.get('matches') or []:
                    if isinstance(mt, dict) and mt.pop('anchor', None) is not None:
                        changed = True
                for p in R.page_chain(M, show["page"], owned):
                    if not _os.path.exists(p):
                        continue
                    s0 = open(p, encoding='utf-8', errors='surrogateescape').read()
                    s1 = R.strip_page(s0)
                    if s1 != s0:
                        open(p, 'w', encoding='utf-8', errors='surrogateescape').write(s1)
                        pages += 1
                continue
            if len(by_page.get(show['page'], ())) > 1:
                shared += 1
                for mt in show.get('matches') or []:
                    if isinstance(mt, dict) and mt.pop('anchor', None) is not None:
                        changed = True
                for p in R.page_chain(M, show["page"], owned):
                    if not _os.path.exists(p):
                        continue
                    s0 = open(p, encoding='utf-8', errors='surrogateescape').read()
                    s1 = R.strip_page(s0)
                    if s1 != s0:
                        open(p, 'w', encoding='utf-8', errors='surrogateescape').write(s1)
                        pages += 1
                state['pages'].pop(show['id'], None)
                state['shows'][show['id']] = 1
                continue
            seen = state['shows'].get(show['id'])
            # THE CAP COUNTS PAGES THIS RUN WRITES, AND ONLY THE ROLLOUT'S OWN (lane
            # JUMPTABLE1).  A show nobody has read has no place and is passed over for
            # nothing: it is not work, and it must not eat the step.  A show already
            # stamped is re-checked for free from the memo, and a page it has to MEND --
            # a place whose line has gone, a withheld name, a corrected row -- is written
            # whatever the cap says: holding a mend back is how a wrong link stays up.
            if seen is None:
                if not PLACES.get(show['id']):
                    continue
                if CAP and new_pages >= CAP:
                    waiting += 1
                    continue
                fresh += 1
            w, anchors, tiers = stamp_show(show, namemap, state, owned)
            if seen is None:
                new_pages += w
            pages += w
            state['shows'][show['id']] = 1
            if anchors is None:                  # nothing moved: the rows stand as they are
                held += 1
                for mt in show.get('matches') or []:
                    a = mt.get('anchor')
                    t = (a or {}).get('tier') or 'none'
                    rows_certain += t == 'certain'
                    rows_likely += t == 'likely'
                    rows_none += t == 'none'
                continue
            for mt in show.get('matches') or []:
                o = mt.get('order')
                t = tiers.get(o, 'none')
                rows_certain += t == 'certain'
                rows_likely += t == 'likely'
                rows_none += t == 'none'
                a = anchors.get(o)
                if a != mt.get('anchor'):
                    if a:
                        mt['anchor'] = a
                    else:
                        mt.pop('anchor', None)
                    changed = True
            # WHAT THIS RUN TOUCHED, so the gate of this very cycle reads it (the THIRD
            # ORDER, 4), and the key of the rows as they now stand, so a row changed by
            # another hand with the pages untouched is read too.
            stamped_now.append(show['id'])
            ankey = sha(json.dumps(
                [[m.get('order'), m.get('anchor')] for m in (show.get('matches') or [])
                 if isinstance(m, dict) and m.get('anchor')], sort_keys=True))
            state['anchorkeys'][show['id']] = ankey
            memo = state['pages'].get(show['id'])
            if isinstance(memo, list) and len(memo) >= 4:
                memo[3] = ankey          # now the rows are written, the key is true
            if w and wing not in touched_wings:
                touched_wings.append(wing)
        # the rows are written back INSIDE whatever shape the file already had: a shard is
        # a bare array, and a wrapped registry must not be flattened into one.
        if changed:
            with open(sp, 'w', encoding='utf-8') as f:
                json.dump(doc, f, ensure_ascii=False, indent=1)
                f.write('\n')
        # the wings are not broken out of when the cap is reached: a wing further down
        # may hold a show already stamped whose place has gone, and that mend is owed
        # whatever the rollout's step is.  A wing with nothing new to do costs one memo
        # lookup a show.

    if OFF:
        _os.makedirs(_os.path.dirname(STATE), exist_ok=True)
        with open(STATE, 'w', encoding='utf-8') as f:
            json.dump({'pages': {}, 'shows': {}, 'names_sig': '', 'places_sig': ''},
                      f, indent=1)
            f.write('\n')
        write_reread([])            # emptied, never deleted
        print('stamp-match-anchors: ANCHOR_OFF — every mark taken off; pages put back %d; '
              'the sidecar is empty. Now take the line out of scripts/fixers/ORDER.txt. '
              '%.1fs' % (pages, time.time() - t0))
        return 0

    # how many READ shows are still waiting for their step: the ones with a place that
    # this run did not reach.  A show nobody has read is not "still to come", it is not
    # in the work at all, and counting it would have said 20,000 for ever.
    left = sum(1 for sid in PLACES if sid not in state['shows'])
    state['names_sig'] = sig
    state['places_sig'] = psig
    state['stamped'] = sorted(stamped_now)
    state.setdefault('lost', {}).update(LOST)
    for sid in list(state['lost']):
        if not state['lost'][sid]:
            state['lost'].pop(sid)
    reread = write_reread(state['lost'])
    _os.makedirs(_os.path.dirname(STATE), exist_ok=True)
    with open(STATE, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=1, sort_keys=True)
        f.write('\n')
    print('stamp-match-anchors: pages %d (%d of them the rollout\'s step, cap %d) | shows '
          'new %d, held %d, passed over (a page two shows share) %d, waiting for the next '
          'run %d | places %d over %d shows | matches linked %d, not %d | %d read shows '
          'still to come | %d row(s) listed for a new reading | %.1fs'
          % (pages, new_pages, CAP, fresh, held, shared, waiting,
             sum(len(v) for v in PLACES.values()), len(PLACES), rows_certain, rows_none,
             left, reread, time.time() - t0))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
