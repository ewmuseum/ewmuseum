#!/usr/bin/env python3
"""Standing WINDOW fixer (lane LEADROUTE3, 2026-12-10, J1): every STAGED LEAD-ROUTE INTAKE FILE FILES ITSELF
through the one frontier door.

THE GAP THIS CLOSES. lead-route.py's intake verb (GAVELS row 1106, ONE FUNNEL FOR EVERY LEAD) writes a rows
file and ends by printing "NOT FILED HERE: these rows are filed by the frontier writer, the one door
(museum/scripts/fixers/add-frontier-rows.py), in the window" -- and NOTHING SCHEDULED THAT DOOR for those
files. On 2026-12-10 three staged intake files (14, 33 and 4 new rows) sat under
<workshop>/ops-scratch/lead-route/ waiting for a hand to point at them. This fixer is the schedule: one
window step, no hand.

WHAT IT DOES NOT DO. It does not file a row itself, and it is not a second frontier appender. It copies each
unfiled intake file to a one-file directory and hands that directory to add-frontier-rows.py, which is the
ONE DOOR and keeps all of its own law: the name/url dedupe against the live frontier, the ISO country
refusal (rc 1), the FRONTFSI1 served-text gate (rc 5) and the GEOWIRE1 GeoCities ledger check. That tool is
not changed by this lane.

ONE CALL PER FILE, on purpose: a refusal on one intake file (an unknown country, process text in a served
field) must not hold the other files' rows. The refused file keeps no marker and the next window tries it
again; the other files are filed in the same window.

IDEMPOTENT, and A MARKER IS NOT PROOF OF FILING (ruling F-b, 2026-12-11; the independent reader found the
first shape of this step skipping a marked file for good, silently, so one marker written by mistake would
have lost that file's rows for ever):
  - THE ROWS ARE THE PROOF. Every run reads the frontier's own name and url keys ONCE and checks EVERY
    intake file against them, marked or not. A file is filed when each of its rows is on the frontier (or
    is one the door counted as already there). That check is set lookups over rows we already parse: no
    extra read, no door call.
  - a MARKED file whose rows are all there is left alone and counted ("marked and verified").
  - an UNMARKED file whose rows are all there is MARKED WITH NO DOOR CALL (note 4, 2026-12-11), and so is
    one whose last missing row an earlier file of the same run filed: a door call for a file with nothing
    missing is a call that files other waves' rows for no reason of ours.
  - a MARKED file with rows missing is FILED AGAIN and its line says so ("re-filed N"), and its marker is
    rewritten with the new counts.
  - an UNMARKED file with rows missing is filed, and the marker is written only on rc 0, so a refusal is
    retried, not forgotten.
  - AN UNREADABLE FILE IS AN UNFILED FILE (ruling G-2, 2026-12-11): the count line gives both numbers, and
    "0 unfiled" is printed only when it is true of EVERY file in the directory -- an unmarked file that
    could not be read or parsed is certainly not filed, and a marked one that cannot be read is not
    verified either. One such file stops only itself: the step still never fails the window.
  - EVERY FILED ROW IS CREDITED TO THE FILE THAT OFFERED IT (note 9): the door's own "frontier rows added"
    total also counts rows it filed from APPLIED waves in the same call, so this step never reads that
    number as its own. It counts OUR rows that the frontier gained -- the keys after the call minus the
    keys before -- and prints the door's other rows separately.

AN ADDRESS IS WHAT A FILE BRINGS (DOORADDR1, 2026-12-25). present_row() asked name-OR-url, so a file
every one of whose names was already listed -- WITHOUT their addresses -- was called complete and
marked WITH NO DOOR CALL. That is how 49 addresses were lost on 2026-12-25 in one file of 71 rows.
A row that carries an address is answered for only when THAT ADDRESS is on the frontier, or the door
turned it away with a written reason in door-refusals.tsv; only a row with no address at all is
answered for by its name. The door beside this file answers such a row now: a correction on the
listed row where there is proof, else a listing of its own.

PRINT-GUARD: the door prints row names, and its GeoCities block prints addresses. Nothing of the door's own
output reaches this fixer's stdout -- it is captured to a per-file log beside the intake file (a file may
carry hosts; a window log read by a reader may not). This fixer prints COUNTS ONLY, one line per file plus
one total, which is also what window.sh's `| tail -2` keeps.

Paths, all overridable (the museum's own clone test, ops/config.env):
  MUSEUM_ROOT     the museum tree whose data/frontier.json the door writes
  WORKSHOP_ROOT   the archive (workshop) beside it
  LR_INTAKE_DIR   the lead-route dir to scan      (default <workshop>/ops-scratch/lead-route)
  LR_FILE_MAX     at most this many files a window THROUGH THE DOOR (default 25; the verification of the
                  files it does not call the door for is cheap and is never bounded, so a marked file is
                  never left unchecked)
  LR_DOOR_TIMEOUT seconds for one door call (default 420; note 9: the call carries its own bound inside
                  the window's, so one stuck call cannot eat the window)
The door is the add-frontier-rows.py BESIDE THIS FILE, never a path from the environment.

EXIT CODES: 0 every file filed, marked or verified | 1 one or more files were REFUSED by the door, or could
not be read at all (its rc or its reason is in the count line and in that file's log). A refusal is never fatal to the window (window.sh's fx never is),
and it leaves the frontier exactly as the door left it.
"""
import os as _os

_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_HERE = _os.path.dirname(_os.path.abspath(__file__))
import glob
import json
import re
import shutil
import subprocess
import sys
import time

DOOR = _os.path.join(_HERE, 'add-frontier-rows.py')
LR = _os.environ.get('LR_INTAKE_DIR') or _os.path.join(_WORKSHOP, 'ops-scratch', 'lead-route')
MAX = int(_os.environ.get('LR_FILE_MAX') or 25)
DOOR_TIMEOUT = int(_os.environ.get('LR_DOOR_TIMEOUT') or 420)
FRONTIER = _os.path.join(_ROOT, 'data', 'frontier.json')
TAG = 'file-lead-route-intake'


def rows_of(path):
    """The door's own shape rule: a bare list, or rows / frontier_rows / candidates."""
    try:
        d = json.load(open(path, encoding='utf-8'))
    except Exception as e:
        return None, '%s: %s' % (type(e).__name__, str(e)[:80])
    if isinstance(d, dict):
        d = d.get('rows') or d.get('frontier_rows') or d.get('candidates') or []
    if not isinstance(d, list):
        return None, 'not a list of rows'
    return [r for r in d if isinstance(r, dict)], None


def nu(u):
    return (u or '').strip().lower().rstrip('/').replace('https://', 'http://').replace('http://www.', 'http://')


# DOORADDR1 2026-12-25: THE ADDRESS ITSELF -- scheme, www, index page and case set aside. The door
# keeps the same key under the same name.
def ck(u):
    s = re.sub(r'^[a-z]+://', '', (u or '').strip().lower())
    s = re.sub(r'^www\.', '', s)
    return re.sub(r'/(index|default|home)\.(html?|shtml|php|asp)$', '/', s).rstrip('/')


PROMOTIONS = _os.path.join(_ROOT, 'data', 'promotions.json')


def wing_keys():
    """DOORADDR1 round 2, 2026-12-25 (reader DOORADDR1V): AN ADDRESS THE MUSEUM ALREADY HOLDS AS A
    WING IS NOT OWED TO ANY DOOR. The same four shapes the door reads, and no others: a promotion's
    url, its addresses[].url, its links_out[].url, and the url of every frontier row carrying
    held_as. Without this the door answers such a row and this step keeps offering it for ever."""
    out = set()
    try:
        P = json.load(open(PROMOTIONS, encoding='utf-8'))['promotions']
    except Exception:
        return out
    for q in P:
        cands = [q.get('url')]
        for key in ('addresses', 'links_out'):
            cands += [a.get('url') for a in (q.get(key) or []) if isinstance(a, dict)]
        for c in cands:
            if isinstance(c, str) and ck(c):
                out.add(ck(c))
    return out


def live_keys():
    F = json.load(open(FRONTIER, encoding='utf-8'))
    names = {(r.get('name') or '').strip().lower() for r in F['rows']}
    urls = {ck(r.get('url')) for r in F['rows'] if r.get('url')}
    urls |= {ck(r['url']) for r in F['rows'] if r.get('held_as') and isinstance(r.get('url'), str)}
    urls |= wing_keys()
    return names, urls


SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
HOLDS = _os.path.join(SCRATCH, 'lanes', 'COORD', 'door-holds.tsv')   # door_keys.holds_path's path


def hold_keys():
    """the addresses held at the door with a written reason. The door reads the same file at the
    same path (door_keys.holds_path). Held is answered for: a row the door will always refuse must
    not hold its whole file unfiled for ever."""
    out = set()
    try:
        with open(HOLDS, encoding='utf-8', errors='replace') as fh:
            for i, line in enumerate(fh):
                if line.startswith('#') or not line.strip():
                    continue
                f = line.rstrip('\n').split('\t')
                if i and len(f) >= 2 and ck(f[0]):
                    out.add(ck(f[0]))
    except OSError:
        pass
    return out


def refused_keys():
    """the addresses the door turned away WITH A WRITTEN REASON (its door-refusals.tsv). A row with
    a written reason is work correctly stopped, not work lost: it is accounted, so one such row
    never holds its whole file unfiled for every window to come."""
    out = set()
    p = _os.path.join(LR, 'door-refusals.tsv')
    try:
        with open(p, encoding='utf-8', errors='replace') as fh:
            for i, line in enumerate(fh):
                if i == 0:
                    continue
                f = line.rstrip('\n').split('\t')
                if len(f) >= 4 and f[3].strip():
                    out.add(ck(f[3]))
    except OSError:
        pass
    return out


def candidates():
    """EVERY intake file, marked or not (F-b): a marker is not proof, so a marked file is still read and
    checked against the frontier. The marker only decides what its line says and whether a miss is a
    re-filing."""
    out = []
    for pat in ('intake-*.json', _os.path.join('doors', '*', '*-rows.json')):
        for f in sorted(glob.glob(_os.path.join(LR, pat))):
            if f.endswith('.FILED'):
                continue
            out.append((f, _os.path.exists(f + '.FILED')))
    return out


REFUSED = refused_keys() | hold_keys()


def present_row(r, names, urls):
    """DOORADDR1 2026-12-25: IS THIS ROW ANSWERED FOR? Until today this asked name-OR-url, which is
    what hid the fault it was written to catch: on 2026-12-25 a file of 71 rows whose names all stood
    on the frontier WITHOUT their addresses was called complete here, marked WITH NO DOOR CALL, and
    49 addresses were never offered to anything. AN ADDRESS IS WHAT THIS FILE BRINGS: a row that
    carries one is answered for only when that address is on the frontier (or the door turned it away
    with a written reason). Only a row with no address at all is answered for by its name."""
    u = (r.get('url') or '').strip()
    n = (r.get('name') or '').strip().lower()
    if u:
        return ck(u) in urls or ck(u) in REFUSED
    return bool(n) and n in names or not n


def present(rows, names, urls):
    return sum(1 for r in rows if present_row(r, names, urls))


def ident(r):
    """one row's identity, for crediting it to ONE file (note 9): two intake files can offer the same row,
    and the door files it once. The first file through the door is the one credited with it."""
    return ((r.get('name') or '').strip().lower(), ck(r.get('url')) if r.get('url') else '')


def write_marker(f, offered, already, filed, now, log, note=''):
    """the .FILED marker, always the same shape. A marker is never proof on its own (F-b): it records what
    this run saw, and every later run checks the rows themselves."""
    with open(f + '.FILED', 'w', encoding='utf-8') as fh:
        fh.write('%s\toffered %d\talready %d\tfiled %d\ton the frontier %d/%d\trc 0\tlog %s%s\n'
                 % (time.strftime('%F %T'), offered, already, filed, now, offered, log,
                    ('\t' + note) if note else ''))


def main():
    if not _os.path.isdir(LR):
        print('%s: no lead-route dir at %s; nothing to file' % (TAG, LR))
        return 0
    if not _os.path.exists(DOOR):
        print('%s: the one door is not beside this file (%s); NOTHING was filed'
              % (TAG, _os.path.basename(DOOR)))
        return 1
    if not _os.path.exists(FRONTIER):
        print('%s: no frontier at %s; NOTHING was filed' % (TAG, FRONTIER))
        return 1
    cands = candidates()
    if not cands:
        print('%s: 0 intake file(s) under %s; nothing to file' % (TAG, LR))
        return 0
    names, urls = live_keys()
    # PASS 1, no door call: read every file and ask the frontier itself which ones are really filed (F-b).
    # AN UNREADABLE FILE IS AN UNFILED FILE (ruling G-2, 2026-12-11): it could not be read, so nothing in
    # it can have reached the frontier, and the "0 unfiled" line may not be printed over it. A marked file
    # that cannot be read is not verified either: its marker is not proof (F-b).
    todo, verified, unread_unmarked, unread_marked, marked_now = [], 0, 0, 0, 0
    for f, marked in cands:
        base = _os.path.basename(f)
        rows, err = rows_of(f)
        if rows is None:
            print('%s: %s: unreadable (%s)%s; left for a reader, no marker written'
                  % (TAG, base, err, ', and its marker proves nothing' if marked else ''))
            if marked:
                unread_marked += 1
            else:
                unread_unmarked += 1
            continue
        here = present(rows, names, urls)
        if here == len(rows):
            # EVERY ROW IS THERE, so there is NOTHING TO ASK THE DOOR (note 4, 2026-12-11): an unmarked
            # file in that state is marked here, with no door call at all.
            if marked:
                verified += 1
            else:
                write_marker(f, len(rows), here, 0, here, '-', 'every row was already on the frontier')
                marked_now += 1
                print('%s: %s: offered %d, already on the frontier %d, filed 0, marked WITH NO DOOR CALL '
                      '(note 4)' % (TAG, base, len(rows), here))
            continue
        todo.append((f, base, rows, marked, here))
    if verified or marked_now:
        print('%s: %d marked file(s) checked against the frontier and %d unmarked file(s) found complete: '
              'every row is there' % (TAG, verified, marked_now))
    unfiled = len(todo) + unread_unmarked
    if not todo:
        print('%s: %d unfiled intake file(s); %s (%d unreadable and so NOT filed, %d '
              'marked file(s) unreadable and so NOT verified, %d marked file(s) verified, %d marked here '
              'with no door call)'
              % (TAG, unfiled,
                 'nothing of them could be filed' if unfiled else 'nothing to file',
                 unread_unmarked, unread_marked, verified, marked_now))
        return 1 if (unread_unmarked or unread_marked) else 0
    held = len(todo) - MAX if len(todo) > MAX else 0
    todo = todo[:MAX]
    work = _os.path.join(LR, 'filed')
    _os.makedirs(work, exist_ok=True)
    tot_off = tot_new = tot_filed = tot_already = tot_refiled = other = dupes = 0
    refused = 0
    credited = set()
    for f, base, rows, marked, already in todo:
        stem = base[:-5] if base.endswith('.json') else base
        # THE MISSING ROWS ARE COUNTED AGAIN HERE, AGAINST THE KEYS AS THEY NOW ARE (note 4): an earlier
        # file of THIS SAME RUN may have filed the only row this one was missing, and a door call for a
        # file with nothing missing is a call that files other waves' rows for no reason of ours.
        offered = len(rows)
        miss = [r for r in rows if not present_row(r, names, urls)]
        already = offered - len(miss)
        new = len(miss)
        tot_off += offered
        tot_already += already
        tot_new += new
        if not miss:
            now = offered
            if marked:
                verified += 1
            else:
                write_marker(f, offered, already, 0, now, '-',
                             'an earlier file of the same run filed its last missing row')
                marked_now += 1
            print('%s: %s: offered %d, already on the frontier %d, filed 0, NO DOOR CALL: an earlier file '
                  'of this run filed its last missing row (note 4)' % (TAG, base, offered, already))
            continue
        d = _os.path.join(work, stem)
        _os.makedirs(d, exist_ok=True)
        shutil.copyfile(f, _os.path.join(d, 'frontier-rows.json'))
        log = _os.path.join(work, stem + '.door.log')
        try:
            pr = subprocess.run([sys.executable, '-I', DOOR, d], capture_output=True, text=True,
                                timeout=DOOR_TIMEOUT)
        except subprocess.TimeoutExpired:
            refused += 1
            print('%s: %s: offered %d, already on the frontier %d, filed 0, the door did not finish in '
                  '%d s (note 9: this step bounds its own call); no marker written, the next window tries '
                  'it again' % (TAG, base, offered, already, DOOR_TIMEOUT))
            continue
        with open(log, 'w', encoding='utf-8') as fh:
            fh.write('%s %s rc %d\n' % (time.strftime('%F %T'), DOOR, pr.returncode))
            fh.write(pr.stdout or '')
            fh.write(pr.stderr or '')
        door_total = 0
        for line in (pr.stdout or '').splitlines():
            if line.startswith('frontier rows added:'):
                try:
                    door_total = int(line.split(':', 1)[1].strip())
                except ValueError:
                    door_total = 0
        if pr.returncode == 0:
            # OUR rows only (note 9): the keys the frontier gained for the rows THIS file offered. The
            # door's own total also counts rows it filed from APPLIED waves in the same call.
            names, urls = live_keys()
            REFUSED.update(refused_keys())   # DOORADDR1: a reason the door has just written counts
            now = present(rows, names, urls)
            filed = 0
            for r in miss:
                if present_row(r, names, urls):
                    if ident(r) in credited:
                        dupes += 1          # an earlier file in this same run offered it; filed once
                    else:
                        filed += 1
                    credited.add(ident(r))
            other += max(0, door_total - filed)
            tot_filed += filed
            if marked:
                tot_refiled += filed
            write_marker(f, offered, already, filed, now, log)
            print('%s: %s: offered %d, already on the frontier %d, %s %d, now on the frontier %d of %d, '
                  'rc 0' % (TAG, base, offered, already, 're-filed' if marked else 'filed', filed, now,
                            offered))
            if now < offered:
                print('%s: %s: %d row(s) are STILL not on the frontier after rc 0; the next window files '
                      'this file again (the door\'s own reason is in %s)'
                      % (TAG, base, offered - now, _os.path.basename(log)))
        else:
            refused += 1
            print('%s: %s: offered %d, already on the frontier %d, filed 0, REFUSED by the door rc %d '
                  '(its reason is in %s); no marker written, the next window tries it again'
                  % (TAG, base, offered, already, pr.returncode, _os.path.basename(log)))
    print('%s: %d file(s) looked at, %d row(s) offered: %d already on the frontier, %d new, %d '
          'filed (%d of them re-filed), %d offered by an earlier file in this run and filed once, %d '
          'row(s) the door filed from waves in the same call, %d file(s) refused, %d unreadable (%d of '
          'them unmarked and so unfiled), %d marked and verified, %d marked with no door call, %d file(s) '
          'left for the next window (LR_FILE_MAX %d)'
          % (TAG, len(todo), tot_off, tot_already, tot_new, tot_filed, tot_refiled, dupes, other, refused,
             unread_unmarked + unread_marked, unread_unmarked, verified, marked_now, held, MAX))
    return 1 if (refused or unread_unmarked or unread_marked) else 0


if __name__ == '__main__':
    sys.exit(main())
