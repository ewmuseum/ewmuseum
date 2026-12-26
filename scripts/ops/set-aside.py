#!/usr/bin/env python3
"""PRIVACY SET-ASIDE — a privacy page red costs only what it names.

    scripts/ops/set-aside.py plan --fp <items> [--targets <list>]   decide + record what this red sets aside
    scripts/ops/set-aside.py list                                   the active lines, term-free
    scripts/ops/set-aside.py release                                release every line whose cause is gone
    scripts/ops/set-aside.py drop <key> [...]                       drop a line by hand (an ALLOW was filed)
    scripts/ops/set-aside.py report                                 one GAP line for standing-check / wave-state (exit 1 if any)

WHY (coordinator, 2026-11-17; GAVELS the Janitor: cycles are an absurd length, "preserve privacy but not at this absurd
cost"): over cycles 855-869, 17 of 32 reds were privacy reds whose every term-free item named a PAGE, and 13 of the 14
pages named were GENERATED (characters/*.html, characters/a-z/*.html). The canonical gate regenerates those pages itself
(build:data -> refresh:links -> chrome -> stats) before it runs privacy, so a redaction written into a generated page is
undone inside the gate: the redactors change 0 occurrences, the fingerprint repeats, and the handler waits or gives up
(866 and 867 gave up after about 12 h; 868 waited 3193 s; 869 waited 481+1084 s). Nothing in that is privacy work: the
page never ships either way. What it costs is the whole cycle.

So a privacy red that names only pages is made to cost ONLY WHAT IT NAMES. For each page the red named this tool
records one line in the set-aside file and nothing else on the tree is touched:

  mask  (D693, "when in doubt, mask" -- PREFERRED): the generated page's own row stays in the build, with the ledger
        term the red named replaced by the museum's marker in the fields that carry it. The page, its a-z row, its
        roster row and every inbound auto-link all keep being served; only the flagged words are withheld. The line
        carries the ALREADY-MASKED field values, so this file is term-free and scripts/build-data.mjs needs no ledger.
  hold: the row leaves the build (scripts/build-data.mjs drops it), and an rps row leaves its SHARD too, whole, into a
        kept sidecar beside its held page (<held page>.rp-row.json; the shard re-written byte for byte in its own
        format), so validate.mjs has no shard row left to dangle against the held page. Used only where masking cannot
        reach the term: the term is part of the row's own identity (id, slug, name, served_url), which also spells the
        page's address. `release` puts row and page back byte for byte, or refuses and leaves them withheld.
  A GENERATED rp YEAR REGISTER (rps/<year>/*.html and rps/index.html) carries no row of its own and is rebuilt by the
        gate itself, so no redaction or page-level set-aside survives one gate run: a red naming one is traced to the
        row(s) it lists and each is masked or held above (cycle 904: untraced, 2 h 49 min, no commit).
  page-head / page-hold: a NON-generated served page (promotions/*/archive/*.html, promotions/*/rp/*.html, an essay, a
        hand-authored page) is set aside at page level, never by row: tracked and changed -> its committed HEAD text is
        restored (the verbatim artifact's own words are never edited); untracked (a page this cycle introduced) -> the
        file is moved aside under the workshop and the build no longer serves it.

REFUSAL IS THE DEFAULT. An item naming no file, a page this tool cannot resolve to a row, a term that is in neither the
row nor the page, a declared-count or header-detail item (those have their own fixers): `plan` exits 3 and changes
nothing, so red-handler.sh stops exactly as it does today. Nothing here weakens a check, widens an allow, writes an
ALLOW row, or publishes anything: the set-aside only ever serves LESS than the tree does.

SELF-RELEASE. Every line names its cause: the ledger source + row whose term stands in that shard row (or that page).
`release` re-reads the cause and releases the line the moment it is gone -- the term was redacted at source by hand, the
shard row was rewritten, the page was re-mined, or the ledger row itself was retired (a ruling). A released line stops
applying at the next build:data and is kept in the file with released=<when> as the audit trail. A page-scoped ALLOW does
NOT auto-release (the term is still in the row, by design): it is dropped by hand with `drop`, and until then the GAP
line below keeps saying so. `report` prints one GAP line and exits 1 while any line is active, so standing-check.sh and
wave-state.py say every run which rows the museum is not serving in full and since when -- a set-aside is never silent.

TERM-FREE OUTPUT: nothing this tool prints carries a ledger term, a quoted line or a line number -- paths, ids, field
paths, ledger source + row number, class and counts only. The ledger is read (as scripts/ops/gate-fail-redact.py reads
it) and never printed.
"""
import os, sys, re, json, csv, datetime, subprocess, hashlib

ROOT = os.environ.get('MUSEUM_ROOT') or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKSHOP = os.environ.get('WORKSHOP_ROOT') or os.path.join(os.path.dirname(ROOT), 'archive')
LEDGER = os.path.join(WORKSHOP, 'privacy', 'redaction-ledger.tsv')
SET_ASIDE = os.environ.get('PRIVACY_SET_ASIDE') or os.path.join(WORKSHOP, 'desk', 'privacy-set-aside.jsonl')
HELD_PAGES = os.environ.get('PRIVACY_HELD_PAGES') or os.path.join(WORKSHOP, 'desk', 'held-pages')
DATA = os.path.join(ROOT, 'data')
SHARDS = os.path.join(DATA, 'shards')

# page dir -> shardable type whose rows spell <dir>/<id>.html
PAGE_TYPES = {'characters': 'characters', 'units': 'units', 'titles': 'titles', 'shows': 'shows', 'rps': 'rps'}
# generated aggregate pages: carry no row of their own, so the entity lines cover them
AGG_RE = re.compile(r'^(?:characters|units|titles)/a-z/[^/]+\.html$|^[^/]+\.html$|^promotions/[^/]+/(?:index|roster|titles|shows|storylines)\.html$')
ENTITY_RE = re.compile(r'^(characters|units|titles|shows|rps)/([^/]+)\.html$')
# SAFIX1 (fault 1): the generated rp year registers. No row of their own, and no entity line covers
# them: the register renders each row's title and its served_url AS THE HREF, so a denied term in a
# row's ADDRESS lands here and on no page the entity shapes see. SHOWS registers are deliberately out
# (their rows share pages in bulk -- 1,072 rows over 175 pages -- and a hold moves the page).
REGISTER_RE = re.compile(r'^rps/((?:19|20)\d\d|undated)/(?:index|\d+)\.html$|^rps/index\.html$')
REGISTER_FIELDS = ('title', 'served_url', 'page', 'date', 'promotion', 'venue', 'id', 'slug', 'name')
# a served artifact whose words are never edited (CLAUDE.md invariant 4), plus essays
VERBATIM_RE = re.compile(r'^promotions/[^/]+/(?:archive|rp)/[^/]+\.html$|^essays/[^/]+\.html$')
# SAFIX1: served_url/url/href joined these. A term inside the row's own ADDRESS cannot be masked: the
# marker lands in the href while the page goes on being served at the address -- LESS withheld, not more.
IDENTITY_FIELDS = ('id', 'slug', 'name', 'title', 'file', 'path', 'page', 'served_url', 'url', 'href')


def now():
    return datetime.datetime.now().isoformat(timespec='minutes')


def read_ledger():
    if not os.path.exists(LEDGER):
        return []
    return list(csv.reader(open(LEDGER, encoding='utf-8'), delimiter='\t'))


def term_for(L, n, k):
    """The ledger row the gate meant: row n (1-based, +/-1 as gate-fail-redact.py allows), verified by term length."""
    cands = [L[c] for c in (n - 1, n, n + 1)
             if 0 <= c < len(L) and L[c] and not L[c][0].startswith('#') and (k is None or len(L[c][0]) == k)]
    return cands[0] if cands else None


def marker_for(cls):
    if cls in ('contact-detail', 'contact', 'email', 'login-slug', 'login', 'handle'):
        return '[detail withheld]'
    return '[name withheld]'


def term_re(term):
    # SAFIX1 (fault 1, second half): a multi-word term is spelled with SPACES in a row's prose fields and
    # with HYPHENS in the slug that becomes the address -- where cycle 904's denied name stood. re.escape
    # matched only the spaced form, so the tool masked the title and left the address serving the term.
    # Any run of space, hyphen or underscore now matches: strictly MORE than the live tool, in every use.
    core = r'[\s\-_]+'.join(re.escape(w) for w in term.split()) or re.escape(term)
    return re.compile(r'(?<![A-Za-z0-9])' + core + r'(?![A-Za-z0-9])', re.I)


def load():
    if not os.path.exists(SET_ASIDE):
        return []
    out = []
    for ln in open(SET_ASIDE, encoding='utf-8'):
        ln = ln.strip()
        if not ln or ln.startswith('#'):
            continue
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def save(rows):
    d = os.path.dirname(SET_ASIDE)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    tmp = SET_ASIDE + '.new'
    with open(tmp, 'w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + '\n')
    os.replace(tmp, SET_ASIDE)


def key_of(r):
    return '%s:%s:%s:%s' % (r.get('mode'), r.get('type') or 'page', r.get('id') or r.get('page'), r.get('cause', ''))


def active(rows):
    return [r for r in rows if not r.get('released')]


# --------------------------------------------------------------------------- term-free references
# SAFIX1: nothing printed may carry an address, a slug or a row id (the red handler logs this stdout).
# A reference is the page's PATH CLASS plus a sha1[:12] of the address (or the id) -- stable across runs.
def pclass(p):
    if not p:
        return '<none>'
    out = []
    for i, s in enumerate(p.split('/')):
        if i == 0 and s in ('characters', 'units', 'titles', 'shows', 'rps', 'promotions',
                            'essays', 'collections', 'memorials'):
            out.append(s)
        elif re.fullmatch(r'(?:19|20)\d\d|undated', s):
            out.append('<year>')
        elif s.endswith('.html'):
            out.append(s if s == 'index.html' else '<name>.html')
        else:
            out.append('<seg>')
    return '/'.join(out)


def fpr(s):
    return hashlib.sha1((s or '').encode('utf-8')).hexdigest()[:12]


def ref(page, rid=None):
    return '%s fp=%s' % (pclass(page), fpr(page or rid or ''))


def ref_of(r):
    return ref(r.get('page'), r.get('id'))


def md5_bytes(b):
    return hashlib.md5(b).hexdigest()


# --------------------------------------------------------------------------- shards
def shard_files(type_):
    if not os.path.isdir(SHARDS):
        return []
    out = []
    for d in sorted(os.listdir(SHARDS)):
        p = os.path.join(SHARDS, d, type_ + '.json')
        if os.path.exists(p):
            out.append(p)
    return out


def find_row(type_, rid):
    for p in shard_files(type_):
        try:
            arr = json.load(open(p, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if not isinstance(arr, list):
            continue
        for row in arr:
            if isinstance(row, dict) and row.get('id') == rid:
                return p, row
    return None, None


def refs_elsewhere(type_, rid, own_shard):
    """How many OTHER shard rows name this id. A held row that another shard references makes
    registry-validate hard-fail ('"who" references unknown character/unit ...'), proved on a scratch copy
    (GATESET2, 2026-11-17: one held character row = 2 referential issues + 2 staleness issues), so a hold
    is only ever offered where nothing else names the row."""
    pat = '"%s"' % rid
    n = 0
    if not os.path.isdir(SHARDS):
        return 0
    for d in sorted(os.listdir(SHARDS)):
        sd = os.path.join(SHARDS, d)
        if not os.path.isdir(sd):
            continue
        for f in sorted(os.listdir(sd)):
            if not f.endswith('.json'):
                continue
            p = os.path.join(sd, f)
            try:
                txt = open(p, encoding='utf-8', errors='replace').read()
            except OSError:
                continue
            c = txt.count(pat)
            if p == own_shard:
                c -= 1   # the row's own "id" value
            if c > 0:
                n += c
    return n


# --------------------------------------------------------------------------- registers (fault 1)
def register_of(page):
    """The year a generated rp register covers, or None for the by-year root index; '' for no match."""
    m = REGISTER_RE.match(page or '')
    return (m.group(1) if m else '')


def row_year(row):
    """cross-reference.mjs showDateKey() mirrored exactly: the date is an OBJECT, a falsy one or
    precision "unknown" is undated, and a bare string date has no .date, so it is undated there too."""
    d = row.get('date')
    if not d or (isinstance(d, dict) and d.get('precision') == 'unknown'):
        return 'undated'
    s = str(d.get('date') or '') if isinstance(d, dict) else ''
    m = re.search(r'(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?', s)
    return m.group(1) if m else 'undated'


def page_shared(page, own_id):
    """How many OTHER shard rows, any type, cite this served page: a hold moves the page, so a shared
    one would red validate.mjs on the siblings and collide on the sidecar's name."""
    n = 0
    if not os.path.isdir(SHARDS):
        return 0
    for d in sorted(os.listdir(SHARDS)):
        sd = os.path.join(SHARDS, d)
        if not os.path.isdir(sd):
            continue
        for f in sorted(os.listdir(sd)):
            if not f.endswith('.json'):
                continue
            try:
                arr = json.load(open(os.path.join(sd, f), encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not isinstance(arr, list):
                continue
            for row in arr:
                if isinstance(row, dict) and row.get('id') != own_id and served_page_of(row) == page:
                    n += 1
    return n


def served_page_of(row):
    """The row's own served page, as a tree-relative path, or '' (an unserved/collected row)."""
    p = str(row.get('served_url') or row.get('page') or '').strip().lstrip('/')
    if not p or not p.endswith('.html') or '..' in p.split('/'):
        return ''
    return p


def rows_feeding(type_, year, rx):
    """Every shard row this register lists whose own text carries the term: the rendered fields first,
    and if those find nothing, any field of a row in the bucket (under-withholding is the one direction
    the bar forbids)."""
    for wide in (False, True):
        out = []
        for p in shard_files(type_):
            try:
                arr = json.load(open(p, encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not isinstance(arr, list):
                continue
            for row in arr:
                if not isinstance(row, dict):
                    continue
                if year is not None and row_year(row) != year:
                    continue
                hit = [fp_ for fp_, v in walk_strings(row) if rx.search(v)
                       and (wide or fp_.split('.')[0].split('[')[0] in REGISTER_FIELDS)]
                if hit:
                    out.append((p, row))
        if out:
            return out, ('wide' if wide else 'rendered')
    return [], 'none'


# --------------------------------------------------------------------------- the shard row (fault 2)
# A hold took the row out of the BUILD only and moved its page aside, leaving the row in the shard citing
# a page no longer on the tree -- exactly what validate.mjs's shard-to-page check fails, so the hold
# turned a privacy red into a validator red and stopped cycle 904 (reds 3, 4). The shape every reader
# agrees on is the hand fix of 19:38: the row LEAVES the shard into a kept sidecar beside the held page.
class Refusal(Exception):
    pass


def shard_format(raw, data):
    """The exact json.dumps() shape this shard file round-trips under, or None."""
    for ind in (1, 2, 4, None):
        for tail in ('\n', ''):
            for ea in (False, True):
                if (json.dumps(data, indent=ind, ensure_ascii=ea) + tail).encode('utf-8') == raw:
                    return {'indent': ind, 'tail': tail, 'ensure_ascii': ea}
    return None


def shard_bytes(data, fmt):
    return (json.dumps(data, indent=fmt['indent'], ensure_ascii=fmt['ensure_ascii']) + fmt['tail']).encode('utf-8')


def excise_row(shard_rel, rid, keep_path):
    """Take row `rid` out of its shard into the kept sidecar. Raises Refusal, writing nothing, unless
    every check holds."""
    sp = os.path.join(ROOT, shard_rel)
    try:
        raw = open(sp, 'rb').read()
        data = json.loads(raw.decode('utf-8'))
    except (OSError, ValueError):
        raise Refusal('the shard cannot be read')
    if not isinstance(data, list):
        raise Refusal('the shard is not a bare array')
    fmt = shard_format(raw, data)
    if fmt is None:
        raise Refusal('the shard does not round-trip byte for byte')
    hit = [i for i, r in enumerate(data) if isinstance(r, dict) and r.get('id') == rid]
    if len(hit) != 1:
        raise Refusal('the shard holds %d row(s) with that id' % len(hit))
    i = hit[0]
    row = data[i]
    newraw = shard_bytes(data[:i] + data[i + 1:], fmt)
    if os.path.exists(keep_path):
        raise Refusal('a kept row already stands beside the held page')
    info = {'shard': shard_rel, 'index': i, 'row': row, 'fmt': fmt,
            'md5_before': md5_bytes(raw), 'md5_after': md5_bytes(newraw), 'at': now()}
    os.makedirs(os.path.dirname(keep_path), exist_ok=True)
    tmp = keep_path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(info, f, indent=1, ensure_ascii=False)
        f.write('\n')
    os.replace(tmp, keep_path)
    tmp2 = sp + '.set-aside-new'
    with open(tmp2, 'wb') as f:
        f.write(newraw)
    os.replace(tmp2, sp)
    return os.path.relpath(keep_path, WORKSHOP), info


def restore_line(r):
    """Put a held line's page and row back EXACTLY. (ok, why). On any failure nothing has moved: the
    page goes back under the held pages before the refusal returns."""
    src = dst = None
    moved = False
    if r.get('held_at'):
        src = os.path.join(WORKSHOP, r['held_at'])
        dst = os.path.join(ROOT, r.get('page') or '')
        if not r.get('page'):
            return False, 'the line names no page to restore to'
        if not os.path.exists(src):
            # nothing to move back. With a kept row this is a half-undone hold only a hand can finish;
            # with no kept row the line simply clears, as the live tool clears it.
            if r.get('row_kept'):
                return False, 'the held page is gone and a kept row still stands'
            return True, 'the held page is already gone: nothing to move'
        if os.path.exists(dst):
            return False, 'the page address is occupied: the tree already serves a page there'
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.replace(src, dst)
        moved = True

    def back(why):
        if moved:
            os.replace(dst, src)
        return False, why

    keep = r.get('row_kept')
    if keep:
        k = os.path.join(WORKSHOP, keep)
        try:
            info = json.load(open(k, encoding='utf-8'))
            row, i, fmt = info['row'], int(info['index']), info['fmt']
        except (OSError, ValueError, KeyError, TypeError):
            return back('the kept row is missing or unreadable')
        sp = os.path.join(ROOT, info['shard'])
        try:
            raw = open(sp, 'rb').read()
        except OSError:
            return back('the shard is gone')
        if md5_bytes(raw) != info['md5_after']:
            return back('the shard moved since the hold: the row cannot be put back byte for byte')
        try:
            data = json.loads(raw.decode('utf-8'))
        except ValueError:
            return back('the shard cannot be parsed')
        if any(isinstance(x, dict) and x.get('id') == row.get('id') for x in data):
            return back('the shard already carries a row with that id')
        i = max(0, min(i, len(data)))
        newraw = shard_bytes(data[:i] + [row] + data[i:], fmt)
        if md5_bytes(newraw) != info['md5_before']:
            return back('the shard would not come back byte for byte')
        tmp = sp + '.set-aside-new'
        with open(tmp, 'wb') as f:
            f.write(newraw)
        os.replace(tmp, sp)
        os.replace(k, k + '.restored')   # kept, never deleted: the audit trail of the hold
    return True, 'row and page restored byte for byte'


def walk_strings(obj, path=''):
    """Every string leaf in a row, as (field path, value)."""
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk_strings(v, '%s.%s' % (path, k) if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_strings(v, '%s[%d]' % (path, i))


def set_path(obj, path, value):
    """Set one walk_strings() path on a row. Returns True on success."""
    toks = re.findall(r'\.?([A-Za-z0-9_-]+)|\[(\d+)\]', path)
    cur = obj
    parts = [(a or None, b) for a, b in toks]
    for i, (name, idx) in enumerate(parts):
        last = i == len(parts) - 1
        if name is not None:
            if not isinstance(cur, dict) or name not in cur:
                return False
            if last:
                cur[name] = value
                return True
            cur = cur[name]
        else:
            j = int(idx)
            if not isinstance(cur, list) or j >= len(cur):
                return False
            if last:
                cur[j] = value
                return True
            cur = cur[j]
    return False


# --------------------------------------------------------------------------- plan
def items_from_fp(path):
    out = []
    for ln in open(path, encoding='utf-8'):
        f = ln.rstrip('\n').split('\t')
        if len(f) < 2 or f[0] != 'privacy':
            return None, 'an item that is not a privacy item (step %s)' % (f[0] if f else '?')
        kind = f[1]
        if kind in ('global', 'scoped') and len(f) >= 5:
            m = re.match(r'(.*):row(\d+)$', f[2])
            if not m:
                return None, 'an item whose ledger source/row is unresolved'
            out.append({'kind': kind, 'src': m.group(1), 'row': int(m.group(2)),
                        'cls': f[3] if f[3] != '-' else 'real-name', 'page': f[4].strip()})
        else:
            return None, 'an item with no ledger row to set aside (%s)' % kind
    if not out:
        return None, 'no item'
    return out, None


def plan(argv):
    fp = tgt = None
    for i, a in enumerate(argv):
        if a == '--fp':
            fp = argv[i + 1]
        elif a == '--targets':
            tgt = argv[i + 1]
    if not fp or not os.path.exists(fp):
        print('set-aside: no term-free item list given'); return 2
    items, why = items_from_fp(fp)
    if items is None:
        print('set-aside: REFUSED —', why, '— nothing set aside'); return 3
    if tgt and os.path.exists(tgt):
        named = [x.strip() for x in open(tgt, encoding='utf-8').read().split('\n') if x.strip()]
        if any(not x.endswith('.html') for x in named):
            print('set-aside: REFUSED — this red names a non-page file; nothing set aside'); return 3
    L = read_ledger()
    rows = load()
    have = set(key_of(r) for r in active(rows))
    new, covered, refused = [], [], []
    for it in items:
        page, cause = it['page'], '%s:row%d' % (it['src'], it['row'])
        if page.startswith('/') or '..' in page.split('/'):
            refused.append((page, 'path')); continue
        led = term_for(L, it['row'], None)
        if not led:
            refused.append((page, 'ledger row %s is not in the ledger' % cause)); continue
        term, cls = led[0], (led[1] if len(led) > 1 and led[1] else it['cls'])
        rx = term_re(term)
        if REGISTER_RE.match(page):
            # fault 1: the register carries no row of its own and the gate rebuilds it, so nothing
            # written INTO it survives one gate run (904's identical red, twice): trace it to its rows.
            ryear = register_of(page)
            feeds, _pass = rows_feeding('rps', ryear, rx)
            if not feeds:
                refused.append((page, 'no rps row this register lists carries the term '
                                      '(a mention from elsewhere on the page)')); continue
            batch, bad = [], None
            for sp, row in feeds:
                rid = row.get('id')
                if not rid:
                    bad = 'a row this register lists carries no id'; break
                hits = [(p2, v) for p2, v in walk_strings(row) if rx.search(v)]
                ident = [p2 for p2, _ in hits if p2.split('.')[0].split('[')[0] in IDENTITY_FIELDS or p2 == 'id']
                rec = {'at': now(), 'type': 'rps', 'id': rid, 'page': served_page_of(row),
                       'cause': cause, 'cls': cls, 'shard': os.path.relpath(sp, ROOT),
                       'fields': sorted(p2 for p2, _ in hits)}
                if ident or rx.search(rid):
                    nshare = page_shared(rec['page'], rid) if rec['page'] else 0
                    if nshare:
                        bad = ('the term is in the row identity, so only a HOLD would reach it, and %d other '
                               'shard row(s) cite the same served page — a hand fix is needed' % nshare)
                        break
                    nref = refs_elsewhere('rps', rid, sp)
                    if nref:
                        bad = ('the term is in the row identity, so only a HOLD would reach it, and %d other '
                               'shard reference(s) to that id would turn this privacy red into a '
                               'registry-validate red (proved: GATESET2, 2026-11-17) — a hand fix is needed' % nref)
                        break
                    rec['mode'] = 'hold'
                    rec['why'] = ('the term is part of the row identity (%s), which this register renders'
                                  % ','.join(sorted(set(ident)) or ['id']))
                else:
                    rec['mode'] = 'mask'
                    rec['mask'] = [{'path': p2, 'value': rx.sub(marker_for(cls), v)} for p2, v in sorted(hits)]
                if key_of(rec) in have or key_of(rec) in set(key_of(b) for b in batch):
                    continue   # this row is already set aside for this cause; the register is covered by it
                batch.append(rec)
            if bad:
                refused.append((page, bad)); continue
            if not batch:
                covered.append(page); continue
            new.extend(batch); continue
        m = ENTITY_RE.match(page)
        if m and m.group(1) in PAGE_TYPES:
            type_, rid = PAGE_TYPES[m.group(1)], m.group(2)
            sp, row = find_row(type_, rid)
            if row is None:
                refused.append((page, 'no %s row with that id' % type_)); continue
            hits = [(p, v) for p, v in walk_strings(row) if rx.search(v)]
            if not hits:
                refused.append((page, 'the term is in no field of its %s row (a mention from elsewhere)' % type_)); continue
            ident = [p for p, _ in hits if p.split('.')[0].split('[')[0] in IDENTITY_FIELDS or p == 'id']
            rec = {'at': now(), 'type': type_, 'id': rid, 'page': page, 'cause': cause,
                   'cls': cls, 'shard': os.path.relpath(sp, ROOT), 'fields': sorted(p for p, _ in hits)}
            if ident or rx.search(rid):
                nref = refs_elsewhere(type_, rid, sp)
                if nref:
                    refused.append((page, 'the term is in the row identity, so only a HOLD would reach it, and %d other '
                                          'shard reference(s) to that id would turn this privacy red into a '
                                          'registry-validate red (proved: GATESET2, 2026-11-17) — a hand fix is needed'
                                    % nref))
                    continue
                rec['mode'] = 'hold'
                rec['why'] = 'the term is part of the row identity (%s), which spells the page filename' % ','.join(sorted(set(ident)) or ['id'])
            else:
                rec['mode'] = 'mask'
                rec['mask'] = [{'path': p, 'value': rx.sub(marker_for(cls), v)} for p, v in sorted(hits)]
            if key_of(rec) in have:
                refused.append((page, 'already set aside for %s (so this is not a change)' % cause)); continue
            new.append(rec); continue
        if AGG_RE.match(page):
            covered.append(page); continue
        if VERBATIM_RE.match(page) or page.endswith('.html'):
            full = os.path.join(ROOT, page)
            if not os.path.exists(full):
                refused.append((page, 'the page is not on the tree')); continue
            head = git_head_text(page)
            rec = {'at': now(), 'type': None, 'id': None, 'page': page, 'cause': cause, 'cls': cls,
                   'fields': ['<page>']}
            if head is None:
                rec['mode'] = 'page-hold'
                rec['why'] = 'the page is not committed: a page this cycle introduced is held out, not edited'
            else:
                if not rx.search(head):
                    rec['mode'] = 'page-head'
                    rec['why'] = "the committed text does not carry the term: the page's own HEAD text is restored"
                else:
                    refused.append((page, 'the committed text carries the term too: a served artifact is never edited')); continue
            if key_of(rec) in have:
                refused.append((page, 'already set aside for %s (so this is not a change)' % cause)); continue
            new.append(rec); continue
        refused.append((page, 'not a page this tool can set aside'))
    if refused:
        for p, why in refused:
            print('set-aside: REFUSED %s: %s' % (ref(p), why))
        print('set-aside: nothing set aside (%d refusal(s)); the red stops as it would today' % len(refused))
        return 3
    if not new:
        print('set-aside: nothing to set aside (%d page(s) covered by an entity line)' % len(covered))
        return 3
    # THE ORDER IS THE SAFETY (SAFIX1): the line is written FIRST, marked pending, because a line alone
    # only serves LESS -- a run killed below leaves the tree as found or more withheld, and a pending
    # line never auto-releases.
    for rec in new:
        if rec['mode'] in ('page-hold', 'hold', 'page-head'):
            rec['pending'] = 1
    save(rows + new)
    stuck = []
    for rec in new:
        try:
            if rec['mode'] in ('page-hold', 'hold'):
                if rec.get('page'):
                    # a held row emits no page: the page this build left must go with it
                    src_page = os.path.join(ROOT, rec['page'])
                    if os.path.exists(src_page):
                        dst = os.path.join(HELD_PAGES, rec['page'])
                        if os.path.exists(dst):
                            raise Refusal('a page is already held at that address')
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        os.replace(src_page, dst)
                        rec['held_at'] = os.path.relpath(dst, WORKSHOP)
                # fault 2, rps ONLY (other types keep the live behaviour, the line alone): the row
                # leaves the SHARD too, into the kept sidecar beside the held page
                if rec['mode'] == 'hold' and rec['type'] == 'rps' and rec.get('shard') and rec.get('page'):
                    keep = os.path.join(HELD_PAGES, rec['page'] + '.rp-row.json')
                    try:
                        rel, _info = excise_row(rec['shard'], rec['id'], keep)
                    except (Refusal, OSError):
                        # the row could not leave the shard: the page goes back, the TREE is as found
                        if rec.get('held_at'):
                            bk = os.path.join(WORKSHOP, rec['held_at'])
                            bd = os.path.join(ROOT, rec['page'])
                            if os.path.exists(bk) and not os.path.exists(bd):
                                os.replace(bk, bd)
                                rec.pop('held_at', None)
                        raise
                    rec['row_kept'] = rel
            elif rec['mode'] == 'page-head':
                head = git_head_text(rec['page'])
                open(os.path.join(ROOT, rec['page']), 'w', encoding='utf-8').write(head)
            rec.pop('pending', None)
        except Refusal as e:          # a Refusal's own words are term-free by construction
            rec['stuck'] = str(e); stuck.append(rec)
        except OSError as e:          # an OSError's TEXT names the path: class and errno only
            rec['stuck'] = '%s errno=%s' % (type(e).__name__, e.errno); stuck.append(rec)
    save(rows + new)
    for rec in new:
        print('set-aside: %s %s (%s%s) for ledger %s class=%s: %s' % (
            rec['mode'], ref_of(rec), rec['type'] or 'page', ' id=' + fpr(rec['id']) if rec['id'] else '',
            rec['cause'], rec['cls'], rec.get('why') or '%d field(s) masked' % len(rec.get('mask') or [])))
    if stuck:
        for rec in stuck:
            print('set-aside: INCOMPLETE %s %s: %s — the line stands and is pending: it never releases '
                  'itself; a hand finishes or undoes it' % (rec['mode'], ref_of(rec), rec['stuck']))
        print('set-aside: %d of %d line(s) could not be completed; the red stops' % (len(stuck), len(new)))
        return 3
    print('set-aside: set aside %d; covered by them: %d; file: %s' % (len(new), len(covered), SET_ASIDE))
    return 0


def git_head_text(page):
    try:
        r = subprocess.run(['git', '-C', ROOT, 'show', 'HEAD:' + page], capture_output=True, text=True)
    except OSError:
        return None
    return r.stdout if r.returncode == 0 else None


# --------------------------------------------------------------------------- release / drop / list / report
def cause_gone(r):
    """True when the reason this line exists is gone: the ledger row retired, or the term no longer in the row/page."""
    if r.get('pending') or r.get('stuck'):   # a half hold is never released by machine
        return False, 'the line is pending: the hold did not complete'
    L = read_ledger()
    m = re.match(r'(.*):row(\d+)$', r.get('cause') or '')
    if not m:
        return True, 'cause unresolved'
    led = term_for(L, int(m.group(2)), None)
    if not led:
        return True, 'the ledger row is retired'
    rx = term_re(led[0])
    if r.get('mode') in ('hold', 'mask'):
        if r.get('row_kept'):
            # SAFIX1: a held rp row is no longer IN the shards -- this tool took it out. Reading the
            # shards here would say 'the cause is gone', and standing-check.sh releases at every
            # heartbeat (line 96), so the hold would undo itself within the minute and serve the term
            # again. The cause is read from the KEPT row instead.
            k = os.path.join(WORKSHOP, r['row_kept'])
            if not os.path.exists(k):
                return False, 'the kept row is gone: this tool cannot put the row back'
            try:
                row = json.load(open(k, encoding='utf-8'))['row']
            except (OSError, ValueError, KeyError):
                return False, 'the kept row is unreadable'
            if not any(rx.search(v) for _, v in walk_strings(row)):
                return True, 'the term is no longer in the kept row'
            return False, 'the term still stands in the kept row'
        _, row = find_row(r['type'], r['id'])
        if row is None:
            return True, 'the row is gone from the shards'
        if not any(rx.search(v) for _, v in walk_strings(row)):
            return True, 'the term is no longer in the shard row'
        return False, 'the term still stands in the shard row'
    if r.get('mode') == 'page-hold':
        p = os.path.join(WORKSHOP, r.get('held_at') or '')
        if not os.path.exists(p):
            return True, 'the held page is gone'
        txt = open(p, encoding='utf-8', errors='replace').read()
        if not rx.search(txt):
            return True, 'the held page no longer carries the term'
        return False, 'the held page still carries the term'
    if r.get('mode') == 'page-head':
        full = os.path.join(ROOT, r['page'])
        if not os.path.exists(full):
            return True, 'the page is gone'
        head = git_head_text(r['page'])
        if head is None:
            return False, 'the page is no longer committed'
        if open(full, encoding='utf-8', errors='replace').read() != head:
            cur = open(full, encoding='utf-8', errors='replace').read()
            if not rx.search(cur):
                return True, 'the page was re-made without the term'
            return False, 'the page carries the term again'
        return False, 'the page is still pinned to its committed text'
    return False, 'unknown mode'


def release(argv):
    rows = load()
    n = 0
    # newest first: holds taken from ONE shard are undone in reverse order of their excision, the only
    # order that puts the shard back byte for byte
    for r in reversed(active(rows)):
        gone, why = cause_gone(r)
        if gone:
            if r.get('held_at') or r.get('row_kept'):
                # a held page and its row come back together, byte for byte, or neither does
                ok, rwhy = restore_line(r)
                if not ok:
                    print('set-aside: NOT RELEASED %s %s (%s): the cause is gone but %s — the line stands'
                          % (r['mode'], ref_of(r), r['cause'], rwhy))
                    continue
                why = '%s; %s' % (why, rwhy)
            r['released'] = now(); r['released_why'] = why; n += 1
            print('set-aside: RELEASED %s %s (%s): %s' % (r['mode'], ref_of(r), r['cause'], why))
    if n:
        save(rows)
    print('set-aside: released %d; still active %d' % (n, len(active(rows))))
    return 0


def drop(argv):
    rows = load(); n = 0; nref_ = 0
    for r in reversed(active(rows)):   # newest first, for the same reason release is
        if r['page'] in argv or key_of(r) in argv or (r.get('id') and r['id'] in argv):
            if r.get('held_at') or r.get('row_kept'):
                # fault 3: drop moved a held page back with NO destination check, overwriting whatever
                # the tree had regenerated there. It now takes release's guard, and restores the row.
                ok, rwhy = restore_line(r)
                if not ok:
                    nref_ += 1
                    print('set-aside: NOT DROPPED %s %s (%s): %s — the line stands and nothing moved'
                          % (r['mode'], ref_of(r), r['cause'], rwhy))
                    continue
            r['released'] = now(); r['released_why'] = 'dropped by hand (a ruling or an allow)'; n += 1
            print('set-aside: dropped %s %s (%s)' % (r['mode'], ref_of(r), r['cause']))
    if n:
        save(rows)
    elif nref_:
        print('set-aside: nothing dropped (%d refused); every line stands and nothing moved' % nref_); return 1
    else:
        print('set-aside: nothing matched'); return 1
    print('set-aside: dropped %d; still active %d' % (n, len(active(rows))))
    return 0


def listing(argv):
    rows = active(load())
    for r in rows:
        print('%s\t%s\t%s\t%s\t%s\t%s%s' % (r['at'], r['mode'], ref_of(r), r['type'] or 'page',
                                            r['cause'], ','.join(r.get('fields') or []),
                                            '\tPENDING' if r.get('pending') else ''))
    print('set-aside: %d active' % len(rows))
    return 0


def report(argv):
    rows = active(load())
    if not rows:
        print('privacy set-aside: none active'); return 0
    import collections
    c = collections.Counter(r['mode'] for r in rows)
    oldest = min(r['at'] for r in rows)
    print('GAP: privacy set-aside: %d active (%s) — the museum is not serving these in full until each cause clears; '
          'oldest %s; they release themselves when the term leaves the source (scripts/ops/set-aside.py release), '
          'an ALLOW is dropped by hand (set-aside.py drop); list: %s'
          % (len(rows), ', '.join('%s %d' % (k, v) for k, v in sorted(c.items())), oldest, SET_ASIDE))
    return 1


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'report'
    argv = sys.argv[2:]
    if cmd == 'plan':
        return plan(argv)
    if cmd == 'release':
        return release(argv)
    if cmd == 'drop':
        return drop(argv)
    if cmd == 'list':
        return listing(argv)
    if cmd == 'report':
        return report(argv)
    print(__doc__.split('\n\n')[1]); return 2


if __name__ == '__main__':
    sys.exit(main())
