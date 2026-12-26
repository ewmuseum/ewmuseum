#!/usr/bin/env python3
"""d1-search-sync.py -- keep the D1 full-text index `museum-search` in step with what the museum SERVES.

STAGED, NOT INSTALLED (lane SEARCHD1, 2026-11-29). The sibling of scripts/ops/ai-search-sync.py: same place in
the chain (launched DETACHED right after r2-sync, rc 0 or 5, so it never holds up the commit, the publish, the
push or the window), same eligibility, same takedown rules, same deletions-first order, same privacy test. It
writes to a D1 database over the D1 REST API instead of to the AI Search instance.

WHAT GOES IN -- the live sync's own rules, by importing ai-search-ingest.py (never copied; its takedown
libraries are IMPORTED, never grepped or printed):
  * every row of museum/data/documents.json whose page is in the bucket's served manifest (fail closed), and
    whose LOCAL bytes' sha256 equals the served sha256, so the text indexed is exactly the text served;
  * minus withdrawn pages (desk/withdrawn-pages.tsv, withdraw-0928/withdraw-plan.tsv);
  * minus every page a READY-and-not-APPLIED takedown wave touches;
  * minus any page on which the six takedown checks report a residual;
  * minus empty/short <main> text -- left OUT when the page was never indexed, and a BAD INPUT that keeps
    its row when it was (ruling U1(b)). Text = the ingest's own extract(): <main>, chrome/provenance/crumb/footer
    dropped; the indexed body is the ingest's own "# <title>\n\n<text>\n" shape, so the two indexes agree.
  A page "in flux" (local bytes differ from the served bytes) is left exactly as indexed -- never inserted
  from local bytes the bucket does not serve, and never removed on that ground (ruling U1).
  It can therefore never hold a page the AI Search sync would not send.

THE DATABASE (one row per PART of a page -- one part for 92.5% of them; --init writes this schema, once, at
cutover, though the cutover's load-001.sql already carries it):
  pages(id INTEGER PRIMARY KEY AUTOINCREMENT, page, part, title, wing, doc_class, body)
             with UNIQUE(page, part); a page longer than PART_BYTES is split by parts() below, because D1
             caps a statement at 100 KB and a row at 2 MB. Every DELETE that REMOVES a page is BY PAGE, so
             all of a page's parts always leave together; the only DELETE by (page, part) is the one that
             drops the surplus parts of a text that got shorter, after its new rows are in (ruling U1(a)).
  pages_fts  FTS5 over (title, body), content='pages', content_rowid='id', unicode61 remove_diacritics 2,
             kept by the three standard external-content triggers, so a plain DELETE/INSERT on `pages`
             maintains the index and snippet()/bm25() work in SQL.

ONE RUN
  0. Refuses (rc 0, nothing done) while another d1 sync holds the lock, or while <state>/SYNC-OFF exists.
  1. Reads the served manifest (fail closed: unreadable -> rc 1, nothing done).
  2. Plans, exactly as above.
  3. REMOVES first, all of them, unbudgeted, and ONLY on the two grounds rulings U1 and T2 allow:
     (A) a list the museum wrote -- a pending takedown, the residual rows of a takedown already made, a
     withdrawn page -- which always runs, first, uncapped, logged by fingerprint; and (B) an absence PROVED
     page by page (not in the served manifest, its directory there and readable, no file or link), which is
     capped. NOTHING ELSE REMOVES A PAGE: a page that reads empty, a served copy in flux, a changed text and
     a run that lost its own state all KEEP what the index holds (ruling U1, after a third independent read).
     A failed removal BLOCKS that page's insert, so stale text can never be recorded as current.
  4. INSERTS the new and changed texts (body md5 differs from progress.tsv), in batches, within --budget
     minutes; whatever is left is picked up by the next chain's run (the diff is recomputed from scratch).
     A CHANGED TEXT IS REPLACED, NEVER REMOVED AND RE-INSERTED (ruling U1(a)): the batch's part rows go in
     as an UPSERT on (page, part) -- 16 rows a request, D1's 100-parameter cap -- and the parts a shorter
     text no longer uses are deleted after those rows are in. So at every instant of every run the page has
     its rows: an interruption can leave later parts holding the old text, never a hole. Nothing is
     claimed in progress.tsv until every part row of the batch is in, so an interrupted run leaves a page
     unclaimed and the next run finds it by the database's own row set and makes it whole. A run interrupted
     BETWEEN a page's part-row requests is caught too, in two ways: a 'writing' claim is recorded with the
     page's part count BEFORE its rows are touched, so an interrupted page has a claim that is not 'indexed'
     and the next run treats it as unclaimed and rebuilds it; and once the 'indexed' claim has landed, a
     stored row count that disagrees with the recorded count rebuilds the page as well. Both go through the
     ordinary delete-first insert path.

TRANSPORT: the D1 REST API, POST /accounts/<id>/d1/database/<uuid>/query, with bound parameters (never SQL
built around page text), reusing the ingest's wrangler-login token helper. Chosen over `wrangler d1 execute`
because the texts carry quotes, backslashes and newlines: a bound parameter cannot be mis-escaped, a generated
.sql file can, and the REST call needs no node process per batch. The database uuid comes from the environment
(D1_SEARCH_DB) or <state>/db-id (one line); it is never logged.

State under WORKSHOP_ROOT/net/d1-search/ (never under museum/): progress.tsv (page, md5, status, parts,
time -- status is 'writing' from just before a page's rows are written until 'indexed' lands, or 'deleted';
older and seeded rows have no parts column and still parse; read_progress() explains),
sync-state.tsv (page -> served sha256 confirmed), marks.tsv (page -> md5, marker count, visible chars),
sync-last.txt, SYNC-FAILED, SYNC-OFF, sync.lock.
Usage: d1-search-sync.py [--init] [--label L] [--dry-run] [--budget MINUTES] [--batch N]
                         (proof only: --dry-run --manifest-file F --limit N; --local-db PATH to write a local
                          SQLite file instead of D1, for the staged worker's test)
rc 0 done/skipped, 1 failed (the chain ignores it).
Never prints a token, an account id, a database id, a page's text, a title or any takedown/privacy term.
"""
import collections, contextlib, datetime, fcntl, hashlib, importlib.util, io, json, os, re, sqlite3, sys, time

MUSEUM = os.environ.get('MUSEUM_ROOT') or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKSHOP = os.environ.get('WORKSHOP_ROOT') or os.path.join(os.path.dirname(MUSEUM), 'archive')
INGEST = os.path.join(WORKSHOP, 'tools/coordinator-2026-09-03/ai-search-ingest.py')
# the state dir. D1_SEARCH_NET exists for proof runs only (a proof must not touch the live state, and
# WORKSHOP_ROOT cannot be moved for it: the takedown libraries resolve their own paths from the real one).
NET = os.environ.get('D1_SEARCH_NET') or os.path.join(WORKSHOP, 'net/d1-search')
PROGRESS = os.path.join(NET, 'progress.tsv')
STATE = os.path.join(NET, 'sync-state.tsv')
MARKS = os.path.join(NET, 'marks.tsv')
LAST = os.path.join(NET, 'sync-last.txt')
FAILED = os.path.join(NET, 'SYNC-FAILED')
OFF = os.path.join(NET, 'SYNC-OFF')
LOCK = os.path.join(NET, 'sync.lock')

# D1's published limits that decide the shapes below (developers.cloudflare.com/d1/platform/limits/, read
# 2026-11-30): maximum SQL statement length 100,000 bytes -- and it is enforced on `d1 execute --file` too,
# which is what the documented "Statement too long" import error is; maximum string, BLOB or table row size
# 2,000,000 bytes; MAXIMUM BOUND PARAMETERS PER QUERY 100. So:
#   * a page's text is stored in PARTS of at most PART_BYTES, so no statement -- in the .sql load, where the
#     text is inline, or here, where it is bound -- can approach 100 KB, and no row can approach 2 MB however
#     long a page grows;
#   * an INSERT carries at most PARAM_CAP // 6 part rows, because each row binds six parameters.
PART_BYTES = 48000          # of UTF-8 body text; measured: 7,814 of 104,540 pages (7.5%) take several parts,
                            # 119,310 part rows in all, the longest page 25 parts, largest load statement
                            # 50,278 B of D1's 100,000
PARAM_CAP = 100             # D1's documented maximum bound parameters per query
MAX_DELETES = 200           # the delete ceiling; see the comment at the check in main(), --max-deletes
ROWS_PER_INSERT = PARAM_CAP // 6

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS pages (id INTEGER PRIMARY KEY AUTOINCREMENT, page TEXT NOT NULL,"
    " part INTEGER NOT NULL DEFAULT 0,"
    " title TEXT NOT NULL DEFAULT '', wing TEXT NOT NULL DEFAULT '', doc_class TEXT NOT NULL DEFAULT '',"
    " body TEXT NOT NULL DEFAULT '')",
    "CREATE UNIQUE INDEX IF NOT EXISTS pages_page_part ON pages(page, part)",
    "CREATE INDEX IF NOT EXISTS pages_wing ON pages(wing)",
    "CREATE INDEX IF NOT EXISTS pages_class ON pages(doc_class)",
    "CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(title, body, content='pages',"
    " content_rowid='id', tokenize='unicode61 remove_diacritics 2')",
    "CREATE TRIGGER IF NOT EXISTS pages_ai AFTER INSERT ON pages BEGIN"
    " INSERT INTO pages_fts(rowid, title, body) VALUES (new.id, new.title, new.body); END",
    "CREATE TRIGGER IF NOT EXISTS pages_ad AFTER DELETE ON pages BEGIN"
    " INSERT INTO pages_fts(pages_fts, rowid, title, body) VALUES ('delete', old.id, old.title, old.body); END",
    "CREATE TRIGGER IF NOT EXISTS pages_au AFTER UPDATE ON pages BEGIN"
    " INSERT INTO pages_fts(pages_fts, rowid, title, body) VALUES ('delete', old.id, old.title, old.body);"
    " INSERT INTO pages_fts(rowid, title, body) VALUES (new.id, new.title, new.body); END",
]

def now(): return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
# ---------------------------------------------------------------- ONE scrubber, ONE log (ruling S5)
# Every line this file or the ingest writes to a log passes through scrub() below, the FAILED line
# and the traceback included -- the second staging logged str(e)[:200] raw, and an exception message
# can carry a path, an answer, a database uuid or a token it was handed. The PATTERNS are not here:
# they live in logscrub.py, one copy on the box, beside this file or beside the ingest it imports.
SCRUBBERS = [os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logscrub.py'),
             os.path.join(WORKSHOP, 'tools/coordinator-2026-09-03/logscrub.py')]
def _scrub_module():
    for p in SCRUBBERS:
        try:
            if not os.path.isfile(p): continue
            sp = importlib.util.spec_from_file_location('logscrub', p)
            m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
            if hasattr(m, 'scrub'): return m
        except Exception:
            continue
    return None
_SCRUB = []
def scrub(s):
    """The one scrubber. If logscrub.py cannot be loaded, a message is WITHHELD rather than printed
    unscrubbed: a missing scrubber must cost diagnosis, never a credential."""
    if not _SCRUB:
        m = _scrub_module()
        _SCRUB.append(m.scrub if m is not None else
                      (lambda t: '(withheld: logscrub.py could not be loaded, so this message '
                                 'was not scrubbed and is not printed)'))
    return _SCRUB[0](s)
def log(*a): print(now(), scrub(' '.join(str(x) for x in a)), flush=True)

# ---------------------------------------------------------------- THE FUNNEL (ruling T6)
# log() is not the only way bytes reach this run's log: the chain launches the sync with 2>&1, so a
# library that writes to stderr, a warning, or anything printed by code this file imports lands in
# the same file unscrubbed. The third reader showed it with a stub takedown library (its case B6).
# So BOTH standard streams are wrapped, once, here: every line written through either is scrubbed
# before it leaves the process, whoever wrote it and whatever module it came from.
class _ScrubStream:
    """A line-buffered wrapper that scrubs. It owns no state beyond the unfinished line, and it
    never raises into its caller: a stream that throws would take the run down with it."""
    def __init__(self, raw):
        self._raw = raw; self._buf = ''
    def write(self, s):
        try:
            if not isinstance(s, str): s = str(s)
            self._buf += s
            while '\n' in self._buf:
                line, self._buf = self._buf.split('\n', 1)
                self._raw.write(scrub(line) + '\n')
            if len(self._buf) > 4 * MAX_UNFLUSHED:          # a writer that never sends a newline
                self._raw.write(scrub(self._buf) + '\n'); self._buf = ''
            return len(s)
        except Exception:
            return 0
    def flush(self):
        try:
            if self._buf:
                self._raw.write(scrub(self._buf) + '\n'); self._buf = ''
            self._raw.flush()
        except Exception: pass
    def isatty(self): return False
    @property
    def encoding(self): return getattr(self._raw, 'encoding', 'utf-8')
    def fileno(self): return self._raw.fileno()
    def writable(self): return True
MAX_UNFLUSHED = 2000
def funnel_streams():
    """Called once, at the top of the run. Idempotent: a second call does nothing."""
    if not isinstance(sys.stdout, _ScrubStream): sys.stdout = _ScrubStream(sys.stdout)
    if not isinstance(sys.stderr, _ScrubStream): sys.stderr = _ScrubStream(sys.stderr)
# every input this run could not use: (what it was, which step, the exception class). The run ends
# non-zero while this list is not empty, AFTER all the work that could be done is done.
BAD_INPUTS = []
# the records this run could not even identify: no usable page string, so nothing can be kept on
# their behalf. They are BAD INPUTS and nothing more (ruling T3, 2026-12-10): the whole-run delete
# refusal that ruling S1 asked for is GONE, because with the absence proof of ruling T2 an
# unidentifiable record can no longer cost any page its row -- and that refusal held back the
# deliberate removals (a takedown, a withdrawal, a withholding text change) that must never be held.
UNREADABLE = []
def fp(x):      # a fingerprint, so a record that may be a flagged item is named without being printed
    return hashlib.sha1(repr(x).encode('utf-8', 'replace')).hexdigest()[:12]
def bad_input(f, page, step, kind):
    """Record one input this run could not use. THE LOG GETS THE FINGERPRINT, NEVER THE PAGE
    (VERIFYD1's order fault: the old code decided by a flag that was set before the takedown check,
    so a flagged page could be named by its served path). The page path itself goes only into
    <state>/bad-inputs-<label>.tsv, a workshop state file beside progress.tsv that is never printed;
    the log names that file once, in the summary."""
    BAD_INPUTS.append({'fp': f, 'page': page, 'step': step, 'kind': kind})
    log(f'bad-input skipped at {step}: fp {f} {kind}')
_SAID = []
def say_bad_inputs(label):
    """Every input this run could not use, named once, after the work that could be done is done.
    Fingerprints, steps and classes in the log; the paths in the rows file only. Called on every
    exit path a plan reaches (a finished run, a dry run, a run that refused its deletes)."""
    if not BAD_INPUTS or _SAID: return
    _SAID.append(1)
    rows = os.path.join(NET, f'bad-inputs-{label or "nolabel"}.tsv')
    try:
        with open(rows, 'a') as o:
            for b in BAD_INPUTS:
                o.write('\t'.join([now(), b['fp'], b['page'] or '-', b['step'], b['kind']]) + '\n')
        where = rows
    except Exception as e:
        where = f'(the row file could not be written: {type(e).__name__})'
    log(f'bad inputs: {len(BAD_INPUTS)}; '
        f'{dict(collections.Counter(b["step"] for b in BAD_INPUTS))}; '
        f'{dict(collections.Counter(b["kind"] for b in BAD_INPUTS))}; rows in {where}')
    for b in BAD_INPUTS[:50]: log('  bad input: fp', b['fp'], b['step'], b['kind'])
    if len(BAD_INPUTS) > 50: log(f'  ... and {len(BAD_INPUTS) - 50} more')
def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default

# ---------------------------------------------------------------- the live sync's own machinery
def load_ingest():
    if not os.path.isfile(INGEST): raise SystemExit(f'ingest module missing: {INGEST}')
    spec = importlib.util.spec_from_file_location('ais_ingest', INGEST); mod = importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(io.StringIO()): spec.loader.exec_module(mod)
    if os.path.realpath(mod.M) != os.path.realpath(MUSEUM):
        raise SystemExit('the ingest module points at a different museum root; refusing')
    # ruling S5: the ingest's own log lines go through THIS file's log, so there is one funnel and
    # one scrubber for both halves of the tool, and the ingest's lines carry the run's stamps.
    try: mod.log = log
    except Exception: pass
    return mod

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()

# ---------------------------------------------------------------- state files (append-only, latest row wins)
# RULING U1(c): a state file this run could not READ is not an empty state file. The names land
# here, main() says so in fixed words, nothing is removed on that ground, and the run ends non-zero.
STATE_LOST = []
def read_tsv(path, cols):
    out = {}
    try:
        if os.path.exists(path):
            with open(path) as fh:
                for line in fh:
                    c = line.rstrip('\n').split('\t')
                    if len(c) >= cols: out[c[0]] = c[1:]
    except OSError:
        if os.path.basename(path) not in STATE_LOST: STATE_LOST.append(os.path.basename(path))
    return out
def append_tsv(path, rows):
    if not rows: return
    with open(path, 'a') as o:
        for r in rows: o.write('\t'.join(list(r) + [now()]) + '\n')
def read_progress():
    """progress.tsv rows are (page, md5, status, ...) and the file is append-only, so OLD rows -- including
    the cutover's 104,540 seed rows, whose 4th column is a timestamp -- still parse exactly as before. Rows
    this version writes carry the PART COUNT in the 4th column (the timestamp append_tsv adds moves to the
    5th), which is how a partly-written page is found: an int here that disagrees with the database's own row
    count for that page means the page is incomplete and must be rebuilt. A non-numeric 4th column (every
    seeded and every pre-c272 row) reads as None = unknown, and an unknown count never triggers a rebuild."""
    out = {}
    for p, v in read_tsv(PROGRESS, 3).items():
        n = v[2] if len(v) > 2 else ''
        out[p] = {'md5': v[0], 'status': v[1], 'parts': int(n) if n.isdigit() else None}
    return out
def write_progress(rows):     # (page, md5, status, part-count-as-string)
    append_tsv(PROGRESS, rows)

# the hook c272 privacy test, unchanged in substance: a page whose new text WITHHOLDS something the indexed
# text showed must leave the index BEFORE the new text goes in; it may never sit there with the old text.
MARKER = re.compile(r'\[[^\[\]\n]{0,160}(?:withheld|redacted)[^\[\]\n]{0,160}\]', re.I)
def text_marks(body):
    t = body.decode('utf-8', 'replace') if isinstance(body, (bytes, bytearray)) else (body or '')
    return len(MARKER.findall(t)), len(re.sub(r'\s+', '', MARKER.sub('', t)))
def read_marks():
    m = {}
    for p, v in read_tsv(MARKS, 4).items():
        if v[1].isdigit() and v[2].isdigit(): m[p] = {'md5': v[0], 'markers': int(v[1]), 'visible': int(v[2])}
    return m
#   RULING U1 (2026-12-10 08:28) RETIRED no_withholding(). It compared the withheld-marker count of
#   the new text with the count this sync itself recorded for the old one, and a change that LOOKED
#   like a withholding then became an uncapped removal. That is an inference from the text, which
#   ruling U1 forbids as a ground for removing a page, and there is no per-page landing record on
#   this box to put in its place (see the note at DELIBERATE above). marks.tsv is still written --
#   it is a record of what was indexed, and the desk may want it -- but nothing removes a page on
#   its evidence any more. A changed text is REPLACED in place by send() below, which never leaves
#   the page absent at any instant.

# ---------------------------------------------------------------- the two back ends
class D1:
    """The D1 REST API. One request carries one statement and its bound parameters."""
    def __init__(self, ing):
        self.ing = ing
        self.db = (os.environ.get('D1_SEARCH_DB') or '').strip()
        if not self.db:
            f = os.path.join(NET, 'db-id')
            if os.path.isfile(f): self.db = open(f).read().strip()
        if not re.fullmatch(r'[0-9a-f-]{36}', self.db or ''):
            raise SystemExit('no D1 database id (D1_SEARCH_DB or <state>/db-id); refusing')  # never logged
    def run(self, sql, params=()):
        path = f'/accounts/{self.ing.acct()}/d1/database/{self.db}/query'
        for a in range(6):
            s, j = self.ing.req('POST', path, {'sql': sql, 'params': [p for p in params]}, timeout=300)
            if s < 300 and j.get('success'):
                return j.get('result') or []
            if s in (429, 500, 502, 503, 504, 408, 520, 522, 524): time.sleep(min(120, 5 * (2 ** a))); continue
            if s == 401 and a < 3: time.sleep(15); continue
            # lane D1SYNC1 after VERIFYD1 T2: this message is logged by the FAILED line and the
            # traceback, so it carries the status and Cloudflare's numeric error codes and NO part
            # of the answer body (errs() would bring 160 characters of message text with it).
            raise RuntimeError(f'D1 HTTP {s} code(s) {self.ing.codes(j) if hasattr(self.ing, "codes") else ""}')
        raise RuntimeError('D1 retries exhausted')
    def pages(self):
        """{page: how many part rows it holds} -- the set of PAGES the database holds, and for each the
        number of rows under it, so a page left PARTLY written by an interrupted run is found by its count."""
        out = {}
        last = ''
        while True:
            r = self.run('SELECT page, count(*) AS n FROM pages WHERE page > ? GROUP BY page '
                         'ORDER BY page LIMIT 5000', (last,))
            rows = (r[0].get('results') or []) if r else []
            if not rows: break
            for x in rows: out[x['page']] = int(x['n'])
            last = rows[-1]['page']
        return out

class LocalDB:
    """--local-db: the same statements against a local SQLite file (the staged worker's test fixture)."""
    def __init__(self, path):
        self.c = sqlite3.connect(path)
    def run(self, sql, params=()):
        cur = self.c.execute(sql, tuple(params)); rows = cur.fetchall()
        cols = [d[0] for d in cur.description] if cur.description else []
        self.c.commit()
        return [{'results': [dict(zip(cols, r)) for r in rows]}]
    def pages(self):
        try: return {r['page']: int(r['n']) for r in
                     (self.run('SELECT page, count(*) AS n FROM pages GROUP BY page')[0]['results'])}
        except sqlite3.OperationalError: return {}

# ------------------------------------------- WHAT A REMOVAL RESTS ON (rulings T1-T3, U1, U5, 12-10)
# Three independent reads failed this step, each on another string shape the guards missed, because
# the step decided "this indexed page is gone" by COMPARING STRINGS between the index's record and
# the documents list. The fourth staging changed what a removal may rest on instead of adding a
# fourth guard; the fifth narrows kind (A) to what ruling U1 says it is, and nothing else:
#   (A) A DELIBERATE removal RESTS ON A LIST THE MUSEUM WROTE: a pending takedown, the residual rows
#       of a takedown already made (ruling U1: the same list), and a withdrawn page. These ALWAYS
#       run, first, on every run that reaches the index, whatever else this run refuses, and they
#       are never held by the absence cap. A run that cannot perform one ends non-zero.
#       NOTHING INFERRED FROM READING A PAGE OR FROM THIS RUN'S OWN STATE IS DELIBERATE (ruling U1,
#       the third reader's G1: the fourth staging put 'empty-main', 'in-flux-changed' and every
#       'text-changed' in here, and so emptied a whole fixture index past its cap, rc 0). A page
#       that reads empty is a BAD INPUT and keeps its row; a page in flux keeps its row; a changed
#       text is REPLACED, never removed (see send() below).
#       THE OLD TEXT OF A WITHHOLDING CHANGE is the one text change ruling U1 would allow in here,
#       and only when THE LANDING'S OWN RECORD says a withholding was added or changed on that page.
#       SAID PLAINLY, AS THE RULING ASKS: THERE IS NO SUCH PER-PAGE RECORD ON THIS BOX. What exists
#       is (i) the museum's privacy records -- a wave's redactions.tsv and privacy/redaction-ledger
#       .tsv -- which are privacy files these tools may not read or print at all, and (ii)
#       net/d1-search/marks.tsv, which is THIS SYNC'S OWN state (withheld-marker counts it wrote
#       itself), not the landing's record, and reading a withholding out of it is exactly the
#       inference from the text that ruling U1 forbids. So NO text change is treated as deliberate
#       here, and the replace path below is what protects the old text: it is overwritten in place.
#   (B) An ABSENCE removal says the page is GONE, and it must be PROVED page by page, on the path
#       the INDEX holds, by all three of: the served manifest of the last publish does not list it;
#       the directory that would hold it was readable when tested (ruling U5: a MISSING directory
#       counts only when the served root is there, readable and not empty, and the page's own wing
#       directory exists); and no file or link is there. Short of all three the page is KEPT and
#       counted under a named reason -- never a removal, and never a refusal of the run. Only kind
#       (B) is capped.
# THE NAMES COME FROM logscrub.py (ruling U2): one closed list, in one place, which the scrubber is
# given as well, so no reason this run prints can be eaten by the token rule and no name can be
# added here and forgotten there.
_LS = _scrub_module()
DELIBERATE = tuple(getattr(_LS, 'DELIBERATE', ()))
GONE = getattr(_LS, 'GONE', '')
NAMES_MISSING = ('logscrub.py could not be loaded from either of its two places, so this run has '
                 'neither the one scrubber nor the one closed list of reason names; nothing done')
def canonical(p):
    """Is this page value a served path this planner can act on? A served path starts with '/', has
    no '..' segment, no padding and no trailing slash, and lands under the museum root."""
    if not isinstance(p, str) or not p or p != p.strip() or not p.startswith('/'): return False
    if p.endswith('/') or '//' in p: return False
    if any(seg in ('.', '..') for seg in p.split('/')): return False
    full = os.path.normpath(os.path.join(MUSEUM, p.lstrip('/')))
    return full == os.path.join(MUSEUM, p.lstrip('/')) and full.startswith(MUSEUM + os.sep)
def served_root_ok():
    """Ruling U5: is the served tree actually THERE? An unmounted or empty museum root is not
    evidence that 105,000 pages were removed. Readable, a directory, and not empty."""
    try:
        if not os.path.isdir(MUSEUM) or not os.access(MUSEUM, os.R_OK | os.X_OK): return False
        with os.scandir(MUSEUM) as it:
            for _ in it: return True
        return False
    except OSError:
        return False
def absence_proof(p, served):
    """Rulings T2 and U5. None when all three proofs hold and the page may leave the index;
    otherwise the NAME OF THE PROOF THAT FAILED, which is why the page is kept. Nothing raises.

    RULING U5 (the third reader's unmounted-tree note, ruled closed rather than left weaker than T2
    says): the fourth staging walked up to the NEAREST EXISTING ancestor and tested that, so an
    emptied wing -- or a tree that was not mounted at all -- passed both the file test and the
    parent test, and two of the three proofs were hollow in exactly the state where they matter
    most. A MISSING directory now counts toward the proof only when the served root exists, is
    readable and is not empty AND the page's own wing directory exists; otherwise the page is kept
    under a named reason. A whole wing that really was removed is therefore kept until its own
    directory is back and the pages under it are gone one by one, or until the removal is asked for
    by name (--max-deletes). That costs a few stale rows; the other way costs a wing."""
    try:
        if not canonical(p): return 'index-page-not-canonical'
        if p.lstrip('/') in served: return 'still-in-served-manifest'
        rel = p.lstrip('/')
        f = os.path.join(MUSEUM, rel)
        d = os.path.dirname(f)
        if not os.path.isdir(d):
            if not served_root_ok(): return 'served-root-not-readable'
            wing = os.path.join(MUSEUM, rel.split('/')[0])
            if not os.path.isdir(wing): return 'wing-directory-missing'
        elif not os.access(d, os.R_OK | os.X_OK):
            # a wing directory that cannot be read is proof of nothing (the third reader's A10:
            # mode 0 for an instant deleted two live pages)
            return 'parent-unreadable'
        if os.path.lexists(f): return 'file-or-link-present'       # a dangling link counts as present
        return None
    except OSError:
        return 'stat-error'
    except Exception:
        return 'unprovable'

# ---------------------------------------------------------------- the plan (the live sync's, page-keyed)
def plan(ing, served, indexed, st):
    docs = json.load(open(os.path.join(MUSEUM, 'data/documents.json')))['documents']
    if arg('--limit'): docs = docs[:int(arg('--limit'))]                 # proof runs only
    # RULING U5: AN EMPTY LIST IS A BAD INPUT, NOT A QUIET DAY. Both lists this run works from are
    # tested, in fixed words, because either one coming back empty while the served tree is full of
    # pages means something upstream broke, not that the museum was emptied. Nothing is removed on
    # that ground -- the absence proof keeps every page whose file is still there -- but the run
    # ends non-zero and the health check reads ACT (the third reader's note on reader 2's M3,
    # where an empty documents list passed quietly with rc 0).
    if not docs and served_root_ok():
        bad_input(fp('documents.json'), None, 'plan',
                  'the documents list is empty while the served tree is there')
    if not served and served_root_ok():
        bad_input(fp('served-manifest'), None, 'plan',
                  'the served manifest lists no object while the served tree is there')
    wd = ing.withdrawn_pages(); waves, tk = ing.pending_takedown_pages()
    want, pull, keep = {}, {}, set(); skip = collections.Counter()
    for r in docs:
        # NEVER DIE WHOLE ON ONE BAD INPUT (lane D1SYNC1, 2026-12-09). One unreadable file, one record
        # with a field the plan does not expect, one text the extractor throws on: it is SKIPPED,
        # COUNTED and NAMED here, the rest of the museum is still indexed, and the run ends non-zero
        # (BAD_INPUTS below) once all the work that could be done is done. A page that only reaches
        # this handler AFTER the withdrawn/pending-takedown filters is named by its own served path;
        # one that falls over before them is named by a fingerprint alone, because the thing it may be
        # is a flagged item.
        p = None; served_ok = False
        try:
            p = r['page']
            if not canonical(p):
                # RULING T2/F1: a page value that is empty, padded, slash-ended, absolute, climbing
                # out of the tree or missing its leading slash is a RECORD THIS PLANNER CANNOT READ.
                # It is a bad input, named by fingerprint. It cannot delete anything either way,
                # because what a delete rests on is now the served tree and the served manifest, not
                # this string (the third reader's A1-A7).
                UNREADABLE.append(fp(r))
                bad_input(fp(r), None, 'plan', 'page value is not a canonical served path')
                continue
            sha = served.get(p.lstrip('/'))
            if sha is None: continue                                      # not served: pulled below if indexed
            served_ok = True          # the page IS served: whatever happens now, it must not be deleted
            if p in wd: pull[p] = 'withdrawn'; continue
            if p in tk: pull[p] = 'pending-takedown-wave'; continue
            f = MUSEUM + p
            if not os.path.isfile(f):
                # The manifest of the last publish SERVES this page and its local file is not there:
                # a publish in flight, a mount that blinked, a mode that changed. That is not a
                # finding to act on, so the page stays exactly as the index holds it (ruling T2; the
                # third reader's A10 and A11b, where this cost two and one indexed pages their rows).
                keep.add(p); skip['served-no-local-file'] += 1; continue
            if sha256_file(f) != sha:
                # RULING U1: the local bytes differ from the bytes the bucket serves. That is a
                # finding about THIS RUN'S OWN STATE (a landing building, a publish in flight), not
                # a list the museum wrote, so it can never remove a row. Either way the page keeps
                # what the index holds, and no new text goes in: what is local is not what is
                # served. The fourth staging removed the row instead, and a lost sync-state.tsv
                # therefore emptied a whole fixture index (the third reader's K3).
                keep.add(p)
                skip['in-flux-unchanged' if st.get(p, [''])[0] == sha else 'in-flux-changed'] += 1
                continue
            raw = open(f, encoding='utf-8', errors='replace').read()
            if ing.takedown_hit(raw, r.get('wing')): pull[p] = 'takedown-residual'; continue
            title, text = ing.extract(raw)
            if not text or len(text) < 20:
                # RULING U1(b): A PAGE THAT READS EMPTY WHILE ITS SERVED FILE EXISTS IS A BAD INPUT.
                # An extractor or template change can make every page in the museum read empty at
                # once -- on the third reader's K2 that deleted five of five indexed pages past a
                # cap of 2, rc 0, and the health check read ok over an empty index. So:
                #   * a page that IS indexed keeps its row, is counted under a named reason, is
                #     named by fingerprint, and the run ends non-zero;
                #   * a page that was never indexed is simply left out, as it always was, and that
                #     is not a fault (the live museum's own runs: no eligible page reads empty).
                if p in indexed:
                    keep.add(p); skip['main-text-empty'] += 1
                    bad_input(fp(p), p, 'plan', 'main text empty while the served file exists')
                else:
                    skip['empty-main-never-indexed'] += 1
                continue
            body = shaped(title, text)                  # the ingest's indexed shape, control bytes dropped
            md5 = hashlib.md5(body.encode()).hexdigest()
            mk = text_marks(body)
            want[p] = {'page': p, 'title': CTRL.sub('', title or ''), 'wing': r.get('wing') or '', 'doc_class': r.get('doc_class') or '',
                       'body': body if indexed.get(p, {}).get('md5') != md5 else None, 'md5': md5, 'sha': sha, 'mk': mk}
        except Exception as e:
            # A PLANNING ERROR IS NEVER A DELETE -- the house rule, ruling S1, and the one thing the
            # two independent reads both failed this lane on.
            #   * The page is a usable string: it stays exactly as the index holds it, by joining
            #     `keep`, which the delete pass skips. Whether the served check had passed or not:
            #     if this run could not finish judging the page, it has no finding to act on.
            #   * The page is NOT usable -- no 'page' key, a list, a dict, anything the planner
            #     cannot read -- then this record cannot say WHICH indexed page it stands for, so
            #     nothing can be kept on its behalf and no delete this run computes can be trusted.
            #     It is counted in UNREADABLE and main() then refuses the run's deletes WHOLE.
            #     (The second staging only kept the string case; a record with 'path' for 'page'
            #     still cost its page its search row -- VERIFYD1SYNC2 cases M1 and M1b.)
            if isinstance(p, str):
                want.pop(p, None)              # an unhashable 'page' must not throw in here
                pull.pop(p, None)
                keep.add(p)
            else:
                UNREADABLE.append(fp(r))
            bad_input(fp(p if isinstance(p, str) else r), p if isinstance(p, str) else None,
                      'plan', type(e).__name__)
    log(f'plan: documents {len(docs)}; eligible {len(want)}; pull {dict(collections.Counter(pull.values()))}; '
        f'{dict(skip)}; pending takedown waves {len(waves)}; unusable records {len(BAD_INPUTS)} '
        f'(of them unidentifiable {len(UNREADABLE)})')
    return want, pull, keep

CTRL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')

def shaped(title, text):
    """The one place the indexed bytes are decided: the ingest's own "# <title>\\n\\n<text>\\n" shape with the
    C0 control characters (NUL, form feed, the old terminal codes) dropped. 87 of the museum's 104,540
    eligible pages carry 353 of them, inherited from the archived HTML; they tokenize to nothing, and a NUL
    makes the cutover's SQL load file unparseable. make-load-sql.py calls this same function, so the loaded
    rows, the loaded index and this sync's md5s are byte-identical."""
    return CTRL.sub('', f'# {title}\n\n{text}\n')

def parts(body, limit=PART_BYTES):
    """The shaped body as the rows that carry it: [(part number, text), ...], each at most `limit` UTF-8 bytes.
    One row for 92.5% of pages (96,726 of 104,540), so for them nothing about the index or the ranking changes.

    Where a page must be split, the cut is taken at the LAST paragraph break inside the limit, else the last
    line break, else the last space, and only if none of those falls in the window's second half is the cut
    taken hard at the limit. MEASURED over the whole museum (SEARCHVERIFY2): 14,770 cuts -- 14,092 at a
    paragraph, 645 at a line, 29 at a space, and 4 HARD, all 4 between two word characters. So "no word is
    ever cut" would be false: 4 tokens in 4 pages are split in two and are found only as their halves. No
    text is lost; it is 4 boundaries of 14,770, in runs that carry no break for 24,000 bytes.
    A phrase that straddles a cut is the one thing lost (it is still found as its separate words, because the
    MATCH expression ORs the tokens); that is 7.5% of pages and one boundary every 48,000 bytes within them.
    The sync and the cutover load call THIS function, so the rows are identical whichever path wrote them."""
    b = body.encode('utf-8')
    if len(b) <= limit:
        return [(0, body)]
    out = []
    while b:
        if len(b) <= limit:
            out.append(b); break
        window = b[:limit]
        cut = window.rfind(b'\n\n')
        if cut < limit // 2: cut = window.rfind(b'\n')
        if cut < limit // 2: cut = window.rfind(b' ')
        if cut < limit // 2: cut = limit                        # one unbroken 48 KB run of text: cut it hard
        # never split a UTF-8 sequence: back off to a character boundary
        while cut > 0 and (b[cut] & 0xC0) == 0x80: cut -= 1
        out.append(b[:cut]); b = b[cut:]
    return [(i, chunk.decode('utf-8', 'replace')) for i, chunk in enumerate(out)]

def reread(ing, it):
    """plan() drops the text of a page whose md5 already matches the progress file (~3 GB of text in all);
    a page whose ROW is missing from the database still needs one. Re-extract it here, and refuse the row
    if the text has moved since the plan (the next run plans it again)."""
    if it['body'] is not None: return True
    f = MUSEUM + it['page']
    try: raw = open(f, encoding='utf-8', errors='replace').read()
    except OSError: return False
    if ing.takedown_hit(raw, it['wing']): return False
    title, text = ing.extract(raw)
    if not text or len(text) < 20: return False
    body = shaped(title, text)
    if hashlib.md5(body.encode()).hexdigest() != it['md5']: return False
    it['body'] = body
    return True

# ---------------------------------------------------------------- main
def main():
    dry = '--dry-run' in sys.argv
    budget = float(arg('--budget', '150')) * 60
    # capped at 50: the in-loop DELETE binds one parameter per page, and D1 allows 100 to a query
    batch = max(1, min(50, int(arg('--batch', '8'))))
    label = arg('--label', '')
    os.makedirs(NET, exist_ok=True)
    # RULING U2: the reason names and the scrubber are one file, in one place. Without it this run
    # can neither name what it did nor keep an id out of its own log, so it does nothing at all.
    if _LS is None or not getattr(_LS, 'WORDS', None) or not DELIBERATE or not GONE:
        # written straight to the log's file descriptor, past log(): without logscrub.py there is
        # no scrubber either, so scrub() would withhold this line -- and every character of it is a
        # constant in this file plus the clock, so nothing it says can be an id or a page.
        os.write(1, (now() + ' stopped: ' + NAMES_MISSING + '\n').encode())
        return 1
    if os.path.exists(OFF): log('SYNC-OFF present; nothing done'); return 0
    lk = open(LOCK, 'a')
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: log('another sync holds the lock; nothing done'); return 0
    t0 = time.time(); ing = load_ingest()
    db = LocalDB(arg('--local-db')) if arg('--local-db') else (None if dry and arg('--manifest-file') else D1(ing))
    if '--init' in sys.argv:
        if db is None: raise SystemExit('--init needs a database')
        for s in SCHEMA: db.run(s)
        log(f'schema written ({len(SCHEMA)} statements)')
    if arg('--manifest-file'):                                            # proof runs only: a saved manifest
        m = json.load(open(arg('--manifest-file'))); gen, served = m.get('generatedAt'), m['files']
    else:
        gen, served = ing.served_manifest()                               # fail closed inside (SystemExit)
    # THE START LINE CARRIES THIS RUN'S PID (ruling T4): the health check must be able to see who
    # holds net/d1-search/sync.lock WITHOUT taking that lock for even an instant, so it reads the pid
    # from here and tests it with kill -0. The third staging's check took the lock with flock -n,
    # and a sync launched in that instant refused.
    log(f'start label {label} pid {os.getpid()} dry {dry}; served manifest {gen} ({len(served)} objects)')
    prog = read_progress()
    indexed = {p: v for p, v in prog.items() if v.get('status') == 'indexed'}
    st0 = read_tsv(STATE, 2); marks = read_marks()
    want, pull, keep = plan(ing, served, indexed, st0)
    # the database's own row set decides too, so a row left behind by an interrupted run is still found.
    # live is {page: part rows it holds}; with no database to ask (a dry run from a saved manifest) the
    # recorded count stands in, so nothing is judged incomplete on no evidence.
    live = db.pages() if db is not None else {p: v.get('parts') for p, v in indexed.items()}
    def incomplete(p):
        """A page whose text is unchanged but whose rows are not all there: an insert interrupted between
        its sub-batches (D1 takes 16 part rows a request) leaves some parts in with nothing to show it. The
        page is in `live` and its md5 matches progress.tsv, so nothing above would ever look at it again.
        Both counts must be known: an unknown (seeded or pre-repair) row count never triggers a rebuild."""
        want_n = indexed.get(p, {}).get('parts')
        got_n = live.get(p)
        return want_n is not None and got_n is not None and got_n != want_n
    # RULING U1(c): LOST OR UNREADABLE RUN STATE. progress.tsv says what this run last indexed and
    # sync-state.tsv says which served bytes it confirmed. Without them the run cannot know what
    # changed -- it does not follow that anything was removed. It REPLACES what it can inside its
    # budget, removes nothing on that ground, says so in fixed words, and ends non-zero so the
    # health check reads ACT until a run with good state finishes. (On the third reader's K1 and K3
    # a lost file emptied the index instead: every page read 'text-changed' or 'in-flux-changed',
    # both of which were uncapped removals on the fourth staging.) An empty state dir with an empty
    # index is a first run, not a loss: the test is the index holding pages.
    if live:
        for nm, path in (('progress.tsv', PROGRESS), ('sync-state.tsv', STATE)):
            if not os.path.exists(path) and nm not in STATE_LOST: STATE_LOST.append(nm)
    if STATE_LOST:
        log(f'STATE LOST: this run could not read its own record of what it last indexed '
            f'({", ".join(STATE_LOST)}), so it cannot know what changed: it replaces what it can '
            f'inside its budget, removes NOTHING on that ground, and ends non-zero.')
    dels = {}; kept = collections.Counter(); swaps = set()
    for p in set(list(indexed) + list(live)):
        if p in keep: continue
        if p in pull: dels[p] = pull[p]                        # kind (A), deliberate: always runs
        elif p not in want:
            why = absence_proof(p, served)                     # kind (B), and it must be PROVED
            if why: kept[why] += 1; continue
            dels[p] = GONE
        elif want[p]['md5'] != indexed.get(p, {}).get('md5', ''):
            # RULING U1(a): A TEXT CHANGE IS A REPLACE, NEVER A REMOVAL THAT HOPES FOR A LATER
            # INSERT. It is not a list the museum wrote, so it is not a deliberate removal, and it
            # is not an absence either: the page is right there. send() below writes the new rows
            # over the old ones, so an interruption at any point leaves the OLD row in the index
            # and never a hole.
            swaps.add(p)
    if kept:
        log(f'kept, not deleted: {dict(kept)} (an indexed page leaves only on all three proofs: '
            f'not in the served manifest, its directory there and readable, no file or link there)')
    ins = [it for p, it in want.items()
           if indexed.get(p, {}).get('md5') != it['md5'] or p not in live or incomplete(p)]
    partial = sorted(p for p in want if p in live and indexed.get(p, {}).get('md5') == want[p]['md5']
                     and incomplete(p))
    # RULING T3: THE WHOLE-RUN REFUSAL IS GONE. The third staging emptied `dels` whenever one record
    # could not be identified -- which held every takedown, withdrawal and withholding delete too,
    # on every run, for as long as that one record stayed in documents.json (the third reader's
    # cases P2, P3 and P4b: a page under a pending takedown wave stayed answerable in site search,
    # and the OLD un-withheld text of a changed page stayed with it). With ruling T2's proof an
    # unidentified record cannot cost any page its row, so there is nothing left for that refusal to
    # protect. An unreadable record is a BAD INPUT: counted, named by fingerprint, non-zero exit.
    log(f'diff: delete {len(dels)} {dict(collections.Counter(dels.values()))}; replace {len(swaps)}; '
        f'insert {len(ins)} (new {sum(1 for i in ins if i["page"] not in live)}); '
        f'rebuild of partly-written page(s) {len(partial)}')
    # THE DELETE CEILING (lane D1SYNC1 after VERIFYD1 Q4, 2026-12-09). Deletions were unbudgeted and
    # uncapped: a truncated documents.json, an unreadable wave of files or a manifest that came back
    # short would empty site search page by page with nothing to stop it. The twelve most recent good
    # runs deleted 0, 0, 0, 0, 0, 1, 4, 5, 15 and 58 pages (net/d1-search/sync-last.txt), so 200 is
    # well above every routine run and is 0.19% of the 105k indexed pages. Above it the run deletes
    # NOTHING and inserts NOTHING -- the deletions-first order is the privacy guarantee (a changed
    # text that may withhold something must leave before the new text goes in), so a run that may not
    # delete may not insert either -- and it ends non-zero, which the health check reads as ACT.
    # A deliberate re-index (the c208 marker rename deleted about 15,000) passes --max-deletes N.
    #   RULING T1/T2 (2026-12-10): THE CAP IS ON KIND (B) ONLY. It exists because an absence is
    #   INFERRED -- from a manifest, a directory and a file test -- and a thousand inferred absences
    #   at once mean the museum changed under this run, not that a thousand pages went. A deliberate
    #   removal is not inferred: it is a list the museum wrote, and holding it back is the harm. So
    #   over the cap the absence removals are refused BY NAME, the deliberate ones still run, and the
    #   run ends non-zero so the health check reads ACT.
    # a cap that cannot be read is a STOP, never a silent 0: --max-deletes -5 used to clamp, and a
    # run with a typo'd ceiling then looked like a run with nothing to remove.
    cap = int(arg('--max-deletes', str(MAX_DELETES)))
    if cap < 0: raise SystemExit(f'--max-deletes must not be negative (got {cap}); nothing done')
    over_cap = 0
    absent = {p: r for p, r in dels.items() if r == GONE}
    if len(absent) > cap:
        over_cap = len(absent)
        for p in absent: dels.pop(p, None)
        log(f'DELETES REFUSED: {over_cap} page(s) would leave the index as {GONE}, over the cap of '
            f'{cap}; not one of them is deleted and none is claimed. The deliberate removals of this '
            f'run still go: {dict(collections.Counter(dels.values()))}. Re-run with --max-deletes N '
            f'when the loss is meant.')
    if dry and (over_cap or STATE_LOST):
        say_bad_inputs(label); log('dry run; nothing written'); return 1
    if dry:
        say_bad_inputs(label); log('dry run; nothing written'); return 0
    # confirmations first (only the rows that changed)
    append_tsv(STATE, [(it['page'], it['sha']) for p, it in want.items()
                       if p in indexed and indexed[p]['md5'] == it['md5'] and st0.get(p, [''])[0] != it['sha']])
    append_tsv(MARKS, [(p, it['md5'], str(it['mk'][0]), str(it['mk'][1])) for p, it in want.items()
                       if p in indexed and indexed[p]['md5'] == it['md5'] and marks.get(p, {}).get('md5') != it['md5']])
    # 3. deletions, all of them, before any insert -- and the DELIBERATE ones before the inferred
    #    ones (ruling T1), so that a budget, a failure or an interruption can never cost a takedown
    #    its place in the queue. Each deliberate removal is named by fingerprint, never by path.
    bad = 0; blocked = set(); gone = 0
    keys = sorted(dels, key=lambda p: (dels[p] == GONE, p))
    deliberate = [p for p in keys if dels[p] != GONE]
    for p in deliberate[:50]: log(f'deliberate removal: fp {fp(p)} {dels[p]}')
    if len(deliberate) > 50: log(f'  ... and {len(deliberate) - 50} more deliberate removal(s)')
    for i in range(0, len(keys), 50):
        chunk = keys[i:i + 50]
        try:
            db.run('DELETE FROM pages WHERE page IN (%s)' % ','.join('?' * len(chunk)), chunk)
            write_progress([(p, indexed.get(p, {}).get('md5', ''), 'deleted', '0') for p in chunk])
            gone += len(chunk)
        except Exception as e:
            bad += len(chunk); blocked.update(chunk); log('delete-fail', len(chunk), type(e).__name__)
    log(f'deletions done: {gone} ok, {bad} failed; {len(swaps)} changed text(s) replaced in place below')
    # 4. inserts, batched and budgeted
    done = collections.Counter(); left = 0
    ins.sort(key=lambda it: it['page'])
    SQL = ('INSERT INTO pages (page, part, title, wing, doc_class, body) VALUES ' )
    # ruling U1(a): the one statement that makes a replace hole-free (see send() below)
    UPSERT = (' ON CONFLICT(page, part) DO UPDATE SET title=excluded.title, wing=excluded.wing,'
              ' doc_class=excluded.doc_class, body=excluded.body')
    split = 0
    for i in range(0, len(ins), batch):
        if time.time() - t0 > budget:
            left = len(ins) - i; log(f'budget reached; {left} insert(s) left for the next run'); break
        chunk = [it for it in ins[i:i + batch] if it['page'] not in blocked]
        kept = []
        for it in chunk:                 # lane D1SYNC1: a re-read that throws costs its own page only
            try:
                if reread(ing, it): kept.append(it)
            except Exception as e:
                bad_input(fp(it['page']), it['page'], 'reread', type(e).__name__)
        chunk = kept                                                      # plan() keeps no text for an unchanged
        if not chunk: continue                                            # page; a missing ROW still needs one
        def send(chunk):
            nonlocal split
            # RULING U1(a) -- THE NEW ROWS ARE WRITTEN OVER THE OLD ONES, AND THE PAGE IS NEVER
            # ABSENT. The fourth staging (and every staging before it) sent a whole-page DELETE
            # first and then the INSERTs, in SEPARATE requests, so between them the page was out of
            # the index -- and a run interrupted there (budget spent, crash, lost connection) left a
            # HOLE that only the NEXT run could fill. At 105k pages the third reader showed that
            # costing a fixture index every page it held (its K1, with reader 2's M4 showing the
            # same run refilling only because its budget was large enough).
            # WHICH STATEMENT ORDER MAKES IT SO, exactly, in the interface this tool has: D1's
            # /query endpoint takes ONE statement and its bound parameters per request (D1.run
            # above, which is the only call either half of this tool makes), and `pages` carries
            # UNIQUE(page, part), so the statements are:
            #   1. progress.tsv gets the 'writing' claim with the new part count (before any row is
            #      touched), so an interruption anywhere below is found by the next run.
            #   2. for each sub-batch of at most 16 part rows (6 bound parameters a row, D1's cap is
            #      100):  INSERT INTO pages (...) VALUES (...),(...)
            #             ON CONFLICT(page, part) DO UPDATE SET title=..., wing=..., doc_class=...,
            #             body=excluded.body
            #      An UPSERT replaces the row for that (page, part) inside the one statement: the
            #      page's part 0 is new text or old text, never missing. The DO UPDATE arm is a
            #      real UPDATE, so pages_fts is maintained by the pages_au trigger (an INSERT OR
            #      REPLACE would NOT fire the AFTER DELETE trigger unless recursive triggers are
            #      on, and the FTS index would silently keep the old text).
            #   3. one DELETE for the parts the new text does not use (a text that got shorter):
            #      DELETE FROM pages WHERE (page=? AND part>=?) OR ... -- after the new rows are in,
            #      so it can only ever remove surplus OLD rows, never the page.
            #   4. progress.tsv gets the 'indexed' claim, and sync-state.tsv and marks.tsv the
            #      confirmations.
            # A page is therefore never removed in one run to be re-inserted in another, and the one
            # thing an interruption can leave is a page whose later parts are still the old text --
            # answerable, not absent -- which the next run rebuilds from the part-count claim.
            rows = []; nparts = {}
            for it in chunk:
                ps = parts(it['body'])
                nparts[it['page']] = len(ps)              # recorded below, so a short row set is found later
                if len(ps) > 1: split += 1
                for n, text in ps:
                    rows.append([it['page'], n, it['title'], it['wing'], it['doc_class'], text])
            # THE 'writing' CLAIM, BEFORE ANY ROW IS TOUCHED (SEARCHVERIFY4's case G). The part-count repair
            # needs a count to compare against, and a page whose last claim is SEED-SHAPED (no count) and
            # which is absent from the database is re-inserted as new -- so an interruption between its
            # part-row requests used to leave it short for good: unknown count, nothing to disagree with.
            # This row fixes that with no new state file: status 'writing' is not 'indexed', so until the
            # 'indexed' row below lands the page counts as UNCLAIMED, and the next run rebuilds it from
            # scratch, delete-first, whatever its row set looks like. The count rides along, so once the
            # 'indexed' row lands the ordinary repair takes over.
            write_progress([(it['page'], it['md5'], 'writing', str(nparts[it['page']])) for it in chunk])
            for j in range(0, len(rows), ROWS_PER_INSERT):      # D1 binds at most 100 parameters a query
                sub = rows[j:j + ROWS_PER_INSERT]
                db.run(SQL + ','.join(['(?,?,?,?,?,?)'] * len(sub)) + UPSERT,
                       [v for r in sub for v in r])
            # the surplus parts of a text that got shorter, after the new rows are in (2 bound
            # parameters a page, so at most 50 pages to a statement)
            over = [(it['page'], nparts[it['page']]) for it in chunk]
            for j in range(0, len(over), PARAM_CAP // 2):
                sub = over[j:j + PARAM_CAP // 2]
                db.run('DELETE FROM pages WHERE ' + ' OR '.join(['(page=? AND part>=?)'] * len(sub)),
                       [v for pair in sub for v in pair])
            write_progress([(it['page'], it['md5'], 'indexed', str(nparts[it['page']])) for it in chunk])
            append_tsv(STATE, [(it['page'], it['sha']) for it in chunk])
            append_tsv(MARKS, [(it['page'], it['md5'], str(it['mk'][0]), str(it['mk'][1])) for it in chunk])
        try:
            send(chunk); done['indexed'] += len(chunk)
        except Exception as e:
            # lane D1SYNC1: one page that D1 (or this code) chokes on used to cost its whole batch.
            # The batch is retried one page at a time, so only the page that fails is lost; it is
            # counted and named, and the run ends non-zero once the rest is in.
            log('insert-fail batch', len(chunk), type(e).__name__)
            if len(chunk) == 1:
                done['fail'] += 1
                bad_input(fp(chunk[0]['page']), chunk[0]['page'], 'insert', type(e).__name__)
            else:
                for it in chunk:
                    try:
                        send([it]); done['indexed'] += 1
                    except Exception as e2:
                        done['fail'] += 1
                        bad_input(fp(it['page']), it['page'], 'insert', type(e2).__name__)
    log(f'inserts: {dict(done)} of {len(ins)}; {split} page(s) stored in parts; {time.time() - t0:.0f}s')
    # lane D1SYNC1: every input this run could not use, named once, after the work that could be done
    # is done. The run then ends non-zero -- the health check reads the log, the chain ignores the rc.
    say_bad_inputs(label)
    rc = 1 if (bad or done['fail'] or BAD_INPUTS or over_cap or STATE_LOST) else 0
    with open(LAST, 'a') as o:
        o.write(f'{now()}\tlabel={label}\trc={rc}\tdeleted={gone}\treplace={len(swaps)}\tdelete_failed={bad}\t'
                f'indexed={done["indexed"]}\tinsert_failed={done["fail"]}\tleft={left}\t'
                f'bad_inputs={len(BAD_INPUTS)}\n')
    return rc

if __name__ == '__main__':
    funnel_streams()        # ruling T6: nothing leaves this process unscrubbed, on either stream
    try: rc = main()
    except SystemExit as e:
        log(f'stopped: {e}'); rc = 1
    except Exception as e:
        # F0 (lane D1SYNC1, 2026-12-09): runs 986, 987 and 988 left ONE line in their logs --
        # "FAILED: TypeError: object of type 'NoneType' has no len()" -- and no way to tell where it
        # came from. The traceback goes in the log now (ids, addresses and over-long lines scrubbed).
        import traceback
        # RULING T6, the third reader's B3: the message is NOT cut here. The scrubber cuts, and it
        # cuts AFTER its patterns have run; a cut made first can split an id in half and leave a
        # fragment no pattern recognises.
        log(f'FAILED: {type(e).__name__}: {e}'); rc = 1
        log('traceback follows:\n' + scrub(traceback.format_exc(limit=20)))
    try:
        os.makedirs(NET, exist_ok=True)
        if rc: open(FAILED, 'w').write(f'{now()} rc={rc} (see the chain\'s d1-search-sync log)\n')
        elif os.path.exists(FAILED): os.remove(FAILED)
    except Exception: pass
    sys.exit(rc)
