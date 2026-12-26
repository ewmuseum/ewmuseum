"""THE ONE DOOR'S ADDRESS TEST, IN ONE PLACE (lane DOORADDR1 round 3, 2026-12-25).

Why this file exists. add-frontier-rows.py is THE ONE DOOR, and scripts/ops/land-check.py's hook
c291 judges a wave's frontier-rows.json exactly as that door would land it -- so c291 carried a
COPY of the door's duplicate test. The copy was written against the door of before DOORADDR1 (a
name already listed meant "already there", whatever address came with the row), and when the door
learned better the two stopped agreeing about what a frontier row does: the landing check said
"already on file, skipped" for rows the door now files, corrects, or holds as a wing's own.

c291 already refuses to keep a second copy of the door's wave globs and LEGACY map -- it reads
them out of the door's source at run time. It cannot import the door itself: the door is a script
that writes data/frontier.json the moment it is read. So the test the two must share lives here,
in a module that does nothing when imported, and the door and c291 both call it. One rule, one
place, like the door itself.

Nothing in here asks a host, and nothing writes. It reads exactly one file, the hold list, through
read_holds, and only when a caller asks it to; every other input is passed in.
"""
import os as _os
import re

__all__ = ['PLAIN_SEEN', 'nu', 'ck', 'bare_addr', 'wing_index', 'public_listing', 'listing_note',
           'verdict', 'is_correction', 'holds_path', 'read_holds', 'HOLDS_REL']

# The first_seen_in a listing the door itself makes carries. The frontier is served whole to every
# visitor, so no process word of ours may ride in on a recovered address: no marker of
# scripts/text-markers.mjs's GATE LIST stands in it ("the museum" is one of them, and the first
# wording tried was refused rc 5 by the museum's own served-text gate).
PLAIN_SEEN = 'an address recorded beside this name in the surviving record'


def nu(u):
    """the door's old address key, kept because the live frontier's own url set is built with it."""
    return (u or '').strip().lower().rstrip('/').replace('https://', 'http://') \
                                                .replace('http://www.', 'http://')


def ck(u):
    """THE ADDRESS ITSELF: scheme, www, index page, trailing slash and case all set aside. nu()
    leaves a scheme-less address ("x.com") unlike the same address written with one, and the name
    rule below turns a seemingly-new address into a listing of its own: without this key 185
    addresses that ARE on the list would have been filed a second time."""
    s = re.sub(r'^[a-z]+://', '', (u or '').strip().lower())
    s = re.sub(r'^www\.', '', s)
    return re.sub(r'/(index|default|home)\.(html?|shtml|php|asp)$', '/', s).rstrip('/')


def bare_addr(u):
    """the address as a public listing shows it: no scheme, no index page, no trailing slash."""
    s = re.sub(r'^[a-zA-Z]+://', '', (u or '').strip())
    return re.sub(r'/(index|default|home)\.(html?|shtml|php|asp)$', '/', s, flags=re.I).rstrip('/')


def wing_index(promotions, frontier_rows=()):
    """{address: the wing it stands on}. An address the museum already HOLDS as a wing is not a
    lead and is never filed as one. WHAT COUNTS, read from the registry's own shapes and guessed
    nowhere: a promotion's `url`, every `addresses[].url` of it, every `links_out[].url` of it,
    and the `url` of every FRONTIER ROW carrying `held_as`, which is the registry's own word for a
    row the museum holds as that wing."""
    out = {}
    for q in promotions or ():
        if not isinstance(q, dict):
            continue
        w = q.get('id') or (q.get('name') or '?')
        cands = [q.get('url')]
        for key in ('addresses', 'links_out'):
            cands += [a.get('url') for a in (q.get(key) or []) if isinstance(a, dict)]
        for c in cands:
            if isinstance(c, str) and ck(c):
                out.setdefault(ck(c), w)
    for r in frontier_rows or ():
        if isinstance(r, dict) and r.get('held_as') and isinstance(r.get('url'), str) and ck(r['url']):
            out.setdefault(ck(r['url']), str(r['held_as']))
    return out


def listing_note(name, listed_url=''):
    note = ('An address that may belong to the federation listed as %s. '
            'Not settled as the same federation.' % name)
    if listed_url:
        note += (' The federation listed under that name already carries a different address, %s.'
                 % bare_addr(listed_url))
    return note


def public_listing(row, name, url, listed_url=''):
    """(b) and (c) of the rule below: the offered row as a listing of its own, in the public form
    "Name (address)" with a plain public note."""
    out = dict(row)
    out.pop('address_proof', None)
    out['name'] = '%s (%s)' % (name, bare_addr(url))
    out['notes'] = listing_note(name, listed_url)
    out['first_seen_in'] = PLAIN_SEEN
    return out


HOLDS_REL = ('lanes', 'COORD', 'door-holds.tsv')


def holds_path(scratch_root):
    """THE ONE PLACE THE HOLD FILE LIVES, named here and nowhere else, so the door, the window
    filer beside it and scripts/ops/land-check.py cannot read three different files. It sits in
    the coordinator's own folder because that is a write root of install-manifest.py (its D6), so
    a hold can be installed, changed and rolled back by manifest like any other machinery; the
    lead-route folder is not a write root and a hold staged there could never be installed."""
    return _os.path.join(scratch_root, *HOLDS_REL)


def read_holds(path):
    """{address: the written reason it is held}. A HOLD IS A WRITTEN REASON, NEVER A SILENT DROP
    (DOORADDR1 round 3): the door's own rule cannot see a judgement a reader has made about one
    address -- that sewf.net is the former home of the wing sewf, named in the wing's words and in
    none of its address fields, or that a federation name is also the name of five live wings and
    the lane would not decide which. Taking such a row out of ONE staged list does not stop the
    file it came from offering it again at the next window, so the judgement is written here, at
    the door, where every offer of that address meets it. A held address is refused with its
    reason, counted among the refused, and written to door-refusals.tsv like any other.
    The file is <intake>/door-holds.tsv: address, reason, two tab-separated columns after a
    header line; '#' lines and blank lines are skipped. No file, no holds."""
    out = {}
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            for i, line in enumerate(fh):
                if line.startswith('#') or not line.strip():
                    continue
                f = line.rstrip('\n').split('\t')
                if i and len(f) >= 2 and ck(f[0]):
                    out[ck(f[0])] = f[1].strip()
    except OSError:
        pass
    return out


def verdict(name, url, live_names, live_nu, live_ck, wingck, listed_by_name, holds=None):
    """WHAT THE DOOR DOES WITH ONE OFFERED ROW. Returns (word, detail).

      'no-name'        the row carries no name: refused, with a reason written down
      'held'           a reader has held this address with a written reason (detail: the reason):
                       refused, counted among the refused, and the reason written down
      'there-address'  its address is already on the list
      'there-wing'     its address stands on a wing (detail: the wing): held, never a lead
      'there-name'     that listing already stands and no address was offered
      'correction'     the listed row has NO address and this row carries PROOF: the address is
                       set on the listed row (detail: that row) -- a correction, not a listing
      'listing'        it is filed as its own listing (detail: the listed row's other address,
                       or '' when no row of that name is listed at all)

    A ROW WHOSE NAME IS THERE BUT WHOSE ADDRESS IS NOT IS NEVER "ALREADY THERE". That was the
    fault: on 2026-12-25 a list of 71 addresses for federations known only by name was offered,
    every name stood on the frontier without an address, and 49 addresses were dropped in silence.

    `name` is the row's name AFTER the importer-tag strip; `url` its url as offered. live_names is
    the set of case-folded listed names, live_nu the set of nu() addresses, live_ck the set of
    ck() addresses, wingck the wing_index, listed_by_name {case-folded name: the listed row}.
    The caller passes the row itself only through `listed_by_name` and the address_proof test,
    which is the row's own field -- see the door's loop."""
    n = (name or '').strip()
    if not n:
        return ('no-name', 'the offered row carries no name')
    u = (url or '').strip()
    if u and holds and ck(u) in holds:
        return ('held', holds[ck(u)])
    if u and (nu(u) in live_nu or ck(u) in live_ck):
        return ('there-address', '')
    if u and ck(u) in (wingck or {}):
        return ('there-wing', wingck[ck(u)])
    if n.lower() in live_names:
        if not u:
            return ('there-name', '')
        listed = (listed_by_name or {}).get(n.lower())
        return ('listing', (listed or {}).get('url') or '')
    return ('listing', None)        # None: no row of that name is listed -- an ordinary new row


def is_correction(word, detail, listed_row, row):
    """(a): a 'listing' verdict on a LISTED row that has no address becomes a correction when the
    offered row carries PROOF (its own `address_proof` field). Kept here so the door and the
    landing check cannot drift on which rows are corrections either."""
    return (word == 'listing' and detail == '' and listed_row is not None
            and not listed_row.get('url') and bool((row or {}).get('address_proof')))
