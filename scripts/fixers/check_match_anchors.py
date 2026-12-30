#!/usr/bin/env python3
"""check_match_anchors — THE GATE'S FOUR CHECKS on the links that land on the exact match
(lane JUMPBUILD1, 2026-12-28; the Janitor's D1085).

scripts/validate.mjs runs this and folds every line it prints into its own errors, so the
gate exits non-zero on any of them (invariant 1).  IT LIVES IN PYTHON, BESIDE THE RULE, ON
PURPOSE: the hash the gate compares is the hash the fixer wrote, and both come out of
match_anchor_rule.norm().  Ported into JavaScript it would be two copies of one rule, and
the day they drifted the gate would redden every page on the site or none of them.

  1. EVERY ANCHOR THE LIST POINTS AT IS ON ITS PAGE, EXACTLY ONCE.  A dangling #m3 sends a
     reader nowhere; a doubled one sends him to whichever came first.
  2. EVERY STORED WORD HASH STILL MATCHES THE LINE THE ANCHOR SITS ON.  This is the whole
     reason the key is the words: a document that was re-mined and whose line changed is
     caught here and re-tied on the next preflight, and a document merely re-wrapped is
     not.
  3. THE ANCHORS RUN IN MATCH ORDER, down the page and across the parts of a show posted in
     several.  A crossed pair means the tie is wrong, whatever its tier says.
  4. NO ANCHOR SITS ON A REDACTED LINE, AND THE LIST NAMES NOBODY THE REGISTRY DOES NOT
     HOLD.  The list is generated from the match rows, so it inherits their privacy; this
     says so out loud, and catches a registry id printed where a name belongs.

THERE IS NO 'LIKELY' TIER (the THIRD ORDER): every anchor the registry holds is a link the
list offers, so every one of them is checked here, and an anchor on no page is a finding.

usage: python3 -B -I check_match_anchors.py [MUSEUM_ROOT]   (one finding a line; silent = clean)"""
import hashlib
import html as htmllib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match_anchor_rule as R  # noqa: E402

REDACTED = re.compile(
    r'<span class="redacted">|\[(?:redacted|name withheld|detail withheld)[^\]]*\]')
LI = re.compile(r"<li>(.*?)</li>", re.S)
STIP = re.compile(r'<span class="jump-stip">.*?</span>', re.S)
A_TEXT = re.compile(r'<a href="#(m\d+)">(.*?)</a>', re.S)
TAG = re.compile(r"<[^>]+>")


def part_no(name):
    m = R.PART_RE.match(name)
    return int(m.group(2)) if m else 0


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else (
        os.environ.get('MUSEUM_ROOT')
        or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    shard_dir = os.path.join(root, 'data', 'shards')
    if not os.path.isdir(shard_dir):
        return 0

    # ============================================================================
    # WHAT THIS GATE READS (the coordinator's SECOND ORDER, 5).  Reading every
    # anchored show on every gate cost 40 s for 1,250 shows and would be about
    # eight minutes at the whole archive -- on every gate (JUMPBUILD1V measured
    # it).  So by default it reads only the shows whose PAGES HAVE MOVED since
    # the fixer last stamped them, which the fixer's own sidecar records; those
    # are the handful a landing touched, and every other show was checked on the
    # gate that stamped it.  --all reads the whole archive and is what the weekly
    # standing check runs.  The sidecar missing (or a show not in it) means READ
    # IT: this never skips on ignorance, only on a recorded match.
    # ============================================================================
    scope_all = '--all' in sys.argv or os.environ.get('MATCH_ANCHORS_SCOPE') == 'all'
    sidecar, stamped, keys = {}, set(), {}
    if not scope_all:
        try:
            with open(os.path.join(root, 'ops', 'match-anchors-state.json'),
                      encoding='utf-8') as f:
                st = json.load(f) or {}
            sidecar = st.get("pages") or {}
            # WHAT THIS VERY LANDING STAMPED (the THIRD ORDER, 4). The fixer records each
            # page's mtime AFTER it writes, so a page it has just stamped looks "unmoved"
            # and the gate of that same cycle would have skipped exactly the work that
            # cycle did, leaving it to the weekly read (JUMPBUILD1V, round 2, fault 4).
            # The fixer now also names the shows it touched this run, and they are always
            # read. The anchor rows' own key is compared too, so a row changed by another
            # hand with the pages untouched is read as well.
            stamped = set(st.get("stamped") or [])
            keys = st.get("anchorkeys") or {}
        except (OSError, ValueError):
            sidecar, stamped, keys = {}, set(), {}

    def anchorkey(rows):
        return hashlib.sha1(json.dumps(
            [[m.get('order'), m.get('anchor')] for m in rows],
            sort_keys=True).encode('utf-8')).hexdigest()

    def recorded_key(show_id):
        return keys.get(show_id)

    def unmoved(show_id):
        # NAMED `sidecar`, NOT `side`.  It was `side`, and the 4b loop below reused that
        # same name for a match's side; the first show whose pages had moved turned it
        # into a list and the next call here raised AttributeError, so validate.mjs
        # reported "the match-anchor checks did not happen" and the gate went red for
        # everybody -- on exactly the cycle the check was needed (JUMPBUILD1V, round 2,
        # fault 3). The test for it moves a page: root-cases, case "a page moved".
        memo = sidecar.get(show_id)
        if not memo or not isinstance(memo, list) or not memo[0]:
            return False
        for rec in memo[0]:
            try:
                rel, mtime, size = rec
                st = os.stat(os.path.join(root, rel))
            except (OSError, TypeError, ValueError):
                return False
            if int(st.st_mtime_ns) != mtime or st.st_size != size:
                return False
        return True

    namemap = R.load_names(root)
    cache, parsed = {}, {}

    def page(rel):
        if rel not in cache:
            p = os.path.join(root, rel.lstrip('/'))
            try:
                cache[rel] = open(p, encoding='utf-8', errors='surrogateescape').read()
            except OSError:
                cache[rel] = None
        return cache[rel]

    def anchors_of(rel):
        """the page read ONCE, not once per match row (JUMPBUILD1V: the old code
        re-parsed a 380 KB card for every one of its fourteen matches)."""
        if rel not in parsed:
            s = page(rel)
            parsed[rel] = R.read_page_anchors(s) if s is not None else ({}, [])
        return parsed[rel]

    n = 0
    for wing in sorted(os.listdir(shard_dir)):
        sp = os.path.join(shard_dir, wing, 'shows.json')
        if not os.path.exists(sp):
            continue
        try:
            with open(sp, encoding='utf-8') as f:
                shows = R.rows_of(json.load(f), 'shows')
        except (OSError, ValueError):
            continue
        for show in shows:
            rows = [m for m in (show.get('matches') or [])
                    if isinstance(m, dict) and m.get('anchor')]
            if not rows or (not scope_all and unmoved(show.get('id'))
                            and show.get('id') not in stamped
                            and anchorkey(rows) == recorded_key(show.get('id'))):
                continue
            seq = []
            for mt in rows:
                a = mt['anchor']
                s = page(a.get('page') or '')
                if s is None:
                    print('%s: match %s anchors on %s, which is not served'
                          % (show.get('id'), mt.get('order'), a.get('page')))
                    n += 1
                    continue
                on_page, links = anchors_of(a.get("page") or "")
                found = on_page.get(a['id']) or []

                # ---- 1. there, and exactly once.  EVERY STORED ANCHOR, not only the ones
                # the list happens to link: an id the registry holds and the page does not
                # went unchecked while that condition stood (JUMPBUILD1V, round 2, fault 4
                # case 3: an anchor set to m999 drew no finding at all).  Since the rule
                # keeps no un-linked anchors any more, a stored anchor IS a link.
                if len(found) != 1:
                    print('%s: #%s is on %s %d times, and the registry holds it as this '
                          'match\'s anchor (it must be there exactly once)%s'
                          % (show.get('id'), a['id'], a['page'], len(found),
                             '' if a['id'] in links else " -- and the night's matches does"
                             " not link it, so the list and the page disagree"))
                    n += 1
                if not found:
                    continue
                text = found[0][0]

                # ---- 2. the words are still the words
                if R.anchor_hash(text) != a.get('w'):
                    print('%s: match %s anchors on %s#%s, whose words have changed since it '
                          'was tied (stored %s, now %s) — the tie is stale'
                          % (show.get('id'), mt.get('order'), a['page'], a['id'],
                             a.get('w'), R.anchor_hash(text)))
                    n += 1

                # ---- 4a. never on a line the privacy machinery has redacted
                if REDACTED.search(text):
                    print('%s: match %s anchors on a redacted line of %s#%s'
                          % (show.get('id'), mt.get('order'), a['page'], a['id']))
                    n += 1
                seq.append((part_no(os.path.basename(a['page'])), s.find('id="%s"' % a['id']),
                            mt.get('order')))

            # ---- 3. in match order, down the page and across the parts
            for i in range(1, len(seq)):
                if seq[i][:2] <= seq[i - 1][:2]:
                    print('%s: match %s anchors at or above match %s — the anchors cross, so '
                          'one of the two ties is wrong'
                          % (show.get('id'), seq[i][2], seq[i - 1][2]))
                    n += 1
                    break

            # ---- 4b. the list names nobody the registry does not hold
            first = (show.get('matches') or [{}])[0].get('anchor') or {}
            s = page(first.get('page') or show.get('page') or '')
            if not s:
                continue
            nav = R.NAV_BLOCK.search(s)
            if not nav:
                continue
            want = set()
            for mt in show.get('matches') or []:
                for side in mt.get('sides') or []:
                    lab = R.side_label(namemap, side)
                    if lab:
                        want.add(R.norm(lab))
            for m in LI.finditer(nav.group(0)):
                # the stipulation is not a name, and the dash before it is drawn by the
                # stylesheet, so it has to come off by its own span and not by a dash
                row = STIP.sub('', m.group(1))
                label = htmllib.unescape(TAG.sub('', row))
                for part in re.split(r'\s+vs\.\s+', label.strip()):
                    part = R.norm(part)
                    if part and part not in want:
                        print('%s: the night\'s matches names "%s", which is not a name the '
                              'registry holds for a side of this show'
                              % (show.get('id'), part[:60]))
                        n += 1
    return 0 if n == 0 else 0      # validate.mjs counts the lines; the rc is its own


if __name__ == '__main__':
    raise SystemExit(main())
