#!/usr/bin/env python3
"""WAVE WITHDRAWAL — one bad wave never holds the other nine.

    scripts/ops/withdraw-wave.py plan --fp <items> [--label N] [--max 3]
    scripts/ops/withdraw-wave.py list                  the active lines, term-free
    scripts/ops/withdraw-wave.py finish                converge a line a kill left pending
    scripts/ops/withdraw-wave.py release               close every line whose wave has landed again
    scripts/ops/withdraw-wave.py report                one GAP line for standing-check (exit 1 if any)

WHY (the coordinator, 2026-12-03; the Janitor the same evening: "I am honestly exhausted by the nonstop
whack a mole you play with these issues without ever proactively fixing them at their root" — "like we
have to go through this process for every possible error one at a time"): cycles 959, 960, 961 and 963
stopped red on 2026-12-03 and the site published once all day. Window 963 landed 0 of 11 because two
pages, delivered by two waves of a twelve-wave batch, failed one rule. The other ten waves were never
in question. c747's set-aside answers that for ONE rule and ONE item class; this answers it for the
BATCH, and it is the backstop after apply as JLAND1's per-wave check is the guard before READY.

RULE-AGNOSTIC, AND THAT IS THE WHOLE POINT. Nothing here tests which rule, check, step or item class
failed. There is no allowlist of rule names, no item-kind table, no privacy vocabulary. The only
question asked of a red is WHERE it is:

    every term-free item of the red is scanned for PATH-SHAPED TOKENS, and each path is asked which
    wave of THIS BATCH delivered it.

A check added next month is covered on the day it is added, with no change to this file, as long as its
failure line names the file it failed on. An item that names no path, or names a path no batch wave
delivered (a STANDING page of the tree: nothing of this window put it there), withdraws NOTHING and the
red takes exactly the path it takes today.

WHAT A WITHDRAWAL IS: the exact inverse of scripts/ops/apply-delta.py and of the window's own row
appliers, per wave, WHOLE OR NOT AT ALL.

    a served page the wave delivered    -> HEAD's committed bytes, or moved aside if HEAD has none
    a registry/shard ROW the wave wrote -> HEAD's row for that key, or removed if HEAD has none
    a page the REGEN built from such a row -> out with the row where HEAD has neither (the regen
                                           builds pages from rows and never sweeps a page whose row
                                           is gone, so the withdrawal that took the row out takes the
                                           page out: lane JSETV3's item 5)
    its line on ops/commit-stub.txt     -> removed (append-commit-line.py's inverse)
    the wave itself                     -> READY and APPLIED moved aside, the red's own term-free
                                           reason written into the wave dir, and the wave listed for
                                           the drain (check-owed.sh add), so it is re-judged and
                                           re-landed, never silently dropped

THE BEFORE-IMAGE IS HEAD, AND IT IS NEVER TRUSTED (lane JSETV1's defect D1: a restore to HEAD can put
back something the worktree had removed). Three answers, in order: (1) a key or page that ANY OTHER
element of this batch also wrote is REFUSED, whole, so HEAD is the before-image only where this wave is
the only writer; (2) the regen and ONE FULL GATE follow the withdrawal and alone decide — nothing is
published on this tool's word, and a gate red on new items stops the cycle exactly as today; (3) every
line records the before/after md5 of every file it touched, so a hand can read or undo it exactly.

IT NEVER REDACTS, ALLOWS OR PUBLISHES, and it never serves MORE than the committed museum already
serves: a withdrawal moves the tree from "the batch, with this wave" to "the batch, without it".

REFUSAL IS THE DEFAULT, and every refusal leaves today's path, with nothing written:
  * an item of the red that names no path at all;
  * an item whose paths name no wave of this batch (a standing page);
  * more than --max waves, or more than a third of the batch;
  * a page or a row key two batch waves both wrote;
  * a delta element this tool cannot classify as a page or as keyed rows;
  * a shard or registry file that does not round-trip byte for byte in its own format;
  * a batch, a HEAD or a wave dir it cannot read.

TERM-FREE OUTPUT: paths are printed as a path CLASS plus a sha1[:12] of the path (set-aside.py's own
ref() form); row keys as fingerprints. Wave directory names are machinery and are printed. No page
text, no term, no row id, no address is ever printed by this tool.

ITS OWN FILE, NOT ANOTHER TOOL'S (lane JSETV1's defect D3: one line of a shape set-aside.py's release
did not expect crashed release for EVERY line). This tool writes desk/wave-withdrawals.jsonl and
nothing else of the desk's; it never writes, parses or re-shapes desk/privacy-set-aside.jsonl.
"""
import datetime, hashlib, json, os, re, subprocess, sys

ROOT = os.environ.get('MUSEUM_ROOT') or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKSHOP = os.environ.get('WORKSHOP_ROOT') or os.path.join(os.path.dirname(ROOT), 'archive')
SCRATCH = os.environ.get('SCRATCH_ROOT') or os.path.join(WORKSHOP, 'ops-scratch')
JOURNAL = os.environ.get('WAVE_WITHDRAWALS') or os.path.join(WORKSHOP, 'desk', 'wave-withdrawals.jsonl')
STORE = os.environ.get('WAVE_WITHDRAWN_STORE') or os.path.join(WORKSHOP, 'desk', 'withdrawn-pages')
SET_ASIDE = os.environ.get('PRIVACY_SET_ASIDE') or os.path.join(WORKSHOP, 'desk', 'privacy-set-aside.jsonl')
CHECK_OWED = os.environ.get('CHECK_OWED_SH') or os.path.join(
    WORKSHOP, 'tools', 'coordinator-2026-09-03', 'check-owed.sh')
NAMES = os.environ.get('WITHDRAWN_NAMES') or os.path.join(WORKSHOP, 'desk', 'WITHDRAWN-NAMES.tsv')

# THE ONE SHAPE TEST IN THIS FILE. A tree-relative path token: no climb, no leading slash, a served or
# registry extension. It knows nothing of any rule, class or check.
PATH_RE = re.compile(r"(?<![\w./-])((?:[A-Za-z0-9._-]+/)+[A-Za-z0-9._-]+\.(?:html|json))(?![\w])")

# apply-delta.py's own page classes (its os.walk arms): only these are copied to the museum as pages.
PAGE_RE = re.compile(r"^(?:promotions|memorials)/.+\.html$")
SHARD_RE = re.compile(r"^data/shards/[^/]+/(awards|characters|reigns|rps|shows|titles|units)\.json$")
PROMO_ROW_RE = re.compile(r"^data/promotions-rows?\.json$")
DOCS_APPEND_RE = re.compile(r"^data/documents-append(?:-[^/]+)?\.json$")
CORR_RE = re.compile(r"^data/([a-z]+)-corrections-[^/]+\.json$")
# a delta file that is only a marker or a lane's own bookkeeping: it lands nothing
IGNORE_RE = re.compile(r"\.(?:APPLIED|LANDED|PARTIAL|FOLDED|tmp)$|\.CORR\.LANDED$|^holdings/|^build/")

# =========================================================================== lane WDRAW1, 2026-12-23
# WHY THIS BLOCK EXISTS. Run 1048 went red on nine pages of two of thirty-four applied batches and the
# repair could not take those two out: the tool classified five delta families and REFUSED everything
# else, one family per wave, whole. Over the WHOLE waiting queue (all sixteen WAVE_TREES, 9,323 batches
# READY or APPLIED) that refused 6,547 batches -- 70.2% -- so the tool helped fewer than three nights in
# ten. The cause was never the inverse arithmetic, which is sound; it was the CLASSIFIER, which knew
# five of the forty-odd names a window's appliers land.
#
# THE SHAPE OF THE FIX IS A TABLE, NOT A RULE. Every applier window.sh and preflight run is, in museum
# terms, one of four things, and each has one inverse already written in this file:
#   PAGE   bytes copied to a served path          -> invert_page (HEAD's bytes, or aside)
#   ROWS   keyed rows written into ONE registry   -> invert_rows (HEAD's row, or removed)
#   PAGE+ROWS  a page edited AND a registry row   -> both of the above
#   NOTHING    a marker, a backup, a lane's tsv   -> no inverse is owed, because nothing landed
# A family not in the table is still REFUSED, now BY ITS OWN NAME. Nothing here tests a rule, a check or
# an item class: the table is keyed on the file name each applier itself keys on (window.sh's `case`
# arms and globs, scripts/fixers/ORDER.txt's standing appliers, apply-delta.py's own walk), so adding a
# family is one row here and nothing else.
#
# STILL REFUSED, BY NAME, because no exact inverse exists: every DESTRUCTIVE family. A retire, a delete,
# a merge and a page withdrawal do not only write a row -- they re-point every reference to the retired
# id, fold one record's matches and appearances into another, write a forward into data/aliases.json and
# move a served page into the workshop. Putting the row back does not unpick the re-pointing, and this
# tool would be guessing. They refuse with their family's name in the line, so an owner reads WHY.

# ---- ROWS: the ONE registry file each family writes, and the field its applier keys the row on.
# (museum file, key field) per delta file name. The key field is the applier's OWN key: apply-frontier.py
# keys on `name`, apply-documents-append.py on `page`, apply-epitaph-authorship-append.py on `promotion`,
# every other single-field applier on `id`.
ROWS_EXACT = {
    'registry-corrections.json': ('data/promotions.json', 'id'),          # apply-corrections.py
    'collections-rows.json': ('data/collections.json', 'id'),             # apply-collections-rows.py
    'collections-corrections.json': ('data/collections.json', 'id'),      # apply-collections-corrections.py
    'memorials-retire.json': None,                                        # destructive: see REFUSE_NAMED
    'venues-corrections.json': ('data/venues.json', 'id'),                # apply-venues-corrections.py
    'aliases-additions.json': ('data/aliases.json', 'from'),              # apply-aliases-additions.py
    'aliases-corrections.json': ('data/aliases.json', 'from'),            # apply-aliases-corrections.py
    'review-queue-append.json': ('data/review-queue.json', 'id'),         # apply-review-queue-append.py
    'review-queue-corrections.json': ('data/review-queue.json', 'id'),    # apply-review-queue-corrections.py
    'frontier-rows.json': ('data/frontier.json', 'name'),                 # apply-frontier.py
    'frontier-new-rows.json': ('data/frontier.json', 'name'),             # apply-frontier.py
    'frontier-corrections.json': ('data/frontier.json', 'name'),          # apply-frontier.py
    'frontier-queue-year.json': ('data/frontier.json', 'name'),           # apply-frontier-queue-year.py
}
# the same, for families spelled with a wing/lane suffix: (prefix, museum file, key field)
ROWS_PREFIX = [
    ('promotions-append', 'data/promotions.json', 'id'),                  # apply-promotions-append.py
    ('collections-append', 'data/collections.json', 'id'),                # apply-collections-append.py
    ('memorials-append', 'data/memorials.json', 'id'),                    # apply-memorials-append.py
    ('essays-append', 'data/essays.json', 'id'),                          # apply-essays-append.py
    ('places-append', 'data/places.json', 'id'),                          # apply-venues-append.py
    ('venues-append', 'data/venues.json', 'id'),                          # apply-venues-append.py
    ('relationships-append', 'data/relationships.json', 'id'),            # apply-relationships-append.py
    ('promotion-epitaph-authorship', 'data/promotion-epitaph-authorship.json', 'promotion'),
    ('external-figures', 'data/external-figures.json', 'id'),             # apply-external-figures.py
    ('enrich-frontier-', 'data/frontier.json', 'name'),                   # apply-frontier.py's enrich arm
]
# COMPOSITE KEYS. Two appliers key a row on a TUPLE of fields, not on an id, because the registry has no
# id column: apply-affiliation-rows.py / apply-affiliations-append.py on (a, b, nature) and
# apply-inductions.py on (inductee, promotion, class_year). invert_rows takes a key FUNCTION for exactly
# this reason, so a tuple key needs no second code path.
ROWS_COMPOSITE = {
    'data/affiliations.json': ('a', 'b', 'nature'),
    'data/inductions.json': ('inductee', 'promotion', 'class_year'),
}
ROWS_PREFIX_COMPOSITE = [
    ('affiliations-rows', 'data/affiliations.json'),
    ('affiliations-append', 'data/affiliations.json'),
    ('affiliations-corrections', 'data/affiliations.json'),
    ('inductions-append', 'data/inductions.json'),
]
# the registry wrappers these files use, named rather than guessed (container_of's last arm guesses)
WRAPPERS = ('documents', 'promotions', 'collections', 'lots', 'rows', 'relationships', 'memorials',
            'essays', 'venues', 'places', 'affiliations', 'inductions', 'review_queue', 'aliases',
            'promotion_epitaph_authorship', 'external_figures', 'corrections')

# ---- SHARD APPENDS: <kind>-append-<wing>.json lands rows in data/shards/<wing>/<kind>.json, by id
# (apply-shard-append.py). The commonest refused family of all: 2,885 batches of the queue.
SHARD_KINDS = ('awards', 'characters', 'reigns', 'rps', 'shows', 'titles', 'units')
SHARD_APPEND_RE = re.compile(r"^data/(%s)-append-([^/]+)\.json$" % '|'.join(SHARD_KINDS))
# ---- SHARD ENRICHMENTS: <kind>-enrich-<wing>.json merges FIELDS by id into the same shard file
# (apply-shard-enrich.py, ORDER.txt line 134). Its own docstring: "Rows are never created — a missing id
# is listed", so every key it touches is a row that already stands, and HEAD's row is its exact inverse.
SHARD_ENRICH_RE = re.compile(r"^data/(%s)-enrich-([^/]+)\.json$" % '|'.join(SHARD_KINDS))

# ---- PAGE + ROWS
PAGECORR_RE = re.compile(r"^data/page-corrections\.json$")      # apply-page-corrections.py (+ docclass)
EPITAPH_RE = re.compile(r"^epitaphs/([^/]+)\.html$")            # apply-delta.py's epitaph arm

# ---- NOTHING LANDED. Each of these is a file a window's appliers demonstrably do not land, and the
# proof is in the applier, not in a hunch:
#   * a .bak-*/.superseded-*/RETIRED copy of a delta file: no applier globs it (every glob ends .json);
#   * a .tsv/.md/.txt of a lane's own bookkeeping under delta/data: the same;
#   * anything but *.html under delta/promotions/ or delta/memorials/: apply-delta.py line 146 skips it
#     by name ("lane bookkeeping never enters the museum tree");
#   * a non-frontier enrich-*.json: apply-delta.py prints "ENRICH files need manual application" and
#     lands nothing (a hand does it, and a hand's work is not this batch's).
# A file that lands nothing is owed no inverse, so it must not refuse a withdrawal -- but it is listed
# here BY ITS SHAPE and never by a blanket "anything we don't know", which is how a landing family would
# get silently skipped.
NOTHING_RE = re.compile(
    r"(?:\.bak-[^/]*|\.superseded[^/]*|\.MERGED|/RETIRED|^RETIRED)$"
    r"|\.(?:tsv|md|txt|log|csv)$"
    r"|^(?:promotions|memorials)/(?!.*\.html$)"
)
HAND_ENRICH_RE = re.compile(r"^data/enrich-(?!frontier-)[^/]*\.json$")

# ---- REFUSED BY NAME: destructive, and no exact inverse exists (see the block head).
REFUSE_NAMED = {
    'memorials-retire.json': 'a memorial withdrawn by a ruling (page and row set aside in the workshop)',
    'venues-retire.json': 'a venue twin retired into its survivor (references re-pointed, a forward written)',
    'shows-merge.json': 'a multi-part show merged to one night (matches and appearances folded over)',
    'wing-merge.json': 'one wing merged into another (tenures moved)',
    'pages-withdraw.json': 'a served page withdrawn from the live site (kept in the workshop)',
}
REFUSE_SHAPE = [
    (re.compile(r"^data/[a-z]+-retire\.json$"), 'a record retirement (its id forwarded in data/aliases.json)'),
    (re.compile(r"^data/[a-z]+-delete-[^/]+\.json$"), 'a sub-element delete inside a record'),
]
# =========================================================================== end lane WDRAW1's table

# generated pages carry no bytes of their own in any delta: they are built from rows
ENTITY_KINDS = ('characters', 'units', 'titles', 'shows', 'rps')
ENTITY_RE = re.compile(r"^(%s)/([^/]+)\.html$" % '|'.join(ENTITY_KINDS))
MONOLITH_RE = re.compile(r"^data/(awards|characters|reigns|rps|shows|titles|units)\.json$")


def now():
    return datetime.datetime.now().isoformat(timespec='minutes')


def md5_bytes(b):
    return hashlib.md5(b).hexdigest()


def fpr(s):
    return hashlib.sha1((s or '').encode('utf-8')).hexdigest()[:12]


def pclass(p):
    """set-aside.py's own path class: structure, never a name."""
    if not p:
        return '<none>'
    out = []
    for i, s in enumerate(p.split('/')):
        if i == 0 and s in ('characters', 'units', 'titles', 'shows', 'rps', 'promotions',
                            'essays', 'collections', 'memorials', 'data', 'galleries', 'epitaphs'):
            out.append(s)
        elif re.fullmatch(r'(?:19|20)\d\d|undated', s):
            out.append('<year>')
        elif s.endswith('.html'):
            out.append(s if s == 'index.html' else '<name>.html')
        elif s.endswith('.json'):
            out.append(s if re.fullmatch(r'(?:awards|characters|reigns|rps|shows|titles|units|documents|promotions)\.json', s) else '<name>.json')
        else:
            out.append('<seg>')
    return '/'.join(out)


def ref(p):
    return '%s fp=%s' % (pclass(p), fpr(p))


def say(*a):
    print('withdraw-wave:', *a)


# --------------------------------------------------------------------------- git, read-only
def git(*a):
    try:
        r = subprocess.run(['git', '-C', ROOT] + list(a), capture_output=True)
    except OSError:
        return None
    return r.stdout if r.returncode == 0 else None


def head_bytes(path):
    return git('show', 'HEAD:' + path)


def head_ct():
    out = git('log', '-1', '--format=%ct')
    try:
        return int((out or b'').decode().strip())
    except ValueError:
        return None


# --------------------------------------------------------------------------- the batch
def wave_trees():
    """WAVE_TREES as ops/config.env gives it, read without sourcing the shell."""
    env = os.environ.get('WAVE_TREES')
    if env:
        return [t.strip() for t in env.split('\n') if t.strip()]
    cfg = os.path.join(ROOT, 'ops', 'config.env')
    try:
        txt = open(cfg, encoding='utf-8').read()
    except OSError:
        return []
    m = re.search(r'WAVE_TREES="\$\{WAVE_TREES:-(.*?)\}"', txt, re.S)
    return [t.strip() for t in m.group(1).split('\n') if t.strip()] if m else []


RULED_OUT_EXACT = ('WITHDRAWN',)
RULED_OUT_PREFIXES = ('SUPERSEDED', 'FOLDED-INTO')


def ruled_out(d):
    try:
        for e in os.listdir(d):
            if e in RULED_OUT_EXACT or e.startswith(RULED_OUT_PREFIXES):
                return e
    except OSError:
        return 'unreadable'
    return ''


def batch():
    """Every wave whose APPLIED marker is newer than the commit at HEAD: exactly the waves whose work
    is the uncommitted part of the tree this gate read. The wave's own delta is the record of what it
    put there — no new bookkeeping is needed, and none is trusted beyond it."""
    ct = head_ct()
    if ct is None:
        return None, 'the museum HEAD could not be read'
    out = []
    for t in wave_trees():
        d = os.path.join(WORKSHOP, t)
        if not os.path.isdir(d):
            continue
        for w in sorted(os.listdir(d)):
            if not w.startswith('wave-'):
                continue
            wd = os.path.join(d, w)
            ap = os.path.join(wd, 'APPLIED')
            try:
                if not os.path.isfile(ap) or os.path.getmtime(ap) <= ct:
                    continue
            except OSError:
                continue
            if ruled_out(wd):
                continue
            out.append(wd)
    if not out:
        return None, 'no wave of this tree is applied-and-uncommitted: there is no batch to withdraw from'
    return out, None


# --------------------------------------------------------------------------- what a delta delivered
def delta_elements(wd):
    """[(kind, rel, abs)] for every file of a wave's delta that LANDS something, and ('?', rel, abs)
    for anything this tool cannot classify (which refuses the whole withdrawal)."""
    d = os.path.join(wd, 'delta')
    out = []
    if not os.path.isdir(d):
        return out
    for root, dn, fn in os.walk(d):
        dn[:] = sorted(x for x in dn if x != '__pycache__')
        for f in sorted(fn):
            ab = os.path.join(root, f)
            rel = os.path.relpath(ab, d)
            if IGNORE_RE.search(rel):
                continue
            out.append(classify(rel) + (ab,))
    return out


def classify(rel):
    """(kind, rel) for one delta path. THE ONE PLACE a delta family is named. Order is the order the
    window's own steps make their tests in, so a name two arms would both match lands where it lands."""
    if PAGE_RE.match(rel):
        return ('page', rel)
    if EPITAPH_RE.match(rel):
        return ('epitaph', rel)
    if NOTHING_RE.search(rel) or HAND_ENRICH_RE.match(rel):
        return ('nothing', rel)
    if SHARD_RE.match(rel):
        return ('shard', rel)
    if SHARD_APPEND_RE.match(rel) or SHARD_ENRICH_RE.match(rel):
        return ('shard-append', rel)
    if PROMO_ROW_RE.match(rel):
        return ('promo-row', rel)
    if DOCS_APPEND_RE.match(rel):
        return ('documents', rel)
    if PAGECORR_RE.match(rel):
        return ('page-corrections', rel)
    if CORR_RE.match(rel):
        return ('corrections', rel)
    base = rel.split('/')[-1] if rel.startswith('data/') and rel.count('/') == 1 else None
    if base is not None:
        if base in REFUSE_NAMED:
            return ('!' + REFUSE_NAMED[base], rel)
        if base in ROWS_EXACT and ROWS_EXACT[base]:
            return ('rows', rel)
        for pre, _f, _k in ROWS_PREFIX:
            if base.startswith(pre):
                return ('rows', rel)
        for pre, _f in ROWS_PREFIX_COMPOSITE:
            if base.startswith(pre):
                return ('rows', rel)
    for rx, why in REFUSE_SHAPE:
        if rx.match(rel):
            return ('!' + why, rel)
    return ('?', rel)


def rows_target(rel):
    """(museum file, key function) for a 'rows' delta file, or (None, None). The key function is the
    APPLIER'S OWN key: a single field for most, a tuple of fields for the two keyless registries.

    THE KEY COMES FROM key_fn_for AND NOWHERE ELSE, so the key a delta row is read by is the same
    function the registry file's own rows are read by. The field named in the table is documentation of
    the applier's key, and the self-test asserts the two agree: keying the delta on one field and the
    file on another is how a withdrawal would silently match nothing."""
    base = rel.split('/')[-1]
    if base in ROWS_EXACT and ROWS_EXACT[base]:
        return ROWS_EXACT[base][0], key_fn_for(ROWS_EXACT[base][0])
    for pre, mf, _kf in ROWS_PREFIX:
        if base.startswith(pre):
            return mf, key_fn_for(mf)
    for pre, mf in ROWS_PREFIX_COMPOSITE:
        if base.startswith(pre):
            return mf, key_fn_for(mf)
    return None, None


def key_fn_for(relfile):
    """The key a registry file's rows are keyed on, as a function of one row. Composite first, because a
    file in ROWS_COMPOSITE has no id column at all."""
    if relfile == 'data/review-queue.json':
        # apply-review-queue-append.py matches "by id first, then by type+name" (its own comment), and
        # 394 of the 532 live rows carry NO id at all, so an id-only inverse would miss every row a wave
        # updated by name. (type, name lowercased) is the key every row it writes carries: the applier
        # fills `name` from the id when a row has none, and indexes by_name for every row it adds.
        def _rq(r):
            if not isinstance(r, dict) or not r.get('name'):
                return None
            return json.dumps([r.get('type'), str(r.get('name')).strip().lower()], ensure_ascii=False)
        return _rq
    if relfile in ROWS_COMPOSITE:
        flds = ROWS_COMPOSITE[relfile]
        def _k(r, _f=flds):
            if not isinstance(r, dict):
                return None
            if all(r.get(x) is None for x in _f):
                return None
            return json.dumps([r.get(x) for x in _f], sort_keys=True, ensure_ascii=False)
        return _k
    kf = {'data/documents.json': 'page', 'data/frontier.json': 'name',
          'data/aliases.json': 'from',
          'data/promotion-epitaph-authorship.json': 'promotion'}.get(relfile, 'id')
    return lambda r, _k=kf: r.get(_k) if isinstance(r, dict) else None


DATES = 'data/promotion-dates.json'


def wings_of(wd):
    """The wings apply-delta.py stamps in data/promotion-dates.json for this wave, derived the same way
    it derives them (shard dirs, promotions dirs, epitaph names, documents-append wings, promotions-row
    and registry-corrections ids). Lane JSETV2's recorded gap: the stamp was never inverted."""
    d = os.path.join(wd, 'delta')
    out = set()
    if not os.path.isdir(d):
        return out
    for sub in ('data/shards', 'promotions'):
        p = os.path.join(d, sub)
        if os.path.isdir(p):
            out |= set(os.listdir(p))
    ep = os.path.join(d, 'epitaphs')
    if os.path.isdir(ep):
        out |= {f[:-5] for f in os.listdir(ep) if f.endswith('.html')}
    dd = os.path.join(d, 'data')
    if os.path.isdir(dd):
        for f in sorted(os.listdir(dd)):
            if IGNORE_RE.search(f):
                continue
            j = load_json(os.path.join(dd, f))
            if j is None:
                continue
            rows = rows_of(j)
            if f.startswith('documents-append'):
                out |= {r.get('wing') for r in rows if isinstance(r, dict)}
            elif f.startswith('promotions-row') or f.startswith('promotions-append') \
                    or f == 'registry-corrections.json':
                out |= {r.get('id') for r in rows if isinstance(r, dict)}
    return {w for w in out if w}


def invert_dates(wings, dry):
    """Restore each wing's date record to HEAD's, or remove it where HEAD has none. Wings another wave
    of this batch also touched are LEFT ALONE and reported: their stamp is still true, because that
    other wave's work stands. A date record, never served text."""
    p = os.path.join(ROOT, DATES)
    if not wings or not os.path.exists(p):
        return 0, 0
    raw = open(p, 'rb').read()
    cur = json.loads(raw.decode('utf-8'))
    fmt = file_format(raw, cur)
    hb = head_bytes(DATES)
    hd = json.loads(hb.decode('utf-8')) if hb else {}
    hdates = hd.get('dates', {}) if isinstance(hd, dict) else {}
    dates = cur.get('dates') if isinstance(cur, dict) else None
    if not isinstance(dates, dict):
        return 0, 0
    rs = rm = 0
    for w in sorted(wings):
        if w not in dates:
            continue
        if w in hdates:
            if dates[w] != hdates[w]:
                dates[w] = hdates[w]
                rs += 1
        else:
            del dates[w]
            rm += 1
    if (rs or rm) and not dry:
        open(p, 'wb').write(file_bytes(cur, fmt))
    return rs, rm


def load_json(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return None


def rows_of(j):
    if isinstance(j, list):
        return j
    if isinstance(j, dict):
        for k in ('documents', 'promotions', 'corrections'):
            if isinstance(j.get(k), list):
                return j[k]
        for v in j.values():
            if isinstance(v, list):
                return v
    return []


def shard_of_id(rid, kind):
    """The museum shard file holding row <rid> of <kind>, as a tree-relative path, or ''."""
    sd = os.path.join(ROOT, 'data', 'shards')
    if not os.path.isdir(sd):
        return ''
    for d in sorted(os.listdir(sd)):
        p = os.path.join(sd, d, kind + '.json')
        if not os.path.exists(p):
            continue
        j = load_json(p)
        if isinstance(j, list) and any(isinstance(r, dict) and r.get('id') == rid for r in j):
            return os.path.relpath(p, ROOT)
    return ''


def keys_delivered(wd):
    """What a wave put on the tree, as (file, key) pairs plus page paths. Returns
    (pages, rowkeys, unknown, regfiles): pages is {rel page -> delta abs}, rowkeys is {(museum file,
    key)}, unknown is a list of (delta path, why) this tool will not invert, and regfiles is the set of
    REGISTRY FILES the wave's delta puts on the tree.

    WHY regfiles EXISTS (lane WDRAW1's own proof, round 2). The first mend took six of the seven leftover
    files off and left six. The six were `[]`: a new wing mints a shard file for every one of the seven
    kinds, and the kinds it has nothing in are EMPTY ARRAYS. apply-delta.py copies an empty shard like any
    other, so the file lands -- but it carries no row, so no key reaches rowkeys, so invert_rows was never
    called on it at all and the empty file stayed on a tree HEAD had never had it on. Keys are not the
    only thing a delta lands: FILES are, and a file HEAD does not carry comes off with the wave whether it
    holds ten rows, one row or none."""
    pages, rowkeys, unknown, regfiles, opaque = {}, {}, [], set(), set()
    for kind, rel, ab in delta_elements(wd):
        if kind.startswith('!'):
            unknown.append((rel, kind[1:])); continue
        if kind == 'nothing':
            continue              # it landed nothing, so no inverse is owed (see the table's head)
        if kind == 'page':
            pages[rel] = ab
        elif kind == 'epitaph':
            # apply-delta.py's epitaph arm does TWO things: it splices the delta's inner block into the
            # WING PAGE promotions/<wing>/index.html (replacing an existing epitaph:start/end block or
            # inserting one after wingcaption:end) and it adds {promotion, author:"ai"} to
            # data/promotion-epitaph-authorship.json. Both inverses are already written: the wing page
            # goes back to HEAD's bytes, the authorship row to HEAD's row or out. The lane that recorded
            # this gap (JSETV2) had the stamp; this is the block itself.
            wing = EPITAPH_RE.match(rel).group(1)
            pg = 'promotions/%s/index.html' % wing
            if os.path.exists(os.path.join(ROOT, pg)):
                pages[pg] = ab
            rowkeys[('data/promotion-epitaph-authorship.json', wing)] = ('epitaph', rel)
        elif kind == 'shard-append':
            m = SHARD_APPEND_RE.match(rel) or SHARD_ENRICH_RE.match(rel)
            kindname, wing = m.group(1), m.group(2)
            sp = 'data/shards/%s/%s.json' % (wing, kindname)
            if not os.path.exists(os.path.join(ROOT, sp)):
                # apply-shard-append.py itself exits 1 here ("append skipped (no shard yet)") and the
                # window never stamps the file: the element landed NOTHING, so none is owed.
                continue
            regfiles.add(sp)
            j = load_json(ab)
            if not isinstance(j, list):
                unknown.append((rel, 'a shard append that is not a list of rows')); continue
            for r in j:
                if isinstance(r, dict) and r.get('id'):
                    rowkeys[(sp, r['id'])] = ('shard', sp)
                else:
                    unknown.append((rel, 'a shard-append row with no id')); break
        elif kind == 'page-corrections':
            # apply-page-corrections.py edits the BYTES of each row's served page in place, and
            # apply-docclass-to-registry.py then sets doc_class on that page's data/documents.json row.
            # The page inverse is HEAD's bytes and the row inverse is HEAD's row: both exact. A row whose
            # page this batch does not otherwise deliver is a STANDING page of the tree, and a standing
            # page is not this batch's to put back -- it refuses, as it does for any other family.
            rows = rows_of(load_json(ab))
            if not rows:
                unknown.append((rel, 'a page-corrections file that is not a list of rows')); continue
            for r in rows:
                if not (isinstance(r, dict) and r.get('page') and r.get('old') is not None
                        and r.get('new') is not None):
                    unknown.append((rel, 'a page-correction row without page/old/new')); break
                pg = str(r['page']).lstrip('/')
                if '..' in pg.split('/') or not pg.endswith('.html'):
                    unknown.append((rel, 'a page-correction row whose page is not a served page')); break
                pages[pg] = ab
                rowkeys[('data/documents.json', '/' + pg)] = ('documents', rel)
        elif kind == 'rows':
            mf, kfn = rows_target(rel)
            if mf is None:
                unknown.append((rel, 'a keyed-row family with no museum file in the table')); continue
            rs = rows_of(load_json(ab))
            if not rs:
                unknown.append((rel, 'a keyed-row file this tool cannot read as rows')); continue
            bad = False
            for r in rs:
                k = kfn(r)
                if k is None:
                    # A CORRECTION ROW THIS APPLIER'S KEY DOES NOT SPELL (lane WDRAWV1's fault 3). A
                    # review-queue correction names its row in a nested `match` object, not in the
                    # row's own fields, so the key function reads nothing. The tool then cannot say
                    # WHICH record the wave touched -- so it cannot see a second wave on the same
                    # record, and the multi-writer refusal that protects the before-image never fires.
                    # It refuses, by name, rather than invert a record it cannot identify.
                    unknown.append((rel, 'a correction row whose record this applier\'s own key does '
                                         'not spell, so a second writer on it could not be seen'))
                    opaque.add(mf)
                    bad = True
                    break
                rowkeys[(mf, k)] = ('rows', rel)
            if bad:
                continue
        elif kind == 'shard':
            regfiles.add(rel)
            j = load_json(ab)
            if not isinstance(j, list):
                unknown.append((rel, 'a shard file that is not a list of rows')); continue
            for r in j:
                if isinstance(r, dict) and r.get('id'):
                    rowkeys[(rel, r['id'])] = ('shard', rel)
        elif kind == 'promo-row':
            for r in rows_of(load_json(ab)):
                if isinstance(r, dict) and (r.get('id') or r.get('slug')):
                    rowkeys[('data/promotions.json', r.get('id') or r.get('slug'))] = ('promotions', rel)
        elif kind == 'documents':
            for r in rows_of(load_json(ab)):
                if isinstance(r, dict) and r.get('page'):
                    rowkeys[('data/documents.json', r['page'])] = ('documents', rel)
        elif kind == 'corrections':
            m = CORR_RE.match(rel)
            kindname = m.group(1)
            for r in rows_of(load_json(ab)):
                if not (isinstance(r, dict) and r.get('id') and r.get('field') is not None):
                    unknown.append((rel, 'a correction row without id/field')); continue
                sp = shard_of_id(r['id'], kindname)
                if not sp:
                    unknown.append((rel, 'a correction row whose id is in no shard')); continue
                rowkeys[(sp, r['id'])] = ('corrections', rel)
        else:
            unknown.append((rel, 'a delta family this tool cannot classify'))
    return pages, rowkeys, unknown, regfiles, opaque


# --------------------------------------------------------------------------- the mapping (where, never which rule)
def paths_of_item(line):
    return sorted({t for t in PATH_RE.findall(line)
                   if not t.startswith('/') and '..' not in t.split('/')})


def build_index(waves):
    """path -> {wave}, and id -> {wave} for the rows a wave's shards add, and kind -> {wave} for the
    monolith data/<kind>.json the gate builds from those shards."""
    bypath, byid, bykind, info = {}, {}, {}, {}
    for wd in waves:
        pages, rowkeys, unknown, regfiles, opaque = keys_delivered(wd)
        info[wd] = (pages, rowkeys, unknown, regfiles, opaque)
        for p in pages:
            bypath.setdefault(p, set()).add(wd)
        for (f, k), (how, rel) in rowkeys.items():
            if how == 'shard':
                byid.setdefault(k, set()).add(wd)
                m = SHARD_RE.match(f)
                if m:
                    bykind.setdefault(m.group(1), set()).add(wd)
            elif how == 'documents':
                bypath.setdefault(k, set()).add(wd)   # a documents row IS a served page address
    return bypath, byid, bykind, info


def waves_for_path(p, bypath, byid, bykind):
    """Which batch waves delivered this path. Direct first; then the two row roads: a GENERATED entity
    page through the row id that spells it, and a built monolith through the shard kind that feeds it."""
    if p in bypath:
        return set(bypath[p]), 'delta'
    m = ENTITY_RE.match(p)
    if m and m.group(2) in byid:
        return set(byid[m.group(2)]), 'row'
    m = MONOLITH_RE.match(p)
    if m and m.group(1) in bykind:
        return set(bykind[m.group(1)]), 'rows-of-kind'
    return set(), 'none'


# --------------------------------------------------------------------------- dependants
def dependants(wd, waves):
    """Batch waves that are chained on this one (its SIBS/ELDER record names it). A dependant is
    withdrawn WITH its elder: landing a junior whose elder came out is the half-batch this tool exists
    to prevent."""
    name = os.path.basename(wd)
    out = set()
    for o in waves:
        if o == wd:
            continue
        for f in ('holdings/ELDER-READS.tsv', 'holdings/SIBS.txt', 'SIBS', 'holdings/NOTES.txt'):
            p = os.path.join(o, f)
            try:
                if os.path.isfile(p) and name in open(p, encoding='utf-8', errors='replace').read():
                    out.add(o)
                    break
            except OSError:
                continue
    return out


# --------------------------------------------------------------------------- the journal (its own file)
def load_journal():
    if not os.path.exists(JOURNAL):
        return []
    out = []
    for ln in open(JOURNAL, encoding='utf-8'):
        ln = ln.strip()
        if not ln or ln.startswith('#'):
            continue
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def save_journal(rows):
    d = os.path.dirname(JOURNAL)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    tmp = JOURNAL + '.new'
    with open(tmp, 'w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + '\n')
    os.replace(tmp, JOURNAL)


def active(rows):
    return [r for r in rows if not r.get('released')]


# --------------------------------------------------------------------------- R3's own ledger
# A NAME CORRECTION THAT IS WITHDRAWN IS NOT FORGOTTEN -- AND THE NOTE GOES DOWN BEFORE THE POINT OF NO
# RETURN (R3, with lane WDRAWV1's round-4 fault 3). The first draft wrote the row at the END, after every
# page had moved: a kill between the first move and that write left the name work undone on the tree and
# NOTHING ANYWHERE SAYING SO -- the one outcome R3 exists to prevent. The row is written BEFORE run_steps
# with state `open`, and closed to `done` after the steps finish; `finish` closes the row of a line it
# converges. A kill at any point therefore leaves an `open` row naming the batch, which is the whole
# point: an owner reads WHICH work to redo even when the withdrawal itself was cut in half.
#
# THE BATCH, THE RUN, THE TIME, THE STATE and how it was known. NO person, NO term, NO page, NO row id.
NAMES_HDR = ('# batch\trun\twhen\tstate\thow it was known — WDRAW1 R3: which work to redo, '
             'never what it was about; no person is named in this file\n')


def _names_rows():
    try:
        return [l for l in open(NAMES, encoding='utf-8', errors='replace').read().split('\n') if l.strip()]
    except OSError:
        return []


def _names_write(rows):
    d = os.path.dirname(NAMES)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    tmp = NAMES + '.new'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(NAMES_HDR)
        for r in rows:
            f.write(r + '\n')
    os.replace(tmp, NAMES)


def nw_open(namework, label):
    """Write R3's row for every batch, state `open`, BEFORE anything moves. Never raises: a ledger that
    cannot be written must not stop a withdrawal, but it IS said out loud."""
    try:
        rows = [r for r in _names_rows() if not r.startswith('#')]
        have = {(r.split('\t') + [''])[0] + '\t' + (r.split('\t') + ['', ''])[1] for r in rows}
        for wave_name, how in namework:
            if '%s\t%s' % (wave_name, label) in have:
                continue
            rows.append('%s\t%s\t%s\topen\t%s' % (wave_name, label, now(), how))
        _names_write(rows)
        return True
    except OSError as e:
        say('WARNING — R3\'s ledger could not be written (%s): the withdrawal goes on, and the batch '
            'names are in this run\'s own output above' % type(e).__name__)
        return False


def nw_close(namework, label):
    """Close this run's rows for these batches to `done`, after the steps have finished."""
    try:
        want = {n for n, _h in namework}
        out = []
        for r in _names_rows():
            if r.startswith('#'):
                continue
            c = r.split('\t')
            if len(c) >= 4 and c[0] in want and c[1] == str(label) and c[3] == 'open':
                c[3] = 'done'
                r = '\t'.join(c)
            out.append(r)
        _names_write(out)
    except OSError:
        pass


def set_aside_pages():
    """Every page an ACTIVE privacy set-aside line names — read only, never written (JSETV1 D2/D3).
    A page another live line already holds is never moved by this tool."""
    out = set()
    if not os.path.exists(SET_ASIDE):
        return out
    for ln in open(SET_ASIDE, encoding='utf-8', errors='replace'):
        ln = ln.strip()
        if not ln or ln.startswith('#'):
            continue
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if isinstance(r, dict) and not r.get('released') and r.get('page'):
            out.add(r['page'])
    return out


# =========================================================================== WHAT THE PUBLIC SEES
# THE SITE SERVES HEAD, AND THAT SETTLES IT (the coordinator, 2026-12-24 00:26; round 3, which overturns
# this lane's own round 2).
#
# Round 2 refused any batch whose own corrections had taken text away for privacy. The reader was right
# that round 1 put names back; the coordinator was right that round 2's answer was too wide, and the
# reason is one sentence: A BATCH IN THE RUN HAS NEVER BEEN PUBLIC. The site serves the committed tree.
# Withdrawn, the batch's pages and rows are HEAD's again -- exactly what the public sees today, no more.
# REFUSED, the run stops and the public goes on seeing HEAD -- the same names -- and every other batch's
# work waits with it. So refusing on a batch's OWN name corrections protects nobody and costs everybody:
# roads (a), (b) and (c) of round 2's guard FALL. What they still do is R3 below: say so, and write it
# down, so the work is redone first and not forgotten.
#
# WHAT MUST HOLD INSTEAD, and this is now the whole privacy rule:
#   R1  NOTHING IS EVER LESS HIDDEN AFTER A WITHDRAWAL THAN AT HEAD. Every page and row the undo writes
#       is byte-equal to HEAD's, or to HEAD's plus a staying batch's change. That is what invert_page,
#       invert_rows and invert_regfile already do, and what the proof measures file by file.
#   R2  WHAT THE RUN ITSELF HID SINCE HEAD, OUTSIDE THE BATCH, IS NEVER LOST. A redactor's page, or a
#       staying batch's name correction on the same page or record, is uncommitted work the public has
#       not had the benefit of yet; restoring HEAD there would throw it away. Such a page or record
#       refuses the WHOLE withdrawal -- and the guard's own two files, missing, empty, stale or stamped
#       in HEAD's own minute, refuse too, because a guard that cannot answer is not a guard.
#   R3  A NAME CORRECTION THAT IS WITHDRAWN IS NOT FORGOTTEN: one plain line, and a row in
#       desk/WITHDRAWN-NAMES.tsv naming the BATCH, the run and the time and no person, so the next run
#       puts that work first.
#   R4  THE GATE'S OWN FULL PRIVACY CHECK RUNS AFTER THIS, as today. Nothing is published on this tool's
#       word; a red on a restored page stops the run exactly as it does today.
#
# ONE CASE R1 DOES NOT CATCH, AND IT IS WHY THE HIDE-FAMILIES STAY REFUSED (this lane, round 3, said
# before building): a family whose whole purpose is to TAKE A SERVED PAGE DOWN satisfies R1 and still
# shows the public more than the run means to. apply-pages-withdraw.py's own file says it: `page` is
# "a page that is served now" -- it is IN HEAD, the batch takes it off the live site by a ruling, and
# restoring HEAD puts it straight back. Byte-equal to HEAD: R1 is satisfied. Re-served against a ruling
# the run has just carried out: R1 is not enough. The same holds for memorials-retire.json (a memorial
# withdrawn by a ruling), and the retire/delete/merge set, which forward a retired id and fold one
# record into another. All of them are REFUSED BY NAME already, and under round 3 that refusal is not
# merely "no exact inverse" -- it is the one real case of a withdrawal un-hiding something.
TAKEDOWN_WORDS = ('takedown', 'take-down', 'take down', 'right to be forgotten', 'rtbf',
                  'name pass', 'name-pass', 'first-l', 'first l.', 'deadname', 'unpublish')
RECEIPT_FILES = ('participation.tsv', 'name-pass.tsv', 'namepass.tsv', 'privacy-fragment.tsv',
                 'name-receipts.tsv', 'takedown.tsv')
NOTES_FILES = ('NOTES.txt', 'NOTES.md', 'holdings/NOTES.txt', 'holdings/NOTES.md')
HOUSE_MARKERS = ('[... withheld]', '[withheld]', 'withheld', '[name withheld]', '…withheld')
MAILISH = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONEISH = re.compile(r"(?<!\d)(?:\+?\d[\d ()-]{7,}\d)(?!\d)")
STREETISH = re.compile(r"\b\d{1,5}\s+[A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+)*\s+"
                       r"(?:St\.?|Street|Rd\.?|Road|Ave\.?|Avenue|Blvd\.?|Lane|Ln\.?|Drive|Dr\.?)\b")
INITIALISED = re.compile(r"\b([A-Z][a-z]+)\s+([A-Z])\.(?![A-Za-z])")


def _shortens_a_word(old, new):
    """(b): does NEW spell as an INITIAL a word OLD spells in full? 'Zed Fixturename' -> 'Zed F.'"""
    for m in INITIALISED.finditer(new or ''):
        first, ini = m.group(1), m.group(2)
        if re.search(r"\b%s\s+%s[a-z]+" % (re.escape(first), re.escape(ini)), old or ''):
            return True
    # the bare form too: any initialled token in NEW whose full word stands in OLD
    for m in re.finditer(r"\b([A-Z])\.(?![A-Za-z])", new or ''):
        if re.search(r"\b%s[a-z]{2,}\b" % re.escape(m.group(1)), old or ''):
            if not re.search(r"\b%s\.(?![A-Za-z])" % re.escape(m.group(1)), old or ''):
                return True
    return False


def correction_is_privacy(old, new):
    """(b) over one correction row, in the three shapes the rule names. Text only; no ledger is read."""
    o, n = str(old or ''), str(new or '')
    if o == n:
        return None
    if _shortens_a_word(o, n):
        return 'the OLD text spells in full a word the NEW text shortens to an initial'
    lo, ln = o.lower(), n.lower()
    for mk in HOUSE_MARKERS:
        if mk in ln and mk not in lo:
            return 'the NEW text carries a house withholding marker the OLD does not'
    if MAILISH.search(o) and not MAILISH.search(n):
        return 'a mail address stands in the OLD text and not in the NEW'
    if PHONEISH.search(o) and not PHONEISH.search(n):
        return 'a telephone form stands in the OLD text and not in the NEW'
    if STREETISH.search(o) and not STREETISH.search(n):
        return 'a street form stands in the OLD text and not in the NEW'
    # A CAPITALISED WORD THE NEW TEXT DROPS. This is the broadest road and it is deliberately broad: a
    # name pass that spells no initial and leaves no marker still has to take the NAME out, and a name
    # is a capitalised word. The first draft only looked when the OLD text was LONGER, and the
    # self-test caught what that misses at once: "by Quorra Vexley" -> "by a member of the fed" is a
    # name pass whose replacement is the longer string. Length says nothing; the dropped word does.
    # IT REFUSES A TITLE-CASE TYPO FIX TOO ("Teh Chmapionship" -> "The Championship"), and that is the
    # right way round: a refused typo fix costs the batch one cycle, a missed name pass costs a name.
    for wd in re.findall(r"\b[A-Z][A-Za-z'’-]{2,}\b", o):
        if not re.search(r"\b%s\b" % re.escape(wd), n):
            return ('the OLD text carries a capitalised word the NEW text drops, which is the shape of '
                    'a name pass')
    return None


def wave_announces_a_name_pass(wd):
    """(a): the wave's own receipts and notes. File NAMES and a word list only; no row is printed."""
    for rel in RECEIPT_FILES:
        for p in (os.path.join(wd, rel), os.path.join(wd, 'holdings', rel)):
            try:
                if os.path.isfile(p) and os.path.getsize(p) > 0:
                    body = [l for l in open(p, encoding='utf-8', errors='replace').read().split('\n')
                            if l.strip() and not l.lstrip().startswith('#')]
                    if len(body) > 1 or (len(body) == 1 and '\t' in body[0]):
                        return 'the wave carries %s with a row' % rel
            except OSError:
                return 'the wave carries %s and it cannot be read' % rel
    for rel in NOTES_FILES:
        p = os.path.join(wd, rel)
        try:
            if not os.path.isfile(p):
                continue
            low = open(p, encoding='utf-8', errors='replace').read().lower()
        except OSError:
            return 'the wave carries %s and it cannot be read' % rel
        for wrd in TAKEDOWN_WORDS:
            if wrd in low:
                return 'the wave\'s own notes carry a take-down word'
    return None


CORRECTION_KINDS = ('page-corrections', 'corrections', 'rows')


def reversed_corrections(wd):
    """Every (old, new) pair this wave's corrections would be REVERSED on by a withdrawal, whatever the
    family spells them. Values are read, never printed: only the verdict leaves correction_is_privacy."""
    out = []
    for kind, rel, ab in delta_elements(wd):
        if kind not in CORRECTION_KINDS:
            continue
        if kind == 'rows' and 'correction' not in os.path.basename(rel):
            continue
        for r in rows_of(load_json(ab)) or []:
            if not isinstance(r, dict):
                continue
            if r.get('old') is not None or r.get('new') is not None:
                out.append((rel, r.get('old'), r.get('new')))
    return out



# --------------------------------------------------------------------------- the two redactor lists
# AN UNDO NEVER PUTS A PROTECTED NAME BACK ON A PAGE (lane WDRAW1's own bound, 2026-12-23).
#
# THE HAZARD IS REAL AND IT IS THIS TOOL'S OWN ROAD. red-handler.sh runs the redactors FIRST and reaches
# the withdrawal block afterwards (its step order: redact what the gate named -> withdraw -> regen ->
# ONE gate). So by the time `plan` runs, a page this batch delivered may ALREADY carry a redaction this
# very attempt made, and HEAD's bytes are the bytes BEFORE that redaction. Restoring HEAD would serve the
# protected name again -- and it would do it quietly, because the page would then gate clean (the
# withdrawn wave's own rows are gone, so the generator no longer builds the text the rule caught).
#
# THE TEST IS WHERE, NOT WHICH RULE, exactly like the rest of this file: which PAGES did a redactor of
# this cycle change? Both redactors answer that in a term-free file, and NEITHER file is a privacy file:
#   * scripts/ops/redact-gate-hits.py writes SCRATCH_ROOT/redact-gate-hits-c729-pages.txt -- the pages
#     that run changed, one museum-relative path per line (hook c729's --only list), rewritten per run;
#   * scripts/ops/gate-fail-redact.py appends WORKSHOP/desk/auto-redactions.tsv -- date, page (or
#     page:line), class, count, tool, review. It writes the CLASS, never the term (its own loop is
#     `for term, cls in terms_touched` and only cls reaches the file), so reading it reads no name.
# The privacy ledger itself is NEVER opened by this tool, here or anywhere.
#
# ONLY THIS CYCLE'S REDACTIONS COUNT, by the same clock `batch()` already uses: a row older than the
# commit at HEAD is work the committed tree already carries, and restoring HEAD restores it with the
# page. A row at or after that commit is uncommitted redaction work, and HEAD is not its before-image.
#
# AND THE ANSWER IS REFUSAL, not a partial undo. The brief's two branches were "refused, or keeps that
# one correction"; keeping one correction means re-applying a redaction on top of HEAD's bytes, which is
# this tool REDACTING -- the one thing its own head says it never does ("IT NEVER REDACTS, ALLOWS OR
# PUBLISHES"). A refusal costs the batch's landing for one cycle. A wrong re-application costs a name.
#
# WHOSE RUN IS THE WITNESS? THIS ONE'S, AND NOBODY ELSE'S (lane WDRAWV1's round-4 fault 1, 2026-12-24).
# Round 3 took ANY file under SCRATCH_ROOT/red-handler/ as the witness that the redactors had run. That
# folder is a standing log: it holds the attempt files of every cycle ever run -- about 520 of them on
# the live box tonight -- so the witness was always "there", the oldest of them set `began` to some night
# in the autumn, and every list ever written looked fresh against it. The guard would have passed its own
# test every night while testing nothing, which is worse than refusing: it is a guard that says yes.
#
# THE RUN HAS A NAME, AND THE RED-HANDLER PASSES IT: --label, the cycle number (1049), and red-handler.sh
# writes exactly <label>.state, <label>.history.tsv and <label>-<n>.{fp,rowkeys,withdraw,set-aside} for
# that cycle and no other. So the witness is THIS LABEL'S FILES ONLY, and this run's start is the oldest
# of THOSE. An older cycle's 520 files witness nothing here.
#
# THE THREE ANSWERS, AND THE COMMENT AND THE CODE SAY THE SAME THING:
#   * the redactors ran in this run and wrote NO list  -> they redacted nothing: GO ON. This is the
#     ordinary case: redact-gate-hits.py writes its list only `if touched and not dry`.
#   * the redactors CANNOT BE SHOWN to have run in this run (no file of this label at all) -> REFUSE.
#   * a list OF THIS RUN that is EMPTY or CUT SHORT -> REFUSE. Empty is not "nothing was redacted", it is
#     a write that began and said nothing; cut short (a page list whose last line has no newline, a tsv
#     whose last row is short of its six columns) is a write that was killed in the middle, and the pages
#     missing from the end of it are exactly the ones nothing would tell us about.
#   * a list OLDER THAN THIS RUN'S START is not this run's list at all -> REFUSE.
# And, unchanged from fault 2: a tsv stamp in HEAD'S OWN MINUTE refuses, because the stamps are
# minute-resolution and a row written seconds after the commit cannot be told from one written before.
def _run_witness(label):
    """(began, how_many) for THIS run's own red-handler files, or (None, 0) if it left none.

    A file belongs to this run when its name is the label, or the label followed by '.' or '-': the
    shapes red-handler.sh itself writes (<label>.state, <label>.history.tsv, <label>-<n>.fp and so on)."""
    d = os.path.join(SCRATCH, 'red-handler')
    pref = str(label)
    ts = []
    try:
        for e in os.listdir(d):
            if e == pref or e.startswith(pref + '.') or e.startswith(pref + '-'):
                try:
                    ts.append(os.path.getmtime(os.path.join(d, e)))
                except OSError:
                    continue
    except OSError:
        return None, 0
    return (min(ts), len(ts)) if ts else (None, 0)


def _cut_short(path, kind):
    """A write that was killed in the middle. 'list': the last line carries no newline. 'tsv': the same,
    or a last row short of the six columns gate-fail-redact.py writes."""
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            if f.tell() == 0:
                return False
            f.seek(-1, 2)
            if f.read(1) != b'\n':
                return True
    except OSError:
        return True
    if kind != 'tsv':
        return False
    try:
        rows = [l for l in open(path, encoding='utf-8', errors='replace').read().split('\n') if l.strip()]
    except OSError:
        return True
    return bool(rows) and len(rows[-1].split('\t')) < 6


def redacted_this_cycle(label):
    """(pages, refusal). Museum-relative pages a redactor of THIS RUN changed since the commit at HEAD,
    term-free by construction -- or a plain-words reason the guard cannot answer, which refuses."""
    out = set()
    ct = head_ct()
    began, nwit = _run_witness(label)
    lp = os.path.join(SCRATCH, 'redact-gate-hits-c729-pages.txt')
    q = os.path.join(WORKSHOP, 'desk', 'auto-redactions.tsv')
    if began is None:
        return out, ('this run (label %s) left no red-handler file of its own, so the redactors cannot '
                     'be shown to have run in THIS run, and nothing can be said about what they hid '
                     '(another cycle\'s files in that folder witness nothing here)' % label)
    for p, what, kind in ((lp, 'the redactor page list', 'list'),
                          (q, 'the auto-redaction queue', 'tsv')):
        try:
            st = os.stat(p)
        except OSError:
            continue       # this run's witness stands and this redactor wrote nothing: it hid nothing
        if st.st_mtime < began:
            continue       # not this run's list at all; this run's redactor wrote none -> it hid nothing
        if st.st_size == 0:
            return out, ('%s is this run\'s and is empty, which is a write that began and said nothing, '
                         'not a run that redacted nothing' % what)
        if _cut_short(p, kind):
            return out, ('%s is this run\'s and is cut short, so the pages at the end of it are exactly '
                         'the ones it cannot tell us about' % what)
    # ONLY THIS RUN'S LISTS ARE READ. A stale one is another cycle's and its pages say nothing about
    # what THIS run hid; reading it would hold back pages for a redaction that is already committed.
    try:
        if os.path.getmtime(lp) >= began:
            for ln in open(lp, encoding='utf-8', errors='replace'):
                ln = ln.strip()
                if ln:
                    out.add(ln.lstrip('/').split(':')[0])
    except OSError:
        pass                       # absent: this run's redactor wrote no list, so it hid nothing
    try:
        fh = open(q, encoding='utf-8', errors='replace')
    except OSError:
        return out, None           # absent: nothing was ever queued, so nothing was hidden
    headmin = int(ct // 60) if ct is not None else None
    with fh:
        for ln in fh:
            c = ln.rstrip('\n').split('\t')
            if len(c) < 6 or not c[1]:
                continue
            if c[5].strip() == 'in-character-candidate':
                continue          # logged, never written to the page: it redacted nothing
            if ct is not None:
                try:
                    when = datetime.datetime.fromisoformat(c[0].strip())
                except ValueError:
                    out.add(c[1].lstrip('/').split(':')[0]); continue   # unreadable date: count it
                wmin = int(when.timestamp() // 60)
                if wmin == headmin:
                    # THE SAME MINUTE AS HEAD. The stamps are minute-resolution, so this row may have
                    # been written seconds before the commit (already in it) or seconds after (not).
                    # It cannot be told, so the whole withdrawal refuses rather than guess the safe way.
                    return out, ('an auto-redaction row is stamped in the same minute as the commit at '
                                 'HEAD, so it cannot be told whether the committed tree already carries '
                                 'it')
                if when.timestamp() < ct:
                    continue
            out.add(c[1].lstrip('/').split(':')[0])
    return out, None


# --------------------------------------------------------------------------- the row arithmetic
class Refusal(Exception):
    pass


def file_format(raw, data):
    """The exact json.dumps() shape a registry file round-trips under (set-aside.py's shard_format,
    widened to the indents the registries use)."""
    for ind in (1, 2, 4, None):
        for tail in ('\n', ''):
            for ea in (False, True):
                if (json.dumps(data, indent=ind, ensure_ascii=ea) + tail).encode('utf-8') == raw:
                    return {'indent': ind, 'tail': tail, 'ensure_ascii': ea}
    return None


def file_bytes(data, fmt):
    return (json.dumps(data, indent=fmt['indent'], ensure_ascii=fmt['ensure_ascii']) + fmt['tail']).encode('utf-8')


def key_of_row(r, kf):
    return kf(r) if callable(kf) else (r.get(kf) if isinstance(r, dict) else None)


def key_field_for(relfile):
    """Kept for any caller that still wants the bare field name. key_fn_for() is what invert_rows uses:
    a FUNCTION, because two registries are keyed on a tuple of fields and have no id column at all."""
    if relfile in ROWS_COMPOSITE:
        return ROWS_COMPOSITE[relfile]
    return {'data/documents.json': 'page', 'data/frontier.json': 'name', 'data/aliases.json': 'from',
            'data/promotion-epitaph-authorship.json': 'promotion'}.get(relfile, 'id')


def container_of(data, relfile):
    """(list, setter) for the rows of a registry file, whatever wrapper it uses.

    THE NAMED WRAPPER WINS OVER THE GUESS (lane WDRAW1). The last arm takes the FIRST list it finds in
    the dict, and data/frontier.json's first list is `_kind_values` -- a vocabulary of status words, not
    rows. Inverting against it would have refused every frontier withdrawal at best and keyed rows
    against the wrong list at worst. Every registry wrapper the appliers write is now named."""
    if isinstance(data, list):
        return data, None
    if isinstance(data, dict):
        for k in WRAPPERS:
            if isinstance(data.get(k), list):
                return data[k], k
        for k, v in data.items():
            if k.startswith('_'):
                continue          # a leading underscore is a schema/vocabulary field, never rows
            if isinstance(v, list):
                return v, k
    raise Refusal('the registry file is not a shape this tool can invert')


def invert_rows(relfile, keys, dry):
    """Put every key of <relfile> back to its HEAD row, or take it out where HEAD has none. Returns
    (before_md5, after_md5, restored, removed). Writes nothing when dry.

    A REGISTRY FILE HEAD DOES NOT CARRY AT ALL COMES OFF THE TREE (lane WDRAW1's own proof, 2026-12-23).
    The proof run took two waves out of run 1048's batch and the tree came back byte for byte -- except
    for SEVEN files: the seven shard files of the wing one of those waves MINTED. HEAD has no such paths,
    so the never-applied tree has none either, and the old inverse left seven `[]` files standing: a wing
    with empty shards is not the tree that never applied the wave, and it is a shape the regen and the
    validators have never been shown. The file is MOVED ASIDE into the same store invert_page uses, and
    only when the inverse leaves its container EMPTY -- so a file another wave of the batch also writes a
    row into stays, with that row in it, which is the whole point of taking one wave out of a batch.
    IDEMPOTENT with the rest: a file already aside, with HEAD carrying none, is a step that happened."""
    full = os.path.join(ROOT, relfile)
    try:
        raw = open(full, 'rb').read()
        data = json.loads(raw.decode('utf-8'))
    except OSError:
        if head_bytes(relfile) is None and os.path.exists(os.path.join(STORE, relfile)):
            return 'held', 'held', 0, 0      # this inverse's own earlier work: the file is in the store
        raise Refusal('the registry file cannot be read')
    except ValueError:
        raise Refusal('the registry file cannot be read')
    fmt = file_format(raw, data)
    if fmt is None:
        raise Refusal('the registry file does not round-trip byte for byte in its own format')
    rows, wrap = container_of(data, relfile)
    kf = key_fn_for(relfile)
    hb = head_bytes(relfile)
    hrows = []
    if hb is not None:
        try:
            hdata = json.loads(hb.decode('utf-8'))
            hrows, _ = container_of(hdata, relfile)
        except (ValueError, Refusal):
            raise Refusal('the committed registry file cannot be read')
    hby = {key_of_row(r, kf): r for r in hrows if isinstance(r, dict) and key_of_row(r, kf)}
    out, restored, removed, seen = [], 0, 0, set()
    for r in rows:
        k = key_of_row(r, kf) if isinstance(r, dict) else None
        if k is None or k not in keys:
            out.append(r)
            continue
        if k in seen:
            raise Refusal('the registry file carries that key twice')
        seen.add(k)
        if k in hby:
            out.append(hby[k]); restored += 1
        else:
            removed += 1
    # IDEMPOTENT, AND STILL REFUSING WHAT IT MUST (lane JSETV3's item 4). A key this wave wrote that is
    # no longer in the registry file is one of two different things:
    #   HEAD HAS NO SUCH KEY -> this inverse's own work: the key was REMOVED by an earlier run of this
    #     very line (a killed one), so the step is DONE, not broken. Re-running it must change nothing.
    #   HEAD HAS THE KEY     -> the row should be there (restored or still the wave's) and is not:
    #     something else has moved it, the before-image is not this wave's alone, and we refuse.
    missing = [k for k in keys if k not in seen and k in hby]
    if missing:
        raise Refusal('%d key(s) this wave wrote are no longer in the registry file: something else '
                      'has moved them and the before-image is not this wave\'s alone' % len(missing))
    if wrap is None:
        newdata = out
    else:
        data[wrap] = out
        newdata = data
    # A FILE HEAD NEVER HAD IS NOT THIS FUNCTION'S TO MOVE: it is invert_regfile's, which runs next on
    # the same file and is the ONE place that rule lives. Here the rows just go, and the file is left for
    # it to judge -- so there is never a second copy of "HEAD has no such path" to drift.
    newraw = file_bytes(newdata, fmt)
    if not dry:
        tmp = full + '.withdraw-new'
        with open(tmp, 'wb') as f:
            f.write(newraw)
        os.replace(tmp, full)
    return md5_bytes(raw), md5_bytes(newraw), restored, removed


def invert_regfile(relfile, dry):
    """A REGISTRY FILE HEAD DOES NOT CARRY, now that this wave's rows are out of it, comes off the tree.

    It runs AFTER invert_rows on the same file, and it acts only when two things hold: HEAD has no such
    path at all, and the file's own container is EMPTY. So a file another wave of this batch also put a
    row in STAYS, with that row in it -- which is the whole point of taking one wave out of a batch --
    and a file HEAD carries is never a file question at all, only a row question.

    IDEMPOTENT, like every other step: a file already aside, with HEAD carrying none, is a step that
    happened and writes nothing. Returns ('held'|'kept'|'done', detail)."""
    full = os.path.join(ROOT, relfile)
    dst = os.path.join(STORE, relfile)
    if head_bytes(relfile) is not None:
        return 'kept', 'HEAD carries this file'
    if not os.path.exists(full):
        return ('done', os.path.relpath(dst, WORKSHOP)) if os.path.exists(dst) else ('done', 'not on the tree')
    try:
        data = json.loads(open(full, 'rb').read().decode('utf-8'))
        rows, _wrap = container_of(data, relfile)
    except (OSError, ValueError, Refusal):
        raise Refusal('the registry file this wave minted cannot be read')
    if rows:
        return 'kept', '%d row(s) of another writer stand in it' % len(rows)
    if os.path.exists(dst):
        raise Refusal('a withdrawn copy of that registry file is already held')
    if not dry:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.replace(full, dst)
    return 'held', os.path.relpath(dst, WORKSHOP)


def invert_page(page, dry):
    """HEAD's bytes, or aside. Returns (what, before_md5, after_md5_or_store).

    IDEMPOTENT (lane JSETV3's item 4): a page THIS INVERSE HAS ALREADY PUT BACK is a step that
    happened, not a page that vanished. Two shapes count as done and write nothing:
      * HEAD has no such page, the tree has no such page, and the store holds it -> already `held`;
      * the tree's bytes are already HEAD's bytes -> already `restored`.
    Only a page that is gone from the tree AND is not held in the store refuses, which is still the
    one real fault this refusal was written for (something else moved it)."""
    full = os.path.join(ROOT, page)
    hb = head_bytes(page)
    dst = os.path.join(STORE, page)
    try:
        cur = open(full, 'rb').read()
    except OSError:
        if hb is None:
            try:
                held = open(dst, 'rb').read()
            except OSError:
                raise Refusal('the page this wave delivered is no longer on the tree')
            return 'held', md5_bytes(held), os.path.relpath(dst, WORKSHOP)
        raise Refusal('the page this wave delivered is no longer on the tree')
    if hb is None:
        if os.path.exists(dst):
            raise Refusal('a withdrawn copy of that page is already held')
        if not dry:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.replace(full, dst)
        return 'held', md5_bytes(cur), os.path.relpath(dst, WORKSHOP)
    if cur == hb:
        return 'restored', md5_bytes(cur), md5_bytes(hb)
    if not dry:
        tmp = full + '.withdraw-new'
        with open(tmp, 'wb') as f:
            f.write(hb)
        os.replace(tmp, full)
    return 'restored', md5_bytes(cur), md5_bytes(hb)


# --------------------------------------------------------------------------- the pages the ROWS built
def generated_pages(byfile):
    """THE INVERSE IS NOT COMPLETE UNTIL THE PAGES THIS WAVE'S NEW ROWS BUILT ARE OFF THE TREE TOO
    (lane JSETV3's item 5: after a withdrawal and the regen, ONE generated entity page for a row only
    a withdrawn wave had added was still served, so the tree was not the never-applied tree).

    A generated entity page carries no bytes in any delta: it exists because a ROW exists. The regen
    builds a page for every row it finds and NEVER sweeps a page whose row is gone, so taking the row
    out does not take the page out — and the fault is the withdrawal's to fix, not the regen's: the
    withdrawal is what made the row disappear.

    So: for every row key this wave delivered that HEAD DOES NOT CARRY (the row is the wave's own
    minting, and the never-applied tree has neither the row nor its page), the page <kind>/<id>.html is
    inverted by the same page inverse as any other page — HEAD's bytes where HEAD has them, aside into
    the store where it has none. A key HEAD does carry is left alone: its row goes back to HEAD's row
    and the regen rebuilds its page from that row.

    Rule-agnostic: no rule, step, check or item class is tested. The road is the row that spells the
    page — the same road waves_for_path already maps a red ON such a page by."""
    out = []
    for relfile, keys in sorted(byfile.items()):
        m = SHARD_RE.match(relfile)
        if not m or m.group(1) not in ENTITY_KINDS:
            continue          # awards and reigns rows build no page of their own
        kind = m.group(1)
        hb = head_bytes(relfile)
        hkeys = set()
        if hb is not None:
            try:
                hrows, _ = container_of(json.loads(hb.decode('utf-8')), relfile)
            except (ValueError, Refusal):
                raise Refusal('the committed registry file cannot be read')
            hkeys = {key_of_row(r, 'id') for r in hrows if isinstance(r, dict)}
        for k in sorted(keys):
            if k in hkeys:
                continue
            p = '%s/%s.html' % (kind, k)
            if os.path.exists(os.path.join(ROOT, p)):
                out.append(p)
    return sorted(set(out))


# --------------------------------------------------------------------------- the stub and the wave
def strip_stub_line(wave_name, dry):
    """append-commit-line.py's inverse: the wave's own line leaves the commit stub."""
    stub = os.path.join(ROOT, 'ops', 'commit-stub.txt')
    try:
        text = open(stub, encoding='utf-8').read()
    except OSError:
        return 0
    lines = text.split('\n')
    tag = '(wave %s)' % wave_name
    keep = [l for l in lines if tag not in l]
    if len(keep) == len(lines):
        return 0
    if not dry:
        open(stub, 'w', encoding='utf-8').write('\n'.join(keep))
    return len(lines) - len(keep)


def unready(wd, label, reason, dry):
    """READY and APPLIED aside, the reason in the wave dir and IN THE MARKER, and the wave listed for
    the drain.

    THE MARKER NAME IS THE HAND-OFF (lane JSETV2's D2). READY.withdrawn-<label> told no one: flow-report
    classes a wave by its last verdict, which is a PASS, so the wave read PASSED-UNMARKED, --worklist
    (BLOCKED and UNJUDGED only) never listed it, nothing anywhere reads holdings/WITHDRAWN-FROM-BATCH-*,
    and check-owed offered the same law set that passed it, so it went READY again, re-landed the next
    window and re-redded the next cycle -- for ever, with no owner ever told. READY.held-withdrawn-<label>
    is a name flow-report ALREADY understands: any READY.held* is BLOCKED, class WINDOW-HELD (hook
    HELDSTATE1), counted in BLOCKED and listed by --worklist under the wave's family, where an owner lane
    is briefed from. The reason is written into the marker file itself and into the wave's holdings, so
    the owner who opens the wave the worklist named reads WHY in the first file they look at."""
    moved = []
    for m in ('READY', 'APPLIED'):
        src = os.path.join(wd, m)
        suffix = '.held-withdrawn-%s' % label if m == 'READY' else '.withdrawn-%s' % label
        if not os.path.exists(src):
            # IDEMPOTENT (lane JSETV3's item 4): the marker this tool has already written IS the done
            # mark on disk. A kill between the move and the journal save must not make `finish` read
            # this as undone work, and must never move a marker twice.
            try:
                pre = sorted(e for e in os.listdir(wd) if e.startswith(m + suffix))
            except OSError:
                pre = []
            moved += pre[:1]
            continue
        dst = src + suffix
        if os.path.exists(dst):
            dst = '%s-%s' % (dst, datetime.datetime.now().strftime('%H%M%S'))
        if not dry:
            os.replace(src, dst)
            if m == 'READY':
                with open(dst, 'w', encoding='utf-8') as f:
                    f.write(reason + '\n')
        moved.append(os.path.basename(dst))
    hold = os.path.join(wd, 'holdings')
    note = os.path.join(hold, 'WITHDRAWN-FROM-BATCH-%s.txt' % label)
    if not dry:
        os.makedirs(hold, exist_ok=True)
        with open(note, 'w', encoding='utf-8') as f:
            f.write(reason + '\n')
        try:
            subprocess.run(['bash', CHECK_OWED, 'add', wd, 'withdrawn-red:%s' % label],
                           stdin=subprocess.DEVNULL, capture_output=True)
        except OSError:
            pass
    return moved


# --------------------------------------------------------------------------- the steps, durably
def run_steps(rec, rows):
    """Carry out every step of one withdrawal line that is not already marked done, AND SAVE THE
    JOURNAL AFTER EACH STEP (lane JSETV3's item 4).

    The fault this answers: the done marks reached disk only in the ONE save at the end of the run, so
    a kill after any page move left a line whose record said nothing had been done. `finish` then
    re-ran a done step — invert_page on a page already held — and refused for ever with "the page this
    wave delivered is no longer on the tree", so the line never converged and every later withdrawal
    was refused until a hand edited the journal.

    TWO ANSWERS, BOTH NEEDED, because a kill can always land between a move and the save that records
    it: (1) completion is DURABLE the moment it happens — one atomic save_journal per step (tmp +
    os.replace, as save_journal has always done); (2) every step is IDEMPOTENT — a page already held or
    already at HEAD's bytes, a row key already removed where HEAD has none, a marker already aside, a
    wing already back at HEAD's stamp, a stub line already gone all count as DONE and write nothing.
    So the worst a kill can cost is one step re-run over its own finished work, which changes nothing.

    The same function runs the steps for `plan` and for `finish`: there is one road, so what converges
    a killed line is exactly what a clean run does."""
    done = rec.setdefault('done', {})
    for k in ('pages', 'genpages', 'files'):
        done.setdefault(k, {})
    for p in rec.get('pages') or []:
        if p in done['pages']:
            continue
        done['pages'][p] = list(invert_page(p, False))
        save_journal(rows)
    for p in rec.get('genpages') or []:
        if p in done['genpages']:
            continue
        done['genpages'][p] = list(invert_page(p, False))
        save_journal(rows)
    for f, ks in (rec.get('files') or {}).items():
        if f in done['files']:
            continue
        done['files'][f] = list(invert_rows(f, set(ks), False))
        save_journal(rows)
    # AFTER the rows, never before: a registry file HEAD does not carry, left empty by the row step,
    # comes off the tree (invert_regfile). Recorded step by step like the rest.
    done.setdefault('newfiles', {})
    for f in rec.get('newfiles') or []:
        if f in done['newfiles']:
            continue
        done['newfiles'][f] = list(invert_regfile(f, False))
        save_journal(rows)
    if 'dates' not in done:
        rec['dates'] = done['dates'] = list(invert_dates(rec.get('wings') or [], False))
        save_journal(rows)
    if 'stub' not in done:
        rec['stub'] = done['stub'] = strip_stub_line(rec['wave'], False)
        save_journal(rows)
    if 'markers' not in done:
        # the reason is carried ON THE LINE, so a `finish` writes the same marker and the same holdings
        # file a clean run would (it used to write "withdrawn (finished)" and lose the red's reason).
        rec['markers'] = done['markers'] = unready(
            rec['dir'], rec.get('label', 'x'), rec.get('reason') or 'withdrawn (finished)', False)
        save_journal(rows)
    rec.pop('pending', None)
    rec.pop('stuck', None)
    save_journal(rows)


# --------------------------------------------------------------------------- plan
def plan(argv):
    fp = label = None
    maxw = 3
    dry = '--dry' in argv
    for i, a in enumerate(argv):
        if a == '--fp':
            fp = argv[i + 1]
        elif a == '--label':
            label = argv[i + 1]
        elif a == '--max':
            maxw = int(argv[i + 1])
    label = label or 'x'
    if not fp or not os.path.exists(fp):
        say('no term-free item list given'); return 2
    items = [l for l in open(fp, encoding='utf-8').read().split('\n') if l.strip()]
    if not items:
        say('REFUSED — the red has no items; nothing withdrawn'); return 3

    waves, why = batch()
    if waves is None:
        say('REFUSED —', why, '— nothing withdrawn'); return 3
    bypath, byid, bykind, info = build_index(waves)

    # 1. WHERE is each failure, and which wave of this batch delivered it? No rule is tested.
    want, nopath, standing = set(), 0, 0
    for it in items:
        ps = paths_of_item(it)
        if not ps:
            nopath += 1
            continue
        hit = set()
        for p in ps:
            w, _how = waves_for_path(p, bypath, byid, bykind)
            hit |= w
        if not hit:
            standing += 1
        else:
            want |= hit
    if nopath:
        say('REFUSED — %d of %d item(s) of this red name no path at all, so this red cannot be shown '
            'to be the batch\'s doing; nothing withdrawn and the red takes today\'s path' % (nopath, len(items)))
        return 3
    if standing:
        say('REFUSED — %d of %d item(s) name a path NO wave of this %d-wave batch delivered (a standing '
            'page of the tree): withdrawing a wave could not clear this red; today\'s path'
            % (standing, len(items), len(waves)))
        return 3

    # 2. dependants come out with their elder, or nothing does
    full = set(want)
    for _ in range(len(waves)):
        more = set()
        for w in full:
            more |= dependants(w, waves)
        if more <= full:
            break
        full |= more
    cap = min(maxw, max(1, len(waves) // 3))
    if len(full) > cap:
        say('REFUSED — this red maps to %d wave(s) (%d named by the red, %d dependant) and the bound is '
            '%d of a %d-wave batch: a red this wide is not one bad wave; today\'s path'
            % (len(full), len(want), len(full) - len(want), cap, len(waves)))
        return 3

    # 3. the inverse plan, whole or not at all
    # OWNERS ARE COUNTED OVER THE WHOLE BATCH, NEVER ONLY OVER THE WAVES STAYING (lane JSETV2's D1).
    # Counting against `others` alone let a page or row key that TWO WITHDRAWN waves both deliver
    # through the dry pass -- the dry pass does not model the first wave's move -- and the real run
    # then refused on the second wave with the first already off the tree: a half-withdrawn tree, and a
    # stuck line `finish` could never converge, refusing every later withdrawal until a hand edited the
    # journal. A page or key with more than one owner anywhere in the batch now refuses the WHOLE
    # withdrawal before anything moves, inside the withdrawn set or outside it.
    # AN OPAQUE WRITER COUNTS, AND THE FIRST DRAFT COULD NOT SEE ONE (lane WDRAWV1's fault 3, round 2).
    # The multi-writer refusal above is only as good as the key map, and the key map is built from rows
    # whose key this tool can SPELL. A review-queue correction names its record in a nested `match`
    # object, so a wave carrying one contributes NO key -- and when that wave STAYS, its `unknown` is
    # never consulted, because the unknown check runs only over the waves coming out. The reader's
    # fixture is exactly that: Q1 is withdrawn, Q2 stays and had corrected the same record, and Q1's
    # inverse put the record back to HEAD and took Q2's later value with it. So a wave now also reports
    # the registry FILES it writes OPAQUELY, and a withdrawn wave that touches such a file refuses:
    # somewhere in that file may stand a record a staying wave owns, and this tool cannot tell which.
    pown, kown, opaque_owner = {}, {}, {}
    for w in waves:
        p, k, _u, _rf, op = info[w]
        for x in op:
            opaque_owner.setdefault(x, set()).add(w)
        for x in p:
            pown.setdefault(x, set()).add(w)
        for x in k:
            kown.setdefault(x, set()).add(w)
    held = set_aside_pages()
    redacted, guard_why = redacted_this_cycle(label)
    if guard_why:
        say('REFUSED — the name guard cannot answer: %s. In doubt the whole withdrawal refuses; nothing '
            'is moved and this red takes today\'s path' % guard_why)
        return 3
    jrows = load_journal()
    # A PENDING LINE IS A HAND'S WORK, NEVER A SECOND RUN'S (the shape set-aside.py's own SAFIX1 order
    # gives it, and lane JSETV1's D2/D3 in one sentence): while a line this tool wrote is half done,
    # nothing else is withdrawn and nothing is withdrawn twice. `finish` completes it; a hand undoes it
    # from the md5s the line records.
    halfdone = [r for r in active(jrows) if r.get('pending') or r.get('stuck')]
    if halfdone:
        say('REFUSED — %d withdrawal line(s) are PENDING from an interrupted run (first: %s); '
            'withdraw-wave.py finish completes them, or a hand undoes them. Nothing withdrawn and the '
            'red takes today\'s path' % (len(halfdone), halfdone[0].get('wave')))
        return 3
    heldj = {p for r in active(jrows)
             for p in ((r.get('pages') or []) + (r.get('genpages') or []))}
    plans = []
    namework = []          # R3: the batches whose own name work this withdrawal takes back off the tree
    for w in sorted(full):
        pages, rowkeys, unknown, regfiles, _opaque = info[w]
        if unknown:
            # NAMED, NOT JUST CLASSED (lane WDRAW1). The old line gave only a path class, so an owner
            # read "data/<name>.json" and had to open the delta to learn which family stopped the
            # repair. Every refusal now carries the family's own reason in plain words.
            say('REFUSED — %s carries %d delta element(s) this tool cannot invert; a wave comes out '
                'whole or not at all, so nothing is withdrawn. First: %s — %s'
                % (os.path.basename(w), len(unknown), pclass(unknown[0][0]), unknown[0][1]))
            for _rel, _why in unknown[1:4]:
                say('   also: %s — %s' % (pclass(_rel), _why))
            return 3
        for p in pages:
            if len(pown.get(p, ())) > 1:
                say('REFUSED — a page of %s was also written by %d other wave(s) of this batch (%s): the '
                    'before-image is not this wave\'s alone, whether those waves come out or stay; '
                    'today\'s path' % (os.path.basename(w), len(pown[p]) - 1, ref(p)))
                return 3
            if p in held or p in heldj:
                say('REFUSED — %s is already held by an active set-aside or withdrawal line (%s); nothing moved'
                    % (ref(p), 'set-aside' if p in held else 'withdrawal'))
                return 3
        for k in rowkeys:
            if len(kown.get(k, ())) > 1:
                say('REFUSED — a row key of %s was also written by %d other wave(s) of this batch '
                    '(%s), so its before-image is not this wave\'s alone; today\'s path'
                    % (os.path.basename(w), len(kown[k]) - 1, ref(k[0])))
                return 3
        byfile = {}
        for (f, k) in rowkeys:
            byfile.setdefault(f, set()).add(k)
        for f in sorted(byfile):
            others = opaque_owner.get(f, set()) - {w}
            if others:
                say('REFUSED — %s writes rows of %s, and %d other wave(s) of this batch write that same '
                    'registry through a correction whose record this applier\'s own key does not spell. '
                    'A record they own could be one this undo would put back to HEAD, and there is no '
                    'way to tell which, so the whole withdrawal refuses; today\'s path'
                    % (os.path.basename(w), ref(f), len(others)))
                return 3
        mine = wings_of(w)
        for o in waves:
            if o not in full:
                mine -= wings_of(o)
        # the pages this wave's OWN new rows made the regen build (item 5): they come out with it
        try:
            gen = generated_pages(byfile)
        except Refusal as e:
            say('REFUSED — %s: %s; nothing withdrawn' % (os.path.basename(w), e))
            return 3
        for p in gen:
            if p in held or p in heldj:
                say('REFUSED — %s is already held by an active set-aside or withdrawal line (%s); nothing moved'
                    % (ref(p), 'set-aside' if p in held else 'withdrawal'))
                return 3
        # NO PRIVACY PROTECTION WEAKENED: not one page this withdrawal would put back to HEAD's bytes
        # may be a page a redactor of this cycle changed (see redacted_this_cycle()'s own head). Tested
        # over the DELIVERED pages, the GENERATED pages and the epitaph host pages alike, because the
        # same page inverse runs on all three, and before anything moves.
        for p in sorted(set(pages) | set(gen)):
            if p in redacted:
                say('REFUSED — %s is a page a redactor of this cycle changed, so HEAD\'s bytes are the '
                    'bytes BEFORE that redaction and putting them back would serve again what the '
                    'redaction took off. Nothing is withdrawn and nothing is moved; this red takes '
                    'today\'s path' % ref(p))
                return 3
        # R3: IS THIS BATCH'S OWN NAME WORK BEING WITHDRAWN? It is NOT a reason to refuse (round 3: the
        # site serves HEAD, the batch has never been public, and a refusal leaves the public seeing the
        # same names AND stops everybody else's work). It is a reason to SAY SO and write it down, so
        # the work is put first in the next run. The same three reads round 2 refused on are kept for
        # exactly this, and for nothing else.
        name_work = wave_announces_a_name_pass(w)
        if not name_work:
            for rel, old, new in reversed_corrections(w):
                if correction_is_privacy(old, new):
                    name_work = 'a correction with the shape of a name pass'
                    break
        if name_work:
            namework.append((os.path.basename(w), name_work))
        # A REGISTRY FILE THIS WAVE PUT ON THE TREE THAT HEAD DOES NOT CARRY comes off with it, after the
        # rows (see keys_delivered's own head: a new wing's empty shard holds no key, so the row arm
        # never reaches it). Only those; a file HEAD carries is a row question, never a file question.
        newfiles = sorted(f for f in regfiles if head_bytes(f) is None)
        plans.append({'wave': w, 'pages': sorted(pages), 'genpages': gen, 'byfile': byfile,
                      'newfiles': newfiles, 'wings': sorted(mine)})

    # 4. a DRY pass first: every refusal this tool can see is raised before anything moves
    #
    # THE DRY PASS MODELS EVERYTHING THE REAL PASS DOES (lane WDRAWV1's fault 4). It did not: the real
    # invert_page and invert_regfile refuse on "a withdrawn copy is already held" -- a path the store
    # ALREADY carries from an earlier withdrawal, because the store is never emptied by release -- and
    # the dry pass never looked in the store at all. So a plan could pass dry, start moving, and refuse
    # halfway, leaving the half-done tree and the stuck line this whole order exists to prevent. The
    # store is now checked for EVERY path the plan would hold, before anything moves.
    for pl in plans:
        for p in sorted(set(pl['pages']) | set(pl['genpages']) | set(pl['newfiles'])):
            if head_bytes(p) is None and os.path.exists(os.path.join(STORE, p)):
                say('REFUSED — %s would be held aside, and a withdrawn copy of that path is already in '
                    'the store from an earlier withdrawal; the real pass would refuse halfway, so '
                    'nothing is moved now' % ref(p))
                return 3
    for pl in plans:
        try:
            for p in pl['pages'] + pl['genpages']:
                invert_page(p, True)
            for f, ks in pl['byfile'].items():
                invert_rows(f, ks, True)
            for f in pl['newfiles']:
                invert_regfile(f, True)
            invert_dates(pl['wings'], True)
        except Refusal as e:
            say('REFUSED — %s: %s; nothing withdrawn' % (os.path.basename(pl['wave']), e))
            return 3

    if dry:
        for pl in plans:
            say('DRY %s: %d page(s), %d generated page(s), %d registry file(s), %d row key(s)'
                % (os.path.basename(pl['wave']), len(pl['pages']), len(pl['genpages']),
                   len(pl['byfile']), sum(len(v) for v in pl['byfile'].values())))
        say('DRY: would withdraw %d of %d wave(s); nothing was written' % (len(plans), len(waves)))
        return 0

    # 5. THE ORDER IS THE SAFETY (set-aside.py's own shape): the line is written FIRST and marked
    # pending, so a kill leaves a line that says exactly what was half done and never auto-releases.
    reason = ('withdrawn from the batch of cycle %s: the gate named %d item(s) on page(s) this wave '
              'delivered. Nothing of the wave is lost: its delta stands whole and its tree changes were '
              'put back exactly as they were before the window applied it. It is BLOCKED work now, not '
              'ready work: it does not land again until it is REBUILT and RE-HANDED (a fresh law set on '
              'the rebuilt wave, then mark-ready). The red\'s own term-free items are in %s.'
              % (label, len(items), os.path.join(SCRATCH, 'red-handler')))
    recs = []
    for pl in plans:
        rec = {'at': now(), 'label': label, 'wave': os.path.basename(pl['wave']), 'dir': pl['wave'],
               'items': len(items), 'pages': pl['pages'], 'genpages': pl['genpages'],
               'wings': pl['wings'], 'reason': reason, 'newfiles': pl['newfiles'],
               'namework': dict(namework).get(os.path.basename(pl['wave'])),
               'files': {f: sorted(ks) for f, ks in pl['byfile'].items()},
               'pending': 1, 'done': {'pages': {}, 'genpages': {}, 'files': {}, 'newfiles': {}}}
        recs.append(rec)
    rows = jrows + recs
    save_journal(rows)
    # R3 BEFORE THE POINT OF NO RETURN (round-4 fault 3): the journal line is on disk and nothing has
    # moved yet. If the kill comes now, or between any two steps below, an `open` row already names the
    # batch whose name work is coming off the tree.
    if namework:
        nw_open(namework, label)
    stuck = []
    for rec in recs:
        try:
            # ONE ROAD, AND EVERY STEP RECORDED THE MOMENT IT HAPPENS (item 4): the same run_steps
            # `finish` uses, so a killed line converges along the road the clean run took.
            run_steps(rec, rows)
        except (Refusal, OSError) as e:
            rec['stuck'] = e.__class__.__name__ if isinstance(e, OSError) else str(e)
            save_journal(rows)
            stuck.append(rec)
    for rec in recs:
        say('WITHDRAWN %s: %d page(s) %s, %d generated page(s), %d registry file(s), %d row key(s), '
            '%d minted registry file(s) %s, stub line(s) removed %s, markers aside %s'
            % (rec['wave'], len(rec['pages']),
               ','.join(sorted({v[0] for v in rec['done']['pages'].values()})) or '-',
               len(rec['done']['genpages']), len(rec['files']),
               sum(len(v) for v in rec['files'].values()),
               len(rec.get('newfiles') or []),
               ','.join(sorted({v[0] for v in rec['done'].get('newfiles', {}).values()})) or '-',
               rec.get('stub', 0), ','.join(rec.get('markers', [])) or '-'))
    if namework:
        nw_close(namework, label)
        say('NAME WORK WITHDRAWN: %d of the withdrawn batch(es) carried their own name corrections, and '
            'this undo put those pages and rows back to HEAD — which is what the public already sees, no '
            'more. The work is NOT lost and NOT forgotten: each batch stands in desk/%s so the next run '
            'takes it first, and each keeps its whole delta. Batch(es): %s'
            % (len(namework), os.path.basename(NAMES), ', '.join(n for n, _h in namework)))
    if stuck:
        for rec in stuck:
            say('INCOMPLETE %s: %s — the line stands and is PENDING: it never releases itself; '
                '`finish` completes it or a hand undoes it from the md5s it records' % (rec['wave'], rec['stuck']))
        say('%d of %d wave(s) could not be withdrawn whole; the red stops as it would today'
            % (len(stuck), len(recs)))
        return 3
    say('withdrew %d of %d wave(s) of this batch; the other %d stand. The regen and ONE full gate follow '
        'and alone decide; the withdrawn wave(s) are listed for the drain. Journal: %s'
        % (len(recs), len(waves), len(waves) - len(recs), JOURNAL))
    return 0


# --------------------------------------------------------------------------- finish / list / report
def finish(argv):
    """Converge a line a kill left half done, by running THE SAME run_steps a clean withdrawal runs.
    A step the line records as done is skipped; a step a kill cut off before its record reached disk is
    re-run over its own finished work and changes nothing, because every step is idempotent (a page
    already held or already at HEAD's bytes, a row key already removed where HEAD has none, a marker
    already aside, a wing already back at HEAD's stamp, a stub line already gone). Nothing here can
    serve MORE than the line says."""
    rows = load_journal()
    n = 0
    for rec in active(rows):
        if not rec.get('pending') and not rec.get('stuck'):
            continue
        try:
            run_steps(rec, rows)
            n += 1
            # R3: a line this converges closes its own row (round-4 fault 3), and writes one first if the
            # kill came before `plan` could -- so `finish` is a road to a closed row, never a lost one.
            if rec.get('namework'):
                nw_open([(rec['wave'], rec['namework'])], rec.get('label', 'x'))
                nw_close([(rec['wave'], rec['namework'])], rec.get('label', 'x'))
            say('FINISHED %s' % rec['wave'])
        except (Refusal, OSError) as e:
            rec['stuck'] = e.__class__.__name__ if isinstance(e, OSError) else str(e)
            say('STILL INCOMPLETE %s: %s' % (rec['wave'], rec['stuck']))
    save_journal(rows)
    say('finished %d; still pending %d'
        % (n, len([r for r in active(rows) if r.get('pending') or r.get('stuck')])))
    return 0


def release(argv):
    """A withdrawal is spent the moment its wave LANDS again: the drain re-judged it, a later window
    applied it, and the tree carries its work once more. Such a line is closed (kept, with released=,
    as the audit trail). A PENDING or stuck line is never released by machine — `finish` or a hand."""
    rows = load_journal()
    n = 0
    for r in active(rows):
        if r.get('pending') or r.get('stuck'):
            continue
        ap = os.path.join(r.get('dir') or '', 'APPLIED')
        try:
            fresh = os.path.isfile(ap)
        except OSError:
            fresh = False
        if not fresh:
            continue
        r['released'] = now()
        r['released_why'] = 'the wave landed again in a later window'
        n += 1
        say('RELEASED %s: it landed again' % r['wave'])
    if n:
        save_journal(rows)
    say('released %d; still active %d' % (n, len(active(rows))))
    return 0


def listing(argv):
    rows = active(load_journal())
    for r in rows:
        say('%s\t%s\tcycle %s\tpages %d\tfiles %d%s'
            % (r.get('at'), r.get('wave'), r.get('label'), len(r.get('pages') or []),
               len(r.get('files') or {}), '\tPENDING' if r.get('pending') or r.get('stuck') else ''))
    say('%d active' % len(rows))
    return 0


def report(argv):
    rows = active(load_journal())
    if not rows:
        print('wave withdrawals: none active')
        return 0
    pend = [r for r in rows if r.get('pending') or r.get('stuck')]
    print('GAP: wave withdrawal: %d wave(s) were withdrawn from a batch and are back with the drain '
          '(%d line(s) PENDING, which a hand finishes with withdraw-wave.py finish); oldest %s; list: %s'
          % (len(rows), len(pend), min(r['at'] for r in rows), JOURNAL))
    return 1


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'report'
    argv = sys.argv[2:]
    if cmd == 'plan':
        return plan(argv)
    if cmd == 'finish':
        return finish(argv)
    if cmd == 'release':
        return release(argv)
    if cmd == 'list':
        return listing(argv)
    if cmd == 'report':
        return report(argv)
    print(__doc__.split('\n\n')[0])
    return 2


if __name__ == '__main__':
    sys.exit(main())
