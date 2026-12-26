"""hub_edges: THE rule by which a frontier row's community_presence sighting becomes a community-presence edge (hook c334).

Board card hub-edges-standardize; the Janitor 2026-10-13 asked whether we still record how hubs evolved (Usenet's rise
and fall, the web hubs and toplists after it). It had fallen off with scale: fix-frontier-held-on-promotion.py marked a
promoted frontier row held and copied its community_presence nowhere, so wings sat on hub sightings that never became
edges in data/affiliations.json. That fixer now calls edges_for() on every row it holds; the coordinator's read-only
standing check (hub-edges-carry) reads this same module out of HEAD, so the rule lives in ONE place.

A module, not a fixer (like gate_detect.py and wing_ids.py beside it): not in ORDER.txt, not in window.sh.

WHY AN INLINE TABLE, NOT A data/ FILE: the variant -> token map below is machinery read by two scripts, not a record.
A data/ file is served, gated and validated as registry; a hub-token table there would be a second hub registry, which
the hub-edges design ruled out (the hub registry IS the frontier's kind:hub rows). The table names only tokens; the
endpoint is decided against live data at run time: a token that is a held wing id -> {"id"}, a token that is a
frontier kind:hub row's own name -> {"name", "unheld": true}, anything else -> no edge (never guessed). A hub row a held
wing names as its OWN frontier row resolves to that wing -> {"id"}, never to the unheld form (hook c546).

THE IDENTIFICATION STANDARD (the wave-1 Opus verify's, restated for the whole curve in the hub-edges -V builder;
docs/SCHEMA.md A8: an acronym overlapping a span is NOT an identification). A sighting counts only through a segment of
its own source that identifies THAT fed:
  * counts: the fed's own posts / address / name on the hub, a hub document naming it, a full-name thread title (unless
    the name is the leading words of another fed's name), a dated directory or address listing naming it;
  * never: a Top 200 / Top 30 tag or a tag register (acronym evidence), a [name-match ...] toplist hit, a year that is
    only a finding aid's harvest date, an index's own span, a receipt that is a workshop read (it cannot be stated in a
    served field), a row the wing's own frontier_distinct names (predecessor / name-twin);
  * period: the years the identifying segments state (else the sighting's first_seen..last_seen), kept only inside the
    wing's own years; none left -> no edge;
  * source: the identifying segments themselves, joined with '; ' -- a plain record statement; one carrying
    land-check.py's own _BANNED narration (read from that script, never re-typed) is not written.

D728 (the Janitor, desk send 2026-10-22 06:48Z; the workshop's GAVELS.md row of that date; hook c455) -- WHOSE ACT IT WAS.
Identifying the fed is not the whole question: "a fed is PRESENT on a hub only by its own act there (its own posts, its
own listing or profile, its own board, its own advert). Its name or address posted by others ... is a MENTION: those
rows stay, under their own label ... and never count toward a hub's present set (D731 filter)". So a carried edge's
nature is READ OFF THE SIGHTING, not fixed: community-presence for the fed's own act, community-mention when every
identifying segment is someone else posting the fed's name or address. The split is the one wave-AFFIL-MENTIONS-1022
(the workshop's fwrestling-census waves, holdings/NOTES.txt) applied to the 88 live rows D728 names, segment by segment, and
it is reused here rather than re-invented -- mention_seg() below is that wave's two families and nothing wider:
  * the eWPlanet URL list (its 85 rows): a source clause that an address for the fed was posted on a hub's forum AND
    that the record of it is a list of the addresses mentioned there (Argyle's list) -- an aggregated list of addresses
    posted by anyone, so no segment of it is attributed to the fed ("that is someone else posting the fed's address");
  * another poster's thread titles (its 3 rows): the fed's full name spelled out in a thread title, which is written by
    whoever started the thread. (A fed's name in a title is still an identification -- it just is not its own act.)
Everything else keeps community-presence, including the near misses the wave kept deliberately: a toplist ranking the
fed's own roster, the fed's own tagged posts or recruitment threads, a hub's own fed directory or address-space listing
(D731 names directory listings and toplists as presence evidence). A sighting that MIXES the two -- thread titles plus
the fed's own posts or its directory listing -- is a PRESENCE: the fed's own act decides it (the wave's 18 such rows).
A URL list in wording neither family covers is left a presence, and is the extension point to re-cut this on, by the
same reading of the rows.
Idempotent, and it never re-judges: an edge the file already holds on the same (a, b) -- of EITHER hub nature -- is
never written again. The old key was (a, b, nature), apply-affiliations-append.py's own dedupe key, which read a
community-mention row on the pair as nothing held and so would have written a second, presence edge beside it (lane
GAPFIX2, 2026-10-22) and flipped by hand what a lane had already judged. The pair is the dedupe; the nature of a held
edge is left exactly as whoever judged it set it.
"""
import ast
import collections
import datetime
import json
import os
import re

NATURE = 'community-presence'          # the fed's own act on the hub
MENTION = 'community-mention'          # its name or address posted there by others (D728; registry-validate's nature)
HUB_NATURES = (NATURE, MENTION)        # the two natures this module writes, and the only ones its dedupe reads

# variant string (a frontier community_presence[].hub, verbatim) -> canonical token
# (the workshop's desk/hub-edges-1013/HUBS.tsv; build-hub-edges.py's VAR, 2026-10-13)
VAR = {
    'rspwf': 'rspwf',
    'rec.sport.pro-wrestling.fantasy': 'rspwf',
    'rec.sport.pro-wrestling.fantasy family (heldwing census pull)': 'rspwf',
    'rec.sport.pro-wrestling.fantasy family': 'rspwf',
    'rspwf-undated-recovered corpus': 'rspwf',
    'rspwf-undated-recovered corpus, Apr-May 1996': 'rspwf',
    'rspwf-undated-recovered corpus, Dec 1996': 'rspwf',
    'rspwf-undated-recovered corpus (326 unique raw hits, all 1996-dated, Feb 8 - Dec': 'rspwf',
    'rspwf-undated-recovered / gg-rspwf-index (rec.sport.pro-wrestling.fantasy corpus)': 'rspwf',
    'gg-rspwf-index h2': 'rspwf',
    'rec.sport.pro-wrestling': 'rspw',
    'rspw': 'rspw',
    'rspw-usenet-1997': 'rspw',
    'rec.games.pbm': 'rec-games-pbm',
    'rec.games.pbm / PBM List directory': 'rec-games-pbm',
    'prodigy': 'prodigy',
    'fwrestling': 'fwrestling',
    'fantasywrestling.com': 'fwrestling',
    'ewnweb.com': 'ewn-ewnweb',
    'ewplanet.com': 'ewplanet.com',
    'ewplanet.net': 'ewplanet.com',
    'r-efeds': 'r/efeds (Reddit)',
    'projectefed.com': 'projectefed.com',
    'efeds.gotop100.com': 'efeds.gotop100.com',
    'top100efeds.gotop100.com': 'top100efeds.gotop100.com',
    'top100.ewmania.com': 'top100.ewmania.com',
    'ewmania.com': 'ewmania.com',
    'efeduniverse.com': 'efeduniverse.com',
    'theewe.net': 'theewe.net',
    'ewhosting.com': 'ewhosting.com',
    'ddwww.com': 'ddwww.com (DWW Top 250)',
    'revolutionstudios.org': 'revolutionstudios.org',
    'ewsworld.com': 'ewsworld.com',
    'ringcrew.com': 'ringcrew.com',
    'aogames.net': 'aogames.net',
    'top-rope.com': 'top-rope.com',
    'start.topsitelists.com/wrestle200': 'wrestle200 (start.topsitelists.com)',
    'slike.com': 'Slike (slike.com)',
    'ultimowrestling.com': 'ultimowrestling.com',
    'ewplace.com': 'ewplace.com',
    'undiscovered-caw-talent-wiki': 'Undiscovered CAW Talent Wiki (undiscovered-caw-talent.fandom.com)',
    # hook c470 (lane HUBVAR, 2026-10-23): primetimecentral.net is PTC's OWN domain (its forum; the ptc record's 2019 revival and
    # accession-0160 board), so the token is the held wing ptc, never the frontier hub row named for the forum: as a hub-row
    # name the endpoint was {name, unheld} and the (a, b) dedupe missed the held ptc twins, re-appending rows a wave retired.
    'primetimecentral.net': 'ptc',
    'pbm-list': 'pbm.com',                                   # the kind:hub row's own name (HUBS.tsv's label drifted)
    'AOL Member Leagues section': 'AOL Grandstand \u2014 the wrestling area (hub, walled garden)',   # ditto
    'rec.games.frp': 'rec.games.frp',
    "worldchat.com (Contact A, 'Atlantic Edition')": 'worldchat.com',
    'Android II BBS (Atlanta, GA)': 'Android II BBS (Atlanta, GA)',
}


def token(hub, src):
    """canonical token for a sighting, or None. The bare 'usenet' bucket resolves only from its own source text."""
    if hub in VAR:
        return VAR[hub]
    if hub == 'usenet':
        s = src or ''
        if re.search(r'rec\.sport\.pro-wrestling\.fantasy|rspwf', s, re.I):
            return 'rspwf'
        if re.search(r'rec\.sport\.pro-wrestling\b|rspw\b', s, re.I):
            return 'rspw'
        if re.search(r'rec\.games\.pbm', s, re.I):
            return 'rec-games-pbm'
    return None


# ---- the segment classifier (build-hub-edges-v.py, the verified standard, 2026-10-13)
UNSERVED = re.compile(r'\blane\b|dossier|msg_id|workshop|digest |corpus-[A-Z]|WAVE-|\.md\b|packet W|'
                      r'raw articles at the workshop|intelligence pass', re.I)
ACR_TOP = re.compile(r'Top ?\d+ (lists|rankings)|Tag Team 200|\bTop 30\b', re.I)
ACR_REG = re.compile(r'fed register|threads? tagged \[|SPAN NOT ADOPTED|acronym collides|tag corpus|'
                     r'-tagged posts|posts tagged \[|tagged posts', re.I)
CONTEXT = re.compile(r'^the gg-rspwf-index thread register, rec\.sport\.pro-wrestling\.fantasy thread index \d{4}-\d{4}$'
                     r'|^the pbm\.com census$')
NAMEMATCH = re.compile(r'\[name-match|not verified to be the same|may belong to another fed', re.I)
TITLES = re.compile(r'thread titles .*full name spelled out', re.I)
HARVEST = re.compile(r'finding-aid harvest', re.I)
WINDOW = re.compile(r"Argyle's list|current list|frozen .* list edition|Wayback Machine's listing|"
                    r'fed directory|dirlisting', re.I)
YR = re.compile(r'\b(19[89]\d|20[0-2]\d)\b')
# ---- D728's own act test (wave-AFFIL-MENTIONS-1022's two families, hook c455). BOTH clauses are required for the URL
# list: an address posted on a hub's forum is the fed's own act when the fed posted it (an advert) -- what makes the
# eWPlanet rows someone else's act is that the record is a list of every address MENTIONED there, by anyone.
URLLIST_ADDR = re.compile(r"web address(?:es)?(?: for [^;|]{0,60}?)? (?:was |were )?posted on the\b", re.I)
URLLIST_WHOSE = re.compile(r"Argyle's list|list of every address mentioned", re.I)
# _BANNED's own \bmsg_id\b misses the plural (build-wave-1.py, 2026-10-13)
EXTRA_BANNED = re.compile(r'msg_ids', re.I)


_SEG_SPLIT = re.compile(r' \| | ;; |; (?=the |rec\.|RSPWF|RSPW|address )')


def segments(src):
    """the -V builder's split, except never inside [...]: a bracketed hedge ('[SPAN NOT ADOPTED ...; the thread run may
    belong to another fed ...]') stays with the segment it qualifies instead of being read as a segment of its own."""
    s, out, last = src or '', [], 0
    for m in _SEG_SPLIT.finditer(s):
        if s.count('[', 0, m.start()) > s.count(']', 0, m.start()):
            continue
        out.append(s[last:m.start()]); last = m.end()
    out.append(s[last:])
    return [x.strip() for x in out if x.strip()]


def classify(seg):
    """-> (why, tier); tier in {'strict', 'snap'} identifies; 'context' is skipped; None does not identify."""
    if CONTEXT.match(seg):
        return 'index span, not the fed\'s', 'context'
    if NAMEMATCH.search(seg):
        return 'same-name toplist hit (name-match, not verified)', None
    if HARVEST.search(seg):
        return 'harvest-dated (the finding aid\'s year)', None
    if UNSERVED.search(seg):
        return 'receipt is a workshop read (cannot be served)', None
    if ACR_TOP.search(seg):
        return 'acronym only (Top 200 tag)', None
    if ACR_REG.search(seg):
        return 'acronym only (tag register)', None
    if TITLES.search(seg):
        return 'full name in thread titles', 'strict'
    if WINDOW.search(seg):
        return 'dated listing naming the fed', 'snap'
    return 'the fed\'s own posts / address / a hub document', 'strict'


def mention_seg(seg):
    """D728: -> why this identifying segment is someone ELSE's act, or None when it is the fed's own.

    Read off wave-AFFIL-MENTIONS-1022's judgement of the rows D728 names (its holdings/NOTES.txt), not re-invented:
    its two families are the eWPlanet URL list and another poster's thread titles. Anything else is the fed's own act,
    which is also what keeps the wave's deliberate presences (a hub's own fed directory or address-space listing, a
    toplist of the fed's own roster, the fed's own tagged posts and recruitment threads) presences.
    """
    if TITLES.search(seg):
        return 'the fed\'s full name in another poster\'s thread title(s)'
    if URLLIST_ADDR.search(seg) and URLLIST_WHOSE.search(seg):
        return 'an address for the fed in a list of the addresses posted on the hub by anyone'
    return None


def seg_years(seg, fs, ls):
    m = re.search(r'thread title\(s\), (\d{4})-(\d{4})', seg)
    if m:
        return set(range(int(m.group(1)), int(m.group(2)) + 1))
    if fs is None:
        return set()
    return set(range(fs, (ls or fs) + 1))


def wing_range(p):
    ys = [int(y) for y in YR.findall(str(p.get('years') or ''))]
    for k in ('founded', 'closed'):
        d = (p.get(k) or {}).get('date') if isinstance(p.get(k), dict) else p.get(k)
        ys += [int(y) for y in YR.findall(str(d or ''))]
    if not ys:
        return None
    closed = p.get('closed') if isinstance(p.get('closed'), dict) else {}
    open_end = str(closed.get('date') or '').lower() in ('', 'unknown', 'none', 'open', 'active')
    return (min(ys), None if open_end and not YR.search(str(p.get('years') or '')) else max(ys))


def nname(s):
    s = re.sub(r'\(.*?\)', ' ', s or '').lower()
    return ' '.join(re.findall(r'[a-z0-9]+', s))


def banned_re(root):
    """land-check.py's own _BANNED, read out of the script that enforces it (law-not-paraphrase)."""
    src = open(os.path.join(root, 'scripts/ops/land-check.py'), encoding='utf-8').read()
    m = re.search(r'_BANNED = _lre\.compile\(\s*(.*?)\n\s*_lre\.I\)', src, re.S)
    if not m:
        raise RuntimeError('land-check.py _BANNED not found')
    return re.compile(ast.literal_eval('(' + m.group(1).rstrip().rstrip(',') + ')'), re.I)


def edge_key(e):
    return (json.dumps(e.get('a'), sort_keys=True), json.dumps(e.get('b'), sort_keys=True), e.get('nature'))


def pair_key(e):
    """(a, b) alone: THIS module's dedupe (D728, hook c455). A pair this file already states, as a presence or as a
    mention, is held -- the nature it was judged at is never overwritten and never doubled up on."""
    return (json.dumps(e.get('a'), sort_keys=True), json.dumps(e.get('b'), sort_keys=True))


class Context:
    def __init__(self, promotions, frontier_rows, affiliations, banned):
        self.pid = {p['id']: p for p in promotions if isinstance(p, dict) and p.get('id')}
        self.hub_rows = {r.get('name') for r in frontier_rows if isinstance(r, dict) and r.get('kind') == 'hub'}
        self.have = {edge_key(e) for e in affiliations if isinstance(e, dict)}
        # the dedupe (D728, hook c455): the (a, b) pairs this file already states AS A HUB EDGE, either nature. Only
        # the two hub natures count -- an ownership or alliance edge between the same two ids says nothing about
        # whether the fed was on the hub, so it must not dedupe a hub sighting away.
        self.pairs = {pair_key(e) for e in affiliations
                      if isinstance(e, dict) and e.get('nature') in HUB_NATURES}
        self.banned = banned
        self.year_now = datetime.date.today().year
        alln = {nname(r.get('name')) for r in frontier_rows if isinstance(r, dict)}
        alln |= {nname(p.get('full_name') or p.get('name')) for p in self.pid.values()}
        alln.discard('')
        self._by_first = collections.defaultdict(list)
        for n in alln:
            self._by_first[n.split()[0]].append(n)
        self.fr_ptr, self.by_name = {}, {}
        for p in self.pid.values():
            for n in [p.get('frontier_row')] + list(p.get('frontier_rows') or []):
                if n:
                    self.fr_ptr.setdefault(n, p['id'])
            for n in (p.get('name'), p.get('full_name')):
                if n:
                    self.by_name.setdefault(n, p['id'])

    def prefix_twin(self, name):
        n = nname(name)
        return bool(n) and any(o != n and o.startswith(n + ' ') for o in self._by_first[n.split()[0]])

    def endpoint(self, tok):
        if tok in self.pid:
            return {'id': tok}
        # hook c546 (lane REFEDSFIX1, 2026-10-31; board card refeds-affil-rewriter-1031): a hub token that a HELD WING
        # names as its own frontier row IS that wing, never an unheld {name} endpoint. c470 fixed this one token at a
        # time (primetimecentral.net -> the held ptc); r-efeds was minted off the hub row 'r/efeds (Reddit)' after that,
        # so VAR's token stayed the row's name, the endpoint came back {name, unheld}, the (a, b) dedupe did not see the
        # 26 held {'id': 'r-efeds'} twins, and this module re-appended all 26 unheld rows every window (a wave retired
        # them on 10-30; window 735 wrote them back). Resolved against the live join map (fr_ptr: held_as /
        # frontier_row / frontier_rows), so the next wing minted off a hub row needs no edit to VAR.
        _w = self.fr_ptr.get(tok)
        if _w in self.pid:
            return {'id': _w}
        if tok in self.hub_rows:
            return {'name': tok, 'unheld': True}
        return None

    def join(self, row):
        """the wing a held/mined frontier row was promoted to, by a museum-recorded join only (never a url match)."""
        if row.get('held_as') in self.pid:
            return row['held_as']
        if row.get('name') in self.fr_ptr:
            return self.fr_ptr[row['name']]
        m = None
        for m in re.finditer(r'Held as (.+?) \(\d{4}-\d\d-\d\d\)', row.get('notes') or ''):
            pass
        return self.by_name.get(m.group(1)) if m else None

    def edges_for(self, row, wing):
        """-> (edges, skips): the hub edges this row's sightings identify for `wing` and the file does not hold yet;
        skips = [(hub string, why)] for every sighting left alone.

        Each edge's nature is D728's (community-presence for the fed's own act, community-mention when every
        identifying segment is someone else's), and a pair the file already holds at EITHER nature is skipped as
        'edge already held' -- the exact string fix-frontier-held-on-promotion.py reads to keep quiet about it. A pair
        this call returns is registered, so two frontier rows on one wing and hub cannot yield two edges in one run.
        """
        p = self.pid.get(wing)
        skips, groups = [], collections.OrderedDict()
        if not p:
            return [], [('-', 'wing %s is not a held promotion' % wing)]
        rg = wing_range(p)
        distinct = set(p.get('frontier_distinct') or [])
        for e in row.get('community_presence') or []:
            if not isinstance(e, dict):
                continue
            hub, src = e.get('hub') or '', e.get('source') or ''
            tok = token(hub, src)
            if not tok:
                skips.append((hub, 'hub string maps to no hub token')); continue
            if tok == wing:
                skips.append((hub, 'the wing is the hub itself')); continue
            b = self.endpoint(tok)
            if not b:
                skips.append((hub, 'token %s is neither a held wing nor a frontier kind:hub row' % tok)); continue
            if b.get('id') == wing:
                # hook c546: the same test as `tok == wing` above, re-made after the endpoint resolves -- a wing minted
                # off a hub row is the hub itself when its own row is the sighting's hub, and must not edge to itself.
                skips.append((hub, 'the wing is the hub itself')); continue
            if row.get('name') in distinct:
                skips.append((hub, 'the wing names this row frontier_distinct (predecessor / name-twin)')); continue
            fs = e.get('first_seen') if isinstance(e.get('first_seen'), int) else None
            ls = e.get('last_seen') if isinstance(e.get('last_seen'), int) else fs
            if fs is None:
                skips.append((hub, 'undated sighting')); continue
            if not rg:
                skips.append((hub, 'the wing states no years to hold the period against')); continue
            years, keep, why = set(), [], []
            for seg in segments(src):
                w, tier = classify(seg)
                if tier == 'context':
                    continue
                if tier is None:
                    why.append(w); continue
                if w.startswith('full name in thread titles') and self.prefix_twin(row.get('name')):
                    why.append('same-name (the name leads another fed\'s name)'); continue
                ys = {y for y in seg_years(seg, fs, ls)
                      if y >= rg[0] and (rg[1] is None or y <= rg[1]) and y <= self.year_now}
                if not ys:
                    why.append('out of the wing\'s own years'); continue
                years |= ys; keep.append(seg)
            if not keep:
                skips.append((hub, '; '.join(sorted(set(why))) or 'no identifying segment')); continue
            g = groups.setdefault(tok, {'b': b, 'years': set(), 'src': [], 'own': False})
            g['years'] |= years
            for s in keep:
                # D728: whose act each identifying segment is. One of the fed's own makes the edge a presence.
                if mention_seg(s) is None:
                    g['own'] = True
                if s not in g['src']:
                    g['src'].append(s)
        edges = []
        for tok, g in groups.items():
            lo, hi = min(g['years']), max(g['years'])
            src = '; '.join(g['src'])
            bad = self.banned.search(src) or EXTRA_BANNED.search(src)
            if bad:
                skips.append((tok, 'source carries workshop narration (%s)' % bad.group(0))); continue
            edge = {'a': {'id': wing}, 'b': g['b'], 'nature': NATURE if g['own'] else MENTION,
                    'period': str(lo) if lo == hi else '%d–%d' % (lo, hi), 'source': src}
            if pair_key(edge) in self.pairs:
                skips.append((tok, 'edge already held')); continue
            self.pairs.add(pair_key(edge))
            edges.append(edge)
        return edges, skips
