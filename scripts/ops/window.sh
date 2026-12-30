#!/usr/bin/env bash
# THE GATE-FREE WINDOW — everything that edits the tree between one green gate's
# commit and the next gate.
#
#     scripts/ops/window.sh [label]
#
# Two halves:
#   A. land what the lanes filed — every READY, unapplied wave delta under the
#      configured wave trees, plus the per-kind appliers those deltas carry;
#   B. the STANDING WINDOW FIXERS — the one durable list (the Janitor 2026-09-12:
#      "if we fix something once it needs to persist"). Every fixer here is
#      idempotent. Adding a standing fix is one line in this file.
#
# Wave trees come from WAVE_TREES in ops/config.env, iterated by ops_wave_dirs.
# That is the fix for a bug this window had three times: the old cycle scripts
# enumerated scratch years literally in eight derived copies, so a new walk year
# (scratch-1996, 2026-09-14) left thirteen READY waves named in a commit and
# never applied. One list, one place, every tree.
#
# A missing WORKSHOP_ROOT is not an error: every wave step simply finds nothing,
# and half B still runs. That is what lets a fresh clone with no local
# collection run the cycle.
#
# Refuses outright while a gate is running — a fixer writing under a live gate
# voids its stamp.
set -u
. "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
# BOUNDS (lane WATCHDOG1, 2026-11-19): the window ran land-check.py once per wave, 25 appliers and ~75
# standing fixers with no bound of any kind, and a window that stalled stalled the whole machinery behind
# it. Every one of them runs through ops_timed now, at its own measured limit (step-limits.tsv: the
# per-wave land-check is 3 x the p99 of 2,471 measured per-wave checks). A TIMEOUT KEEPS THE EXISTING
# FAILURE PATH: a timed-out land-check or apply-delta returns non-zero, so the wave is HELD WHOLE exactly
# as a refusal holds it, and a timed-out fixer leaves its STEP-TIMEOUT line in the window log and in
# desk/WATCHDOG.log. Nothing is applied half-way and nothing is skipped in silence.
. "${STEP_LIMITS_SH:-$(dirname "${BASH_SOURCE[0]}")/step-limits.sh}"

LABEL="${1:-$(date -u +%Y%m%d-%H%M%S)}"
export WINDOW_LABEL="$LABEL"   # hook c947 (MARKSTOP1 STALESKIP): the window label reaches the appliers, so the stale-skip ledger can name the window
LOG="$SCRATCH_ROOT/window$LABEL.log"
exec > >(tee -a "$LOG") 2>&1

# ---- THE CYCLE LOCK (hook c805, lane CYCLELOCK2, 2026-11-19) -------------
# This driver writes the museum tree, so it holds SCRATCH_ROOT/cycle.lock for its whole life: the one
# take, in scripts/ops/_common.sh. The window lands wave deltas and runs the standing window fixers; a by-hand
# `npm run window` held nothing until c805. The take is below the log redirect, so it is in the log.
# Inside a cycle the lock is already held above this run and the helper runs straight on, so nothing
# about a cycle changes. By hand, while a cycle or another driver holds it, this run REFUSES at once
# (rc 75) instead of writing under it -- a held lock, which is what busy-lock.sh's `cycle` scope asks
# for. Its /proc sweep for driver names stays live all the same: cycle.lock.ARMED is deliberately NOT
# written while a bare `npm run gate` (museum/scripts/gate.sh) still holds no lock of its own.
ops_cycle_lock_take "window $LABEL" || exit $?

# ---- hook c842 (lane WINBOX1, 2026-11-20): THE WINDOW TAKES THE HEAVY BOX, ONCE, AT ITS START. -------
# CYCLE 884 LANDED NOTHING. Its window's per-wave land-check (land-check.py takes SCRATCH_ROOT/heavy-box.lock
# itself, hook c808, polling LOCK_NB every 5 s) waited from 18:38Z behind the daytime transcriber's own
# heavy-run.sh job and hit the window's per-wave step bound at 19:26Z (STEP-TIMEOUT window:landcheck-per-wave
# after 2880 s, rc 124), so the one READY wave was HELD and the cycle committed nothing. The transcriber is
# exempt from the box since 2026-11-20 11:1x, but the CLASS is not the transcriber: ANY heavy-run.sh job holds
# the box for its whole run, as blocking flock waiters the kernel favours over a 5 s LOCK_NB poll, and the
# window never took the box at all -- so the window, the one step that must finish for anything to land,
# queued behind every lane job and paid for the wait out of a per-wave bound.
# SO: the window takes the heavy box ONCE, here, blocking, bounded by WINDOW_BOX_WAIT_S (default 1200 s), and
# holds it to exit on fd 238 (the kernel releases it however this run ends). It is taken AFTER the cycle lock,
# the order every path here uses, so no holder of the box ever waits for cycle.lock. Every heavy-run.sh job
# that arrives after it waits at heavy-run.sh's own top take until this window is done: the window wins the box.
# AND HEAVY_BOX_LOCK_HELD=1 IS EXPORTED WHETHER OR NOT THE WAIT WON THE LOCK, which is the half that ends the
# 884 failure: land-check.py, the appliers, the standing fixers and the nested c634 stack-mode window all read
# it and skip their own take, so a box wait can never again land INSIDE a bounded per-wave step. If the bound
# passes without the lock, this run says so and goes on exactly as every window did before hook c808 -- the
# wait is spent here, once, in front of A, where it is logged and costs no wave its landing.
# No wave, delta, ledger, READY or APPLIED is touched by this; nothing is killed or signalled.
if [ "${HEAVY_BOX_LOCK_HELD:-0}" != 1 ]; then
  C842_W="${WINDOW_BOX_WAIT_S:-1200}"; case "$C842_W" in ''|*[!0-9]*) C842_W=1200 ;; esac
  exec 238>"${WORKSHOP_ROOT:-$(dirname "$MUSEUM_ROOT")/archive}/ops-scratch/heavy-box.lock" || true
  C842_T0=$(date +%s)
  if flock -w "$C842_W" 238; then
    ops_say "window $LABEL: heavy box taken after $(( $(date +%s) - C842_T0 )) s (one heavy run on the box at a time; every land-check, applier and fixer below skips its own take)"
  else
    ops_say "window $LABEL: heavy box NOT taken within ${C842_W}s -- running beside its holder, as every window did before hook c808; no land-check below waits for it either"
  fi
fi
export HEAVY_BOX_LOCK_HELD=1
# ---- end hook c842

if ops_gate_running; then
  ops_say "window $LABEL: a gate is running — REFUSED"
  exit 0
fi

cd "$MUSEUM_ROOT" || exit 1
ops_say "== window $LABEL =="

# c66 window-step (D308): one "window-step <name> <seconds>" line per A/B step, the shape of the gate's c55 gate-step
# lines, so the whole window is measured (the tail after A2 had no timing at all). Never fatal, changes no step.
ws_t0() { WS_T0=$(date +%s); }
ws_done() { ops_say "window-step $1 $(( $(date +%s) - WS_T0 ))"; }
WS_START=$(date +%s)

fx() {                       # run a standing fixer by name, never fatal
  local f="$1"; shift; local t0; t0=$(date +%s)
  if [ -f "$FIXERS_DIR/$f" ]; then
    # WATCHDOG1: bounded at this fixer's own measured limit, else the all-fixer 1260 s (3 x p99 of 4,929 runs)
    ops_timed "window-step:B:$f" 1260 "$SCRATCH_ROOT/window$LABEL.log" -- python3 -I "$FIXERS_DIR/$f" "$@" 2>&1 | tail -2
  else
    echo "MISSING fixer $f"
  fi
  ops_say "window-step B:$f $(( $(date +%s) - t0 ))"
}
ready_or_applied() { [ -f "$1/READY" ] || [ -f "$1/APPLIED" ]; }

ws_t0
WAVES="$(ops_wave_dirs)"
# 2026-09-21 (window 164): READY is read ONCE, here. A READY written while the window ran (packet 87's waiter, WOW)
# skipped A2 (pages + APPLIED + privacy fold) but was taken by A3 (registry rows, documents, shards), leaving 73
# document rows pointing at pages not yet copied. The window lands exactly the waves that were READY or APPLIED
# when it started; a later READY waits for the next window whole.
WAVES="$(while IFS= read -r W; do [ -n "$W" ] && ready_or_applied "$W" && printf '%s\n' "$W"; done <<< "$WAVES")"
# ---- hook c946 (lane WDROSTER1, 2026-11-25; the coordinator's WDROSTER1 brief, its ROUND 3 after reader WDVERIFY1):
# A RULED-OUT READY WAVE IS NOT IN THE ROSTER.
# THE GAP: nothing removes a READY marker when a wave is ruled out (a WITHDRAWN, SUPERSEDED* or FOLDED-INTO* marker
#   in its wave dir), and the roster filter on the line above tests READY or APPLIED and nothing else. mark-ready.sh
#   (hook MARKWD1, 2026-11-25 06:29) refuses to MARK a ruled-out wave and lc-queue.sh (c797) refuses to QUEUE one,
#   so the one order left open is READY FIRST, RULED OUT AFTER: the wave keeps its marker and the next window lands
#   it -- mark-ready.sh's own "NOT COVERED" line. Measured on the tree 2026-11-25: 0 such waves standing; 0 cases in
#   history either (both historical waves that landed after a WITHDRAWN marker had READY written AFTER the marker,
#   the route MARKWD1 closed). For a withdrawn memorial wave this window would serve a page the Janitor ruled out.
# THE RULE: a wave with READY, NO APPLIED, and ruled out per the ONE reader of that question
#   (tools/coordinator-2026-09-03/wave-state.py --withdrawn, hook c797 -- never a second literal of the marker set
#   here) is left out of the roster, with one loud line per wave. A wave that is already APPLIED is NEVER dropped:
#   later steps (A3, A4-corrections, the carried-work scope) need it, so APPLIED short-circuits before the reader.
# THE ANSWER IS READ STRICTLY (ROUND 3, the reader's BLOCKING finding 1): the wave is dropped ONLY on rc 0 WITH
#   stdout beginning "WITHDRAWN " -- what the live reader prints ("WITHDRAWN <dir>: marker M"). A reader without the
#   --withdrawn branch (any pre-c797 copy, or an old copy under another WORKSHOP_ROOT) falls through to its own
#   listing and exits 0, and on a laxer test every READY wave in the window would have been left out.
# THE READER IS CALLED ONLY FOR READY-NOT-APPLIED WAVES, never once per wave dir: the roster walk is about 8,200
#   dirs and 3 of them are READY-unapplied at a time (measured 2026-11-25: 8,236 walked, 7,606 READY-or-APPLIED,
#   3 READY-unapplied). Cost measured: 0.044 s and 11.9 MB peak RSS per spawn, so about 0.13 s of added wall on
#   today's tree. --withdrawn answers and exits before wave-state.py reads the queue, the claims or the park set.
#   IT IS BOUNDED (ROUND 3, finding 2): timeout 30 per spawn, so a hung reader costs at most 30 s a READY wave
#   (90 s with today's 3) and then reads as reader failure, instead of holding the window open for ever.
# READER FAILURE FAILS OPEN, ON PURPOSE: any other answer -- rc 1 without an "ACTIVE " line, a timeout (rc 124), a
#   kill, a missing or unreadable reader, noise on stdout -- leaves the wave in the roster, so the window lands
#   exactly what it lands today, and ONE line per window says so. This adds NO new way for a window to stop: no
#   exit, no refusal, no lock, no wait. WHAT THAT LEAVES OPEN: while the reader is broken a ruled-out READY wave
#   still lands, exactly as it does today.
# THE TWO LINES ARE ON THE REPORTERS' OWN FORM (ROUND 3, finding 3), not ops_say's stamped form, which no beat
#   reader matches: "HELD <wave>: ..." and one "REFUSED: ..." line, both at the start of the line.
#   Their consumers were read first, each with its line: standing-check.sh:23-36 (REPORTER: it greps
#   ^(REFUSED|HELD)[: ] in the newest window log and prints one GAP line per match, reddening the beat, unless that
#   wave has since APPLIED or been re-marked READY) and the coordinator's window-held.py:15 (REPORTER: ^HELD
#   (wave-\S+): counted per reason). The ONE ACTING consumer is post-window-recheck.sh:141-164 (hook WINHELD1): it
#   greps ^HELD wave- and moves READY aside and lists the wave for the drain -- but ONLY for a hold whose text is
#   "land-check not clean at window time" or c900's "newer than its delta" (:143-147, every other text hits its
#   `*) continue`), so it does nothing with these lines: nothing re-queues, re-checks, rebuilds or retries the wave.
#   Not consumers of a window log's HELD/REFUSED lines at all: lc-queue.sh:88,163 (a FOLD's own
#   ^( *REFUSE|FOLD-HELD)), flow-report.py:303 (its own HELD wave state), after-window-job.sh (none),
#   shard-change-check.py:151 (apply-delta's output); chain-check-chain.sh:287, stack-check-wave.sh:219 and
#   museum reghard-roster.sh:127 read their OWN scratch/overlay window output, never this log.
C946_WS="${WORKSHOP_ROOT:-$(dirname "$MUSEUM_ROOT")/archive}/tools/coordinator-2026-09-03/wave-state.py"
C946_L="$SCRATCH_ROOT/window$LABEL-c946.tsv"
: > "$C946_L" 2>/dev/null || C946_L=/dev/null
WAVES="$(while IFS= read -r W; do
  [ -n "$W" ] || continue
  if [ -f "$W/APPLIED" ]; then printf '%s\n' "$W"; continue; fi
  C946_O=$(timeout 30 python3 -B -I "$C946_WS" --withdrawn "$W" 2>/dev/null < /dev/null); C946_RC=$?
  case "$C946_RC:$C946_O" in
    0:WITHDRAWN\ *) printf 'DROP\t%s\t%s\n' "$(basename "$W")" "${C946_O##*marker }" >> "$C946_L"; continue ;;
    1:ACTIVE\ *)    ;;
    *) printf 'GAP\t%s\texit %s\n' "$(basename "$W")" "$C946_RC" >> "$C946_L" ;;
  esac
  printf '%s\n' "$W"
done <<< "$WAVES")"
C946_U=0
while IFS=$'\t' read -r C946_K C946_N C946_WHY; do
  [ -n "${C946_K:-}" ] || continue
  if [ "$C946_K" = DROP ]; then
    # The reporters' form, at the start of the line. WHAT IS TRUE OF A LEFT-OUT WAVE (ROUND 3, finding 4): it keeps
    # its READY marker and its wave commit line, which after-window-job.sh:312-336 carries into every next commit
    # stub because the wave never gets APPLIED -- so the fix this line asks for is a hand (or a later hook) moving
    # that READY marker aside, as post-window-recheck.sh does for the holds it owns; the standing check names the
    # wave every beat until then. Nothing of the wave is applied, and no window will land it while the marker stands.
    echo "HELD $C946_N: ruled out ($C946_WHY) -- a ruled-out wave never lands, so nothing of it is applied; it keeps READY and its commit line until that READY marker is moved aside (hook c946)"
  else
    C946_U=$((C946_U + 1))
  fi
done < "$C946_L"
[ "$C946_U" = 0 ] || echo "REFUSED: c946 could not read whether $C946_U READY, unapplied wave(s) are ruled out (wave-state.py --withdrawn: see $C946_L); each stays in the roster and this window lands exactly what it would have landed before hook c946"
# ---- end hook c946
# ---- c634 (hook c634, lane D906STACK1, 2026-11-12; the Janitor's D906 (a), desk send 2026-11-12T23:45Z, GAVELS D906 row):
# STACK MODE, for a scratch museum only. WINDOW_STACK_ONLY="<wave dir> ..." lands exactly those waves (the READY|APPLIED ones),
# runs A only and exits before B: archive stack-check-wave.sh runs this window in a scratch-museum.sh overlay to check a stacked
# wave on top of its elders' deltas "as if it had landed". WINDOW_STACK_TRUST="<wave name> ..." skips the A2 re-check of those
# (READY elders, already checked). Refused on the live museum (WINDOW_LIVE_MUSEUM).
if [ -n "${WINDOW_STACK_ONLY:-}" ]; then
  if [ -z "${WINDOW_LIVE_MUSEUM:-}" ]; then
    ops_say "window $LABEL: WINDOW_STACK_ONLY needs WINDOW_LIVE_MUSEUM (the live museum, passed in by stack-check-wave.sh) -- REFUSED"; exit 1
  fi
  if [ "$(readlink -f "$MUSEUM_ROOT")" = "$(readlink -f "$WINDOW_LIVE_MUSEUM")" ]; then
    ops_say "window $LABEL: WINDOW_STACK_ONLY is for a scratch museum only -- REFUSED"; exit 1
  fi
  WAVES="$(for W in $WINDOW_STACK_ONLY; do [ -d "$W" ] && ready_or_applied "$W" && printf '%s\n' "$W"; done)"
  ops_say "window $LABEL: c634 stack mode: $(printf '%s\n' "$WAVES" | grep -c . ) wave dir(s), A only"
fi
# ---- end c634 stack mode
# ---- c834 (hook c834, lane STACKFLAG1, 2026-11-16; card stack-proof-fail-on-skip-1116; after c685 and c686):
# STACK MODE GOES RED ON A SKIP. c685/c686 made apply-shard-paths.py and apply-characters-corrections.py name
# every skip on their LAST line and gave them an opt-in --fail-on-skip (rc 3). Every ordinary runner needs rc 0
# with skips in it, so the flag is passed HERE and ONLY in c634 stack mode, where a skip means the stacked proof
# is reading a tree that was never really built: a wave whose elder was never marked applied (the "not applied
# yet, skipped" line), a corrections file whose shard is not there, a row whose `old` has moved. In an ordinary
# window C834_FOS is empty, c834_applier is the same ops_timed run through `| tail -1` as before, with the
# same (discarded) rc, and nothing changes. THE ops_timed WRAPPER IS KEPT (lane WATCHDOG1, 2026-11-19: every
# step of the machinery is bounded); it returns its command's own rc unchanged, so PIPESTATUS[0] is still the
# applier's rc, and in stack mode a TIMEOUT reddens the run as well -- named as a timeout, not as a skip.
C834_FOS=""; C834_RED=0; C834_RC=0
[ -n "${WINDOW_STACK_ONLY:-}" ] && C834_FOS=--fail-on-skip
c834_applier() {   # c834_applier <step key> <fallback seconds> <applier.py> <wave dir>
  ops_timed "$1" "$2" "-" -- python3 -I "$3" ${C834_FOS:+"$C834_FOS"} "$4" 2>&1 | tail -1
  C834_RC=${PIPESTATUS[0]}
  if [ -n "$C834_FOS" ] && [ "$C834_RC" != 0 ]; then
    C834_RED=1
    if [ "$C834_RC" = 124 ] || [ "$C834_RC" = 137 ]; then
      ops_say "window $LABEL: c834: $(basename "$3") TIMED OUT (rc $C834_RC) on $(basename "$4") -- the stacked run is not a built stack"
    else
      ops_say "window $LABEL: c834: $(basename "$3") exited $C834_RC on $(basename "$4") -- it SKIPPED work in stack mode"
    fi
  fi
}
# ---- end c834
ops_say "window $LABEL: $(printf '%s\n' "$WAVES" | grep -c . ) wave dir(s) in scope"

# c66 WINDOW SCOPE (D308; CYCLE-TIME-AUDIT target 4). The A-loops used to walk every wave ever landed (2,018 dirs on
# 2026-10-05, 1,945 of them APPLIED, 1,521 over a week ago) and re-ran the marker-less appliers on all of them every
# window; on the long tail every one of those runs is a no-op or the same SKIP line. The A-loops now take only:
#   - every wave READY and not APPLIED (A2's own set, unchanged);
#   - every wave whose APPLIED or READY marker is younger than WINDOW_SCOPE_DAYS (default 3, never below 3: A4's own
#     three-day rule must stay a subset), or that carries a delta/data file younger than that (a late correction);
#   - CARRIED, whatever its age: every wave A3 would still find unfinished work in by its own markers: a marker-bearing
#     delta file with no marker (shard appends, registry/page corrections, affiliations, memorials, documents,
#     promotions, frontier, external figures, inductions), or a *-corrections-*/*-delete-* file whose apply-shard-paths
#     ledger (<file>.PATHS.APPLIED) is missing while it holds path rows, is not complete, or is older than the file's
#     bytes (sha256). Those are exactly the waves whose rows the old loop could still land, so they keep being retried.
# What is NOT carried past N days: the three collections appliers (A1) and *-retire.json, which keep no marker; on the
# long tail they print only "applied: 0 | skipped" lines today. A wave whose late correction must land re-READYs (or
# gains a new delta file), which brings it back into scope. WINDOW_SCOPE=all restores the old full walk for one window.
# A scope that fails for any reason falls back to the full set (never fewer waves than before by accident).
WAVES_ALL="$WAVES"
if [ "${WINDOW_SCOPE:-}" != all ] && [ -n "$WAVES" ]; then
  read -r -d '' C66_SCOPE_PY <<'PY'
import sys, os, re, json, time, hashlib
N = max(3.0, float(os.environ.get("WINDOW_SCOPE_DAYS") or 3)); cut = time.time() - N * 86400
KINDS = ("characters", "units", "titles", "reigns", "shows", "rps", "awards")
def recent(p):
    try: return os.stat(p).st_mtime > cut
    except OSError: return False
def path_row(r): return isinstance(r, dict) and r.get("field") and ("." in r["field"] or "[" in r["field"])
def ledger_open(f, op):          # apply-shard-paths' own ledger_read(), plus "a file it would still open"
    L = f + ".PATHS.APPLIED"
    if os.path.exists(L):
        try: d = json.load(open(L))
        except Exception: return "ledger unreadable"
        if not d.get("complete"): return "ledger incomplete"
        if d.get("sha256") and d["sha256"] != hashlib.sha256(open(f, "rb").read()).hexdigest(): return "edited since ledger"
        return None
    try: rows = json.load(open(f))
    except Exception: return None
    if not isinstance(rows, list): return None
    if op == "corrections": return "path rows, no ledger" if any(path_row(r) for r in rows) else None
    return "delete rows, no ledger" if any(isinstance(r, dict) and r.get("field") for r in rows) else None
def why(W):
    R, A = os.path.exists(W + "/READY"), os.path.exists(W + "/APPLIED")
    if R and not A: return "ready"
    if (A and recent(W + "/APPLIED")) or (R and recent(W + "/READY")): return "recent"
    D = W + "/delta/data"
    try: names = os.listdir(D)
    except OSError: return None
    s = set(names)
    for n in names:
        if ".APPLIED" in n or n.endswith((".tmp", ".PARTIAL", ".FOLDED")): continue
        if recent(D + "/" + n): return "recent"
        if not n.endswith(".json"): continue
        m = re.match(r"^([a-z]+)-append-.+[.]json$", n)
        if m and m.group(1) in KINDS and n + ".APPLIED" not in s: return "carried"
        if n in ("registry-corrections.json", "page-corrections.json") and n + ".APPLIED" not in s: return "carried"
        if re.match(r"^(affiliations-rows-|memorials-append|documents-append|promotions-append)", n) and n + ".APPLIED" not in s: return "carried"
        if n == "memorials-retire.json" and n + ".APPLIED" not in s: return "carried"   # hook c681
        if n.startswith("essays-append") and n.endswith(".json") and n + ".APPLIED" not in s: return "carried"   # hook c108
        if re.match(r"^(venues|places)-append.*[.]json$", n) and n + ".APPLIED" not in s: return "carried"   # hook c325
        if n == "venues-corrections.json" and n + ".APPLIED" not in s: return "carried"   # hook c439
        if n == "venues-retire.json" and n + ".APPLIED" not in s: return "carried"   # hook c580
        if (n in ("frontier-rows.json", "frontier-new-rows.json", "frontier-corrections.json") or n.startswith("enrich-frontier-")) and "FRONTIER.APPLIED" not in s: return "carried"
        if n == "frontier-queue-year.json" and "FRONTIER-QUEUE-YEAR.APPLIED" not in s: return "carried"   # hook c146
        if n.startswith("external-figures-") and "EXTERNAL-FIGURES.APPLIED" not in s: return "carried"
        if n.startswith("inductions-append") and "INDUCTIONS.APPLIED" not in s: return "carried"
        if n == "shows-merge.json" and n + ".APPLIED" not in s: return "carried"   # lane SHOWMERGE2 (W1)
        if n == "wing-merge.json" and n + ".APPLIED" not in s: return "carried"   # hook c104
        if n == "pages-withdraw.json" and n + ".APPLIED" not in s: return "carried"   # hook c248
        m = re.match(r"^[a-z]+-(corrections|delete)-.+[.]json$", n)
        if m and ledger_open(D + "/" + n, m.group(1)): return "carried"
    return None
c = {"ready": 0, "recent": 0, "carried": 0}; out = []
for W in sys.stdin.read().split("\n"):
    if not W: continue
    w = why(W)
    if w: c[w] += 1; out.append(W)
sys.stdout.write("".join(x + "\n" for x in out))
sys.stderr.write(f"ready-unapplied {c['ready']}, marker or delta file within {N:g} d {c['recent']}, carried (unfinished by their own markers) {c['carried']}\n")
PY
  C66_ERR="$SCRATCH_ROOT/window$LABEL-scope.err"
  if C66_SCOPED="$(printf '%s\n' "$WAVES" | python3 -I -c "$C66_SCOPE_PY" 2> "$C66_ERR")"; then
    WAVES="$C66_SCOPED"
    ops_say "window $LABEL: A-loops scoped to $(printf '%s\n' "$WAVES" | grep -c . ) of them: $(tail -1 "$C66_ERR")"
    rm -f "$C66_ERR"
  else
    ops_say "window $LABEL: scope FAILED ($(tail -1 "$C66_ERR")) — the A-loops walk all of them, as before"
  fi
fi
ws_done scope
# ---- hook c838 (lane REGHARD2, 2026-11-20): THE ROSTER REGHARD PRE-PASS. -----------------------------
# ONE registry-validate per WINDOW, on a scratch-museum overlay that has had THIS window's own appliers and
# the next preflight's own ORDER.txt fixers -- the tree the gate actually reads -- instead of c816's
# per-wave hand-built tree, every one of whose 99 sweep hits and all four of whose live window-877 holds
# (NEFW-LF182G, FPWBK-P7, MBC-LF012C, WWA-P03, 19 more waves stacked behind them) were artefacts of what
# that tree did NOT run. scripts/ops/reghard-roster.sh carries the whole argument and the measurements.
# A wave it names is HELD in A2 below -- READY kept, nothing of it applied -- so its hard line never
# reaches the next preflight's registry-validate and never stops a cycle with the roster behind it.
# NEVER FATAL: any rc but 1, a missing script or a missing holds file holds NOTHING, and the window lands
# exactly what it would have landed before. Skipped in c634 stack mode, because that run IS this pre-pass's
# own overlay window. WINDOW_REGHARD=0 turns it off for one window.
# hook c933 (the coordinator, 2026-11-23): OFF unless WINDOW_REGHARD=1 -- eleven runs, none finished (see the hook).
C838_HOLDS=""; C838_F="$SCRATCH_ROOT/reghard-$LABEL-holds.tsv"
if [ -z "${WINDOW_STACK_ONLY:-}" ] && [ "${WINDOW_REGHARD:-0}" != 0 ] && [ -f "$OPS_DIR/reghard-roster.sh" ]; then
  C838_R="$(while IFS= read -r W; do [ -n "$W" ] && [ -f "$W/READY" ] && [ ! -f "$W/APPLIED" ] && printf '%s\n' "$W"; done <<< "$WAVES")"
  if [ -n "$(printf '%s' "$C838_R" | tr -d '[:space:]')" ]; then
    ws_t0
    ops_timed "window-step:reghard-roster" 5400 "$LOG" -- bash "$OPS_DIR/reghard-roster.sh" "$LABEL" $C838_R
    C838_RC=$?
    if [ "$C838_RC" = 1 ] && [ -s "$C838_F" ]; then
      C838_HOLDS="|$(cut -f1 "$C838_F" | grep -v '^ROSTER$' | sort -u | tr '\n' '|')"
      ops_say "window $LABEL: c838 roster pre-pass holds $(cut -f1 "$C838_F" | grep -v '^ROSTER$' | sort -u | grep -c .) wave(s); $(cut -f1 "$C838_F" | grep -c '^ROSTER$') surviving line(s) no wave claims (reported, not held)"
    else
      ops_say "window $LABEL: c838 roster pre-pass rc $C838_RC -- nothing held"
    fi
    ws_done reghard-roster
  fi
fi
# ---- end hook c838


# ==========================================================================
# A. LAND THE WAVES
# ==========================================================================

# ---- c634 (hook c634, lane D906STACK1, 2026-11-12; the Janitor's D906 (a), desk send 2026-11-12T23:45Z): STACKED PASSES.
# "A parked wave whose elder is READY is checked on top of that elder's delta as if it had landed ... if it passes it lands in
# the SAME window as the elder, applied after it." A stacked wave carries STACKED-ON (its elders, written by mark-ready.sh
# STACKED_ON). A1-A4 now run once per PASS: pass 0 is every wave as before; pass n holds the stacked waves whose deepest
# elder in this window is in pass n-1 (window-stack-layers.py), so a stacked wave's A2 land-check reads the tree with its
# elders' pages, shard rows and corrections all landed, and it is applied after them. A2 HOLDS a stacked wave whose elder
# has not APPLIED or was HELD (READY kept, line carried): an elder that fails stops its children. If the helper fails, one
# pass as before (the A2 stop still holds a child that would run before its elder). HELD_WAVES is set once, here.
HELD_WAVES="|"
C634_ALL="$WAVES"
c634_trusted() { [ -n "${WINDOW_STACK_ONLY:-}" ] && case " ${WINDOW_STACK_TRUST:-} " in *" $(basename "$1") "*) return 0 ;; esac; return 1; }
c634_elder_dir() {   # the elder's wave dir under the window's own trees (empty when none)
  local t; while IFS= read -r t; do [ -n "$t" ] && [ -d "$WORKSHOP_ROOT/$t/$1" ] && { printf '%s\n' "$WORKSHOP_ROOT/$t/$1"; return 0; }; done <<< "$WAVE_TREES"; return 1
}
if C634_LAYERS="$(printf '%s\n' "$WAVES" | grep . | ops_timed "window-step:stack-layers" 600 "-" -- python3 -I "$OPS_DIR/window-stack-layers.py" 2> "$SCRATCH_ROOT/window$LABEL-stack.err")"; then
  ops_say "window $LABEL: $(tail -1 "$SCRATCH_ROOT/window$LABEL-stack.err")"
else
  C634_LAYERS="$(printf '%s\n' "$WAVES" | grep . | sed 's/^/0\t/')"
  ops_say "window $LABEL: stacked passes FAILED ($(tail -1 "$SCRATCH_ROOT/window$LABEL-stack.err")) -- one pass, as before"
fi
C634_PASSES="$(printf '%s\n' "$C634_LAYERS" | cut -f1 | grep . | sort -n -u)"; [ -n "$C634_PASSES" ] || C634_PASSES=0
for C634_PASS in $C634_PASSES; do
WAVES="$(printf '%s\n' "$C634_LAYERS" | awk -F'\t' -v p="$C634_PASS" '$1 == p { print $2 }')"
[ "$C634_PASS" = 0 ] || ops_say "window $LABEL: stacked pass $C634_PASS: $(printf '%s\n' "$WAVES" | grep -c . ) wave(s) after their elders"
# ---- end c634 passes (open; closed after A4)
# --- A1. collection lots FIRST, so sources[].accession resolves for the rest
ws_t0
while IFS= read -r W; do
  [ -n "$W" ] || continue; ready_or_applied "$W" || continue
  [ -f "$W/delta/data/collections-rows.json" ] \
    && ops_timed "window:applier:apply-collections-rows.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-collections-rows.py" "$W" | grep -v 'appended: 0'
  [ -f "$W/delta/data/collections-append.json" ] \
    && ops_timed "window:applier:apply-collections-append.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-collections-append.py" "$MUSEUM_ROOT" "$W" 2>/dev/null | grep -iv ' 0$'
  # (2026-09-27) lot corrections too: wave-SCCW-A's 0159 rewrite was stamped APPLIED and never reached collections.json.
  # Idempotent: acts only when the live value equals `old`, and skips a stale `old`.
  [ -f "$W/delta/data/collections-corrections.json" ] \
    && ops_timed "window:applier:apply-collections-corrections.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-collections-corrections.py" "$MUSEUM_ROOT" "$W/delta/data/collections-corrections.json" | grep -v 'applied: 0 | skipped: \[\]'
done <<< "$WAVES"; true
ws_done A1-collections

# ---- c900 (hook c900, lane HIWLAND1, 2026-11-22; the coordinator's HIWLAND1 brief, JOB 2; GAVELS STANDING 11-17,
# machinery is the coordinator's). A WAVE WHOSE DELTA IS MID-REBUILD IS NEVER APPLIED AND NEVER STAMPED APPLIED.
# THE FAULT: window 893 (2026-11-22 19:50) landed wave-ACC-OWED-HIW-NWC-P02-1120 with "files copied: 0 | shard
# rows merged: 0 | served pages: 0" and stamped it APPLIED. Lane BARMINT8's rebuild of that wave had set its
# delta aside at 19:47 (rebuild-wave.sh's swap) and its builder was waiting for the heavy box -- which this
# window holds -- so delta/ was a fresh, EMPTY tree with the wave's .REBUILDING marker up beside it. The
# window's land-check passed the empty tree (5 files, none of them delta), apply-delta copied nothing, and the
# APPLIED stamp then made the 41 characters and 2 units the rebuild wrote at 20:20 unlandable: A2 skips an
# APPLIED wave and rebuild-wave.sh refuses one (exit 5). The window never read the marker every law reader
# honours (tools/coordinator-2026-09-03/rebuilding-check.sh case (a): the subject's own rebuild is always busy).
# THE FIX, three reads in A2, each a HOLD exactly like a land-check refusal (READY kept, nothing applied, the
# line carried, the wave in HELD_WAVES so A3/A4 wait with it), so the wave lands in the next window whole:
#   c900_unsettled <wave>  rc 0 (with its reason on stdout) when
#     (a) <wave>/.REBUILDING is up -- live or stale: a live one is a rebuild in flight, a stale one is a rebuild
#         that was killed between the set-aside and the restore, and either way delta/ is not a finished build;
#     (b) build/build.py is NEWER than the delta manifest the last finished rebuild wrote
#         (build/.delta-manifest-last, or scratch/ for the FA shape) -- the delta is not this build's output;
#     (c) the delta is EMPTIER than that manifest -- a BUILT or CARRIED path it lists is missing from delta/.
#     A wave with no manifest (built before rebuild-wave.sh wrote one) is judged on (a) alone, so no old wave
#     is held by this.
#   c900_fp <wave>  the delta's shape (every file's path, size and mtime, plus build.py's mtime and the marker's
#     presence), taken before the land-check; it is read again right before apply-delta and again before the
#     stamp, so a rebuild that STARTS -- or starts and finishes -- inside the window's own land-check is held too.
#   An apply that succeeded while the delta moved under it is held and NOT stamped APPLIED, with a GAP line:
#     whatever it copied was the old or a part-written tree, and the next window re-applies the finished one.
# Nothing is written, moved or removed by c900 itself; no path or row text is printed (counts and stamps only).
# KILL SWITCH: WINDOW_C900=0 in the environment turns all three reads off (the window then runs as before c900).
c900_on() { [ "${WINDOW_C900:-1}" != 0 ]; }
c900_unsettled() {   # c900_unsettled <wave dir>: rc 0 + one reason line when the delta must not be applied now
  local w="$1" m="" f b k p n=0 pid
  if [ -e "$w/.REBUILDING" ]; then
    read -r pid _ < "$w/.REBUILDING" 2>/dev/null || pid=""
    if [ -n "$pid" ] && [ -d "/proc/$pid" ]; then
      echo "its .REBUILDING marker is up (pid $pid alive): the delta is mid-rebuild"
    else
      echo "its .REBUILDING marker is up (pid ${pid:-?} gone: a killed rebuild): the delta is not a finished build"
    fi
    return 0
  fi
  for f in "$w/build/.delta-manifest-last" "$w/scratch/.delta-manifest-last"; do [ -f "$f" ] && { m="$f"; break; }; done
  [ -n "$m" ] || return 1
  b="$w/build/build.py"
  if [ -f "$b" ] && [ "$b" -nt "$m" ]; then
    echo "build/build.py ($(date -r "$b" '+%F %T')) is newer than its delta manifest ($(date -r "$m" '+%F %T')): the delta is not this build's output"
    return 0
  fi
  # RECEIPT1 (the coordinator, 2026-12-07): a landing receipt listed in the manifest (<file>.APPLIED,
  # .PATHS.APPLIED, .CORR.LANDED, .LANDED, .PARTIAL, .FOLDED, .tmp) is a record of an earlier landing, never
  # build output; its absence is not an emptier delta (one READY wave was held two windows on exactly that).
  while IFS=$'\t' read -r k p; do
    case "$p" in *.APPLIED|*.LANDED|*.PARTIAL|*.FOLDED|*.tmp) continue ;; esac
    case "$k" in BUILT|CARRIED) [ -n "$p" ] && [ ! -e "$w/delta/$p" ] && n=$((n + 1)) ;; esac
  done < "$m"
  if [ "$n" -gt 0 ]; then
    echo "its delta is emptier than its manifest ($(date -r "$m" '+%F %T')): $n listed file(s) missing from delta/"
    return 0
  fi
  return 1
}
c900_fp() {   # c900_fp <wave dir>: one md5 over the delta's file shapes, build.py's mtime and the marker's presence
  { find "$1/delta" -type f -printf '%P %s %T@\n' 2>/dev/null | LC_ALL=C sort
    stat -c '%Y' "$1/build/build.py" 2>/dev/null; [ -e "$1/.REBUILDING" ] && echo REBUILDING; } | md5sum | cut -c1-32
}
# ---- end c900 functions

# --- A2. the delta itself: pages + registry rows, once per wave
ws_t0
HELD_WAVES="${HELD_WAVES:-|}"   # c634: set once before the passes. 2026-09-22 (window 169): a wave A2 holds is held WHOLE — A3 skipped it too late, merging PCW-ROSTER-2's rows without its pages
while IFS= read -r W; do
  [ -n "$W" ] || continue
  [ -d "$W/delta" ] || continue
  [ -f "$W/APPLIED" ] && continue
  [ -f "$W/READY" ] || { echo "skip $(basename "$W"): no READY sentinel"; continue; }
  # 2026-09-22 (DZW): READY is judged at review time, and waves landing after it can change the answer (DZW's two
  # characters came to collide with MVW and GWC records landed since). Re-run land-check against the live museum
  # right before applying; a wave that is no longer clean is HELD — READY kept, nothing applied, its line carried.
  # c634 (D906 (a)): THE STOP. A stacked wave lands only after every elder it names has APPLIED and was not HELD.
  if [ -f "$W/STACKED-ON" ]; then
    C634_BAD=""
    while IFS= read -r C634_E; do
      case "$C634_E" in ''|'#'*) continue ;; esac
      C634_ED="$(c634_elder_dir "$C634_E")"
      if [ -z "$C634_ED" ] || [ ! -f "$C634_ED/APPLIED" ]; then C634_BAD="$C634_E"; break; fi
      case "$HELD_WAVES" in *"|$C634_ED|"*) C634_BAD="$C634_E"; break ;; esac
    done < "$W/STACKED-ON"
    if [ -n "$C634_BAD" ]; then
      echo "HELD $(basename "$W"): stacked on $C634_BAD, which has not landed in this window -- nothing of it lands (c634)"
      HELD_WAVES="$HELD_WAVES$W|"
      continue
    fi
  fi
  # hook c903 (lane WINFIX1, 2026-11-22; the coordinator's WINFIX1 brief JOB 1): THE SIBS STOP. Window 893 HELD
  # wave-ACC-CPW-TITLES-P11-1120 and applied its SIBS junior P12 anyway: P12 had no STACKED-ON, so the c634 stop above
  # never read it, and the window's own land-check had passed P12 only because a READY unapplied sibling is "left to
  # window order" in the window (land-check.py c809). A wave whose SIBS elder is IN THIS WINDOW (READY, unapplied when
  # the window began: window-stack-layers.py's column 3, read through stack_order.py, withdrawn elders skipped) lands
  # only after that elder has APPLIED here and was not HELD -- the same hold as c634 (READY kept, nothing applied, the
  # line carried, the wave in HELD_WAVES so A3/A4 wait with it). An elder outside the window is NOT read here (the
  # coordinator's 2026-11-21 13:45 ruling: no stacking on every unlanded SIBS elder); the land-check judges it as before.
  # KILL SWITCH: WINDOW_C903=0 (also drops column 3 in window-stack-layers.py).
  if [ "${WINDOW_C903:-1}" != 0 ]; then
    C903_BAD=""
    C903_EL="$(printf '%s\n' "$C634_LAYERS" | awk -F'\t' -v w="$W" '$2 == w { print $3; exit }')"
    for C903_ED in ${C903_EL//,/ }; do
      if [ ! -f "$C903_ED/APPLIED" ]; then C903_BAD="$C903_ED"; break; fi
      case "$HELD_WAVES" in *"|$C903_ED|"*) C903_BAD="$C903_ED"; break ;; esac
    done
    if [ -n "$C903_BAD" ]; then
      echo "HELD $(basename "$W"): its SIBS elder $(basename "$C903_BAD") is in this window and has not landed (held, or not yet applied) -- nothing of it lands (c903)"
      HELD_WAVES="$HELD_WAVES$W|"
      continue
    fi
  fi
  # hook c838: the roster pre-pass named this wave. Held exactly as a land-check refusal holds it:
  # READY kept, nothing applied, the line carried into the window log for the lane that fixes it.
  case "$C838_HOLDS" in *"|$(basename "$W")|"*)
    echo "HELD $(basename "$W"): c838 L-REGHARD roster pre-pass -- $(awk -F'\t' -v n="$(basename "$W")" '$1 == n { print $2; exit }' "$C838_F")"
    HELD_WAVES="$HELD_WAVES$W|"
    continue ;;
  esac
  # hook c900 (1 of 3): a delta mid-rebuild is never land-checked or applied; READY kept for the next window
  C900_FP=""
  if c900_on; then
    if C900_WHY="$(c900_unsettled "$W")"; then
      echo "HELD $(basename "$W"): c900 -- $C900_WHY; READY kept, nothing of it lands this window"
      HELD_WAVES="$HELD_WAVES$W|"
      continue
    fi
    C900_FP="$(c900_fp "$W")"
  fi
  if c634_trusted "$W"; then echo "c634 stack mode: $(basename "$W") trusted (READY, checked already): window land-check skipped in this scratch run"
  elif ! ops_timed "window:landcheck-per-wave" 2880 "$SCRATCH_ROOT/window$LABEL-landcheck-$(basename "$W").log" -- env LAND_CHECK_IN_WINDOW=1 SAMENAME_LETTHROUGH="${SAMENAME_LETTHROUGH:-1}" python3 -I "$OPS_DIR/land-check.py" "$W" > "$SCRATCH_ROOT/window$LABEL-landcheck-$(basename "$W").log" 2>&1; then
    echo "HELD $(basename "$W"): land-check not clean at window time — $(grep -m1 'LAND-CHECK' "$SCRATCH_ROOT/window$LABEL-landcheck-$(basename "$W").log") (log: window$LABEL-landcheck-$(basename "$W").log)"
    HELD_WAVES="$HELD_WAVES$W|"
    continue
  fi
  # hook c900 (2 of 3): the delta did not move (no rebuild began or ended) while the land-check read it
  if c900_on; then
    if C900_WHY="$(c900_unsettled "$W")" || { C900_WHY="its delta changed while the window's land-check read it"; [ "$(c900_fp "$W")" != "$C900_FP" ]; }; then
      echo "HELD $(basename "$W"): c900 -- $C900_WHY; READY kept, nothing of it lands this window"
      HELD_WAVES="$HELD_WAVES$W|"
      continue
    fi
  fi
  # SHOW MERGES, VALIDATED BEFORE THIS BATCH'S FIRST WRITE (lane SHOWMERGE2 round 2, verifier SHOWMERGEV1's W1).
  # The applier itself runs late in A3, so a merge that refuses there leaves the batch's pages, appends and
  # kept-row corrections already landed and only the merge behind. Its validation is all-or-nothing and writes
  # nothing, so it is run HERE, in A2, after the window land-check and before apply-delta -- the last point at
  # which nothing of the batch has been written. A wave it refuses is HELD WHOLE, by the same mechanism a
  # land-check refusal uses: READY kept, nothing applied, the line carried, and A3 skips it through HELD_WAVES.
  # Read-only, and inert for a wave with no shows-merge.json. --check accepts an `into` this wave only MINTS,
  # because its shows-append has not landed yet; the applier in A3 demands a LIVE `into` (R1), which the appends
  # above it make true.
  if [ -f "$W/delta/data/shows-merge.json" ] && [ ! -f "$W/delta/data/shows-merge.json.APPLIED" ]; then
    if ! ops_timed "window:shows-merge-precheck" 900 "$SCRATCH_ROOT/window$LABEL.log" -- python3 -I "$FIXERS_DIR/apply-shows-merge.py" "$W" --check > "$SCRATCH_ROOT/window$LABEL-showsmerge-$(basename "$W").log" 2>&1; then
      echo "HELD $(basename "$W"): its shows-merge.json is refused by the merge applier's own --check — $(grep -m1 'PROBLEM shows-merge' "$SCRATCH_ROOT/window$LABEL-showsmerge-$(basename "$W").log") (log: window$LABEL-showsmerge-$(basename "$W").log); READY kept, nothing of it lands this window"
      HELD_WAVES="$HELD_WAVES$W|"
      continue
    fi
  fi
  echo "== applying $(basename "$W")"
  # 2026-09-20: the fold — the lane's allows/denies enter the main ledger the moment its wave is applied.
  # 2026-09-26 (window 190): an apply-delta REFUSAL left READY and A3 still landed the wave's rows — E5C-CSWA-1990's
  # 50 tenure corrections and its documents row went in without its page or its mints. A refused wave is HELD WHOLE.
  if ops_timed "window:apply-delta-per-wave" 300 "$SCRATCH_ROOT/window$LABEL.log" -- python3 -I "$OPS_DIR/apply-delta.py" "$W"; then
    # hook c900 (3 of 3): never stamp APPLIED on a delta that moved while it was being applied
    if c900_on && { C900_WHY="$(c900_unsettled "$W")" || { C900_WHY="its delta changed while apply-delta read it"; [ "$(c900_fp "$W")" != "$C900_FP" ]; }; }; then
      echo "HELD $(basename "$W"): c900 GAP -- $C900_WHY; apply-delta ran but the wave is NOT stamped APPLIED (READY kept): the next window re-applies its finished delta"
      HELD_WAVES="$HELD_WAVES$W|"
      continue
    fi
    date > "$W/APPLIED" && ops_timed "window:applier:fold-privacy-fragment.py" 900 "-" -- python3 -I "$FIXERS_DIR/fold-privacy-fragment.py" "$W"
    # D998 a: the ONLY line that names a wave to the same-name review-list step (B0). It sits inside the branch reached only after apply-delta
    # succeeded and the c900 check passed, and A2 skips a wave whose APPLIED stamp already stood, so the stamp is the one written now.
    [ -f "$W/APPLIED" ] && SN_APPLIED="${SN_APPLIED:-}$(basename "$W") "
  else
    echo "HELD $(basename "$W"): apply-delta refused — nothing of it lands this window"
    HELD_WAVES="$HELD_WAVES$W|"
  fi
done <<< "$WAVES"; true
ws_done A2-delta

# --- A3. per-kind appliers each wave may carry, once per FILE (marker beside it)
ws_t0
while IFS= read -r W; do
  [ -n "$W" ] || continue; ready_or_applied "$W" || continue
  case "$HELD_WAVES" in *"|$W|"*) continue ;; esac   # held in A2: its rows wait for the window that lands its pages
  D="$W/delta/data"; [ -d "$D" ] || continue

  # shard row appends: <kind>-append-<wing>.json
  for f in "$D"/*-append-*.json; do
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    case "$(basename "$f")" in
      characters-append-*|units-append-*|titles-append-*|reigns-append-*|shows-append-*|rps-append-*|awards-append-*)
        ops_timed "window:applier:apply-shard-append.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-shard-append.py" "$f" && date > "$f.APPLIED" ;;
    esac
  done

  # registry corrections
  c="$D/registry-corrections.json"
  if [ -f "$c" ] && [ ! -f "$c.APPLIED" ]; then
    ops_timed "window:applier:apply-corrections.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-corrections.py" "$c" && date > "$c.APPLIED"
  fi

  # affiliation edges
  for f in "$D"/affiliations-rows-*.json; do
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    ops_timed "window:applier:apply-affiliation-rows.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-affiliation-rows.py" "$f" && date > "$f.APPLIED"
  done

  # memorial register rows (2026-09-22: no applier existed — COORD-MEMORIAL-DORAN's memorial sat unapplied from 19 Sep)
  for f in "$D"/memorials-append*.json; do
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    ops_timed "window:applier:apply-memorials-append.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-memorials-append.py" "$f" && date > "$f.APPLIED"
  done

  # a memorial WITHDRAWN by a ruling (hook c681, 2026-11-16; the Janitor's D783 of 2026-10-29 carried out by GAVELS row
  # 1000; card parks-memorial-withdraw-1116): {id, page, page_sha256, forward_to?, keep?, ruling, reason}. The generated
  # page and the register row are set aside in the workshop byte for byte FIRST, then the page leaves the tree and the
  # row leaves data/memorials.json, so the memorial can go back verbatim if the evidence ever arrives. After the appends
  # (a wave that appends one memorial row and withdraws another works); refused whole on any bad row, and a row whose
  # keep[] record or served page has gone refuses too; stamped per FILE like them.
  for f in "$D"/memorials-retire.json; do
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    ops_timed "window:applier:apply-memorials-retire.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-memorials-retire.py" "$f" && date > "$f.APPLIED"
  done

  # the Essays register (hook c108, 2026-10-07; CURATION.md v129, the Janitor's D142 + D169): outside, human-written
  # work, linked (live) or served (dead); refused whole on any bad row, never changes a row already on file
  for f in "$D"/essays-append*.json; do
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    ops_timed "window:applier:apply-essays-append.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-essays-append.py" "$f" && date > "$f.APPLIED"
  done

  # the venues registries (hook c325, 2026-10-12; the Janitor's venues ask, board card venues-clean-data): data/places.json and
  # data/venues.json (hook c321, section 8g of the validator). Places FIRST: a venue row's `place` must resolve. One applier for
  # both, chosen by the file's name; append-only by id, refused whole on any bad or conflicting row, stamped per FILE like essays.
  for f in "$D"/places-append*.json; do
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    ops_timed "window:applier:apply-venues-append.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-venues-append.py" "$f" && date > "$f.APPLIED"
  done
  for f in "$D"/venues-append*.json; do
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    ops_timed "window:applier:apply-venues-append.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-venues-append.py" "$f" && date > "$f.APPLIED"
  done

  # venue rows already on file: an aka (or a note) added by a correction (hook c439, 2026-10-21; board card
  # venue-aka-corrections-applier). apply-venues-append.py refuses any change to a row on file, so this is the one door:
  # {id, field aka|notes, old, new, evidence}, refused whole on a stale `old`, stamped per FILE like the appends. The bare
  # name only: a -<x> suffix belongs to the *-corrections-* readers above and below.
  for f in "$D"/venues-corrections.json; do
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    ops_timed "window:applier:apply-venues-corrections.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-venues-corrections.py" "$f" && date > "$f.APPLIED"
  done

  # a venue TWIN retired into its survivor (hook c580, 2026-11-03; board card venue-retire-machinery-1103): {id, into, note,
  # era?}; the shard shows' venue_id/venue_ids repointed, the retired name and akas folded into the survivor's aka, the row
  # removed and its id forwarded in data/aliases.json. After the appends and corrections (a survivor minted or corrected in
  # the same wave works); refused whole on any bad row, stamped per FILE like them.
  for f in "$D"/venues-retire.json; do
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    ops_timed "window:applier:apply-venues-retire.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-venues-retire.py" "$f" && date > "$f.APPLIED"
  done

  # frontier rows + enrichments
  if { [ -f "$D"/frontier-rows.json ] || [ -f "$D"/frontier-new-rows.json ] || [ -f "$D"/frontier-corrections.json ] || compgen -G "$D/enrich-frontier-*.json" >/dev/null; } && [ ! -f "$D/FRONTIER.APPLIED" ]; then  # 2026-09-27 J38c: one test per file (a multi-file ls failed if any was absent)
    ops_timed "window:applier:apply-frontier.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-frontier.py" "$D" && date > "$D/FRONTIER.APPLIED"
  fi

  # the frontier's queue-year sort key (hook c146, 2026-10-08): queue_year / queue_year_basis and NOTHING else — not
  # notes, not the frontier log, not evidence_count, which is why this is not apply-frontier.py's job (that applier
  # appends an evidence note per item, and this delta carries no evidence about any fed, only the key the served
  # /frontier.html sorts on). scripts/fixers/fix-frontier-queue-year.py keeps the fields fresh between waves.
  if [ -f "$D"/frontier-queue-year.json ] && [ ! -f "$D/FRONTIER-QUEUE-YEAR.APPLIED" ]; then
    ops_timed "window:applier:apply-frontier-queue-year.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-frontier-queue-year.py" "$D" --write && date > "$D/FRONTIER-QUEUE-YEAR.APPLIED"
  fi

  # external figures
  if ls "$D"/external-figures-*.json >/dev/null 2>&1 && [ ! -f "$D/EXTERNAL-FIGURES.APPLIED" ]; then
    ops_timed "window:applier:apply-external-figures.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-external-figures.py" "$MUSEUM_ROOT" "$W" && date > "$D/EXTERNAL-FIGURES.APPLIED"
  fi

  # hall-of-fame inductions
  if ls "$D"/inductions-append*.json >/dev/null 2>&1 && [ ! -f "$D/INDUCTIONS.APPLIED" ]; then
    ops_timed "window:applier:apply-inductions.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-inductions.py" "$MUSEUM_ROOT" "$W" && date > "$D/INDUCTIONS.APPLIED"
  fi

  # page corrections (byte-matched, unique-occurrence) + the doc class they imply
  f="$D/page-corrections.json"
  if [ -f "$f" ] && [ ! -f "$f.APPLIED" ]; then
    ops_timed "window:applier:apply-page-corrections.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-page-corrections.py" "$f" \
      && { ops_timed "window:applier:apply-docclass-to-registry.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-docclass-to-registry.py" "$f"; date > "$f.APPLIED"; }
  fi

  # served-document rows (structured source block, the Janitor 2026-09-13)
  for f in "$D"/documents-append*.json; do   # 2026-09-26: the unsuffixed documents-append.json too (F1, preflight 186)
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    ops_timed "window:applier:apply-documents-append.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-documents-append.py" "$f" && date > "$f.APPLIED"
  done

  # promotion rows
  for f in "$D"/promotions-append*.json; do
    [ -f "$f" ] || continue; [ -f "$f.APPLIED" ] && continue
    ops_timed "window:applier:apply-promotions-append.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-promotions-append.py" "$f" && date > "$f.APPLIED"
  done

  # indexed-path shard corrections, sub-element deletes, record retirements
  for f in "$D"/*-retire.json "$D"/*-delete-*.json "$D"/*-corrections-*.json; do
    [ -f "$f" ] || continue
    c834_applier "window:applier:apply-shard-paths.py" 900 "$FIXERS_DIR/apply-shard-paths.py" "$W"   # c834: --fail-on-skip in stack mode only
    break
  done

  # SHOW MERGES (lane SHOWMERGE2, 2026-12-19/20; the Janitor's ruling of 2026-12-19, MULTI-PART SHOWS READ AS
  # ONE PAGE (OPTION A), under which the nights filed as two or more show records differing only by a part number
  # are merged to one record a night). ONE {id, into, reason} row per night, and ONE tool that re-points every
  # reference, folds the retired row's page, matches and appearances onto the kept row, writes the forward in
  # data/aliases.json and THEN calls apply-shard-paths.py to remove the row and record the retired id -- so a
  # retire can never ship without its forward and nothing dangles between the two. AFTER the shard appends, the
  # registry corrections and the *-corrections-*/*-retire/*-delete loop above (a kept row this wave mints or
  # corrects is live by now, which is what lets the applier demand a LIVE `into`), before the wing merge and
  # before A4. Refused whole on any bad row (nothing written); stamped per FILE like them. A batch whose merge
  # would refuse never reaches here: the pre-pass at the top of this loop skipped it before its first write.
  f="$D/shows-merge.json"
  if [ -f "$f" ] && [ ! -f "$f.APPLIED" ]; then
    ops_timed "window:applier:apply-shows-merge.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-shows-merge.py" "$W" && date > "$f.APPLIED"
  fi

  # wing merges (hook c104, 2026-10-06; the Janitor's D413): one wing into another, AFTER the shard and path appliers above
  # (the wave's own tenure corrections land first: the applier moves only characters/units that already name the surviving
  # wing), before A4 and before any build. Refused whole on any problem (nothing written); stamped once landed.
  f="$D/wing-merge.json"
  if [ -f "$f" ] && [ ! -f "$f.APPLIED" ]; then
    ops_timed "window:applier:apply-wing-merge.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-wing-merge.py" "$W" && date > "$f.APPLIED"
  fi

  # page withdrawals (hook c248, 2026-10-10; GAVELS 2026-10-10, the IWA is living: a living promotion's own pages leave the
  # live site): AFTER the shard and path appliers (a wave's <kind>-retire rows for a withdrawn page's records land first) and
  # the wing merge, before A4 and before any build. The page is kept in the workshop's collect-never-serve/, its documents row
  # goes; refused whole on any problem (nothing written); stamped once landed.
  f="$D/pages-withdraw.json"
  if [ -f "$f" ] && [ ! -f "$f.APPLIED" ]; then
    ops_timed "window:applier:apply-pages-withdraw.py" 900 "-" -- python3 -I "$FIXERS_DIR/apply-pages-withdraw.py" "$W" && date > "$f.APPLIED"
  fi
done <<< "$WAVES"; true
ws_done A3-appliers

# --- A4. character corrections for the waves this window landed and the waves touched in the last three days
# hook c462 (lane WINA4, 2026-10-22; the hole lane KINSEYLAND found). THE MARKER WAS PICKED READY-LAST:
#   `m=""; [ -f APPLIED ] && m="$W/APPLIED"; [ -f READY ] && m="$W/READY"` read a LANDED wave (both markers present) by
#   its READY date, so a wave that sat READY more than three days before a window could land it failed its own freshness
#   test in the very window that stamped it APPLIED -- and in every window after, since READY only ever got older. Its
#   plain-field *-corrections-*.json rows (a path row goes through A3's apply-shard-paths.py, which keeps its own
#   ledger) were dropped in silence and nothing read them again: wave-COORD-DORAN-RESTORE sat READY from 2026-09-23
#   until window 225 landed it on 10-01, and the identity merge the Janitor had ruled on 09-22 never applied.
#   A4 now reads the NEWEST of the two markers AND of the wave's own *-corrections-*.json files, so every wave THIS
#   window landed is due a pass (A2 writes APPLIED with `date`), and so is a correction file dropped into an older wave.
#   It stays a strict SUBSET of the c66 WINDOW SCOPE above, which carries a wave on either marker's mtime or on any
#   recent delta file: nothing can come due here that the scope did not already keep in the walk.
a4_due() {            # due a pass while the NEWEST of its markers and correction files is younger than three days
  local W="$1" p
  for p in "$W/APPLIED" "$W/READY" "$W"/delta/data/*-corrections-*.json; do
    [ -f "$p" ] && [ -n "$(find "$p" -mtime -3 2>/dev/null)" ] && return 0
  done
  return 1
}
# ---- end c462 (A4 reads the newest of the markers and the correction files)
ws_t0
while IFS= read -r W; do
  [ -n "$W" ] || continue
  case "$HELD_WAVES" in *"|$W|"*) continue ;; esac   # 2026-09-26: a held wave's corrections wait with it
  ls "$W"/delta/data/*-corrections-*.json >/dev/null 2>&1 || continue
  a4_due "$W" || continue
  c834_applier "window:applier:apply-characters-corrections.py" 900 "$FIXERS_DIR/apply-characters-corrections.py" "$W"   # c834: --fail-on-skip in stack mode only
done <<< "$WAVES"; true
ws_done A4-corrections
done   # c634: end of the stacked passes
WAVES="$C634_ALL"
if [ -n "${WINDOW_STACK_ONLY:-}" ]; then
  ops_say "window $LABEL: c634 stack mode: A done, B skipped"
  if [ "$C834_RED" != 0 ]; then   # c834: a skip in stack mode is a stack that was never really built
    ops_say "window $LABEL: c834: an applier SKIPPED work in this stacked run -- REFUSED; the stack did not land as it would land"
    exit 3
  fi
  exit 0
fi

# ==========================================================================
# B. THE STANDING WINDOW FIXERS (the one durable list)
# ==========================================================================

# B0. D998 a (the Janitor, 2026-11-26, GAVELS 1053; lane SAMELAND1; round 9: NOTHING IS WRITTEN ON ANY RECORD): the listing half of the
# same-name let-through. land-check.py's identity guard lets a wave land whose only same-name collisions are in OTHER wings, on the name
# alone, and that the gate passes, and leaves the pairs in SCRATCH_ROOT/samename-letthrough/<wave>.tsv. This step appends one row per pair
# to the workshop review list desk/samename-review.tsv (not museum data) and writes nothing else, anywhere. NOT FATAL, like every
# window step, but a non-zero exit is said loudly: rc 3 = a hand-over row was malformed and skipped, rc 4 = a claim or the list write
# failed (the hand-over files stay and the next window picks them up). SAMENAME_LETTHROUGH=0: no-op.
if [ "${SAMENAME_LETTHROUGH:-1}" != 0 ]; then
  ws_t0
  if [ -f "$FIXERS_DIR/samename-review-list.py" ]; then
    ops_timed "window-step:B0:samename-review-list.py" 300 "$SCRATCH_ROOT/window$LABEL.log" -- env SAMENAME_LETTHROUGH="${SAMENAME_LETTHROUGH:-1}" python3 -I "$FIXERS_DIR/samename-review-list.py" --window "$LABEL" --applied "${SN_APPLIED:-}" 2>&1 | tail -2
    SN_RC=${PIPESTATUS[0]}
    [ "$SN_RC" != 0 ] && ops_say "window $LABEL: D998 a: samename-review-list.py exited $SN_RC -- same-name pairs of landed waves may be unlisted; the hand-over files are kept and the next window retries (rc 3: a malformed row skipped; rc 4: a claim or the list write failed; 124/137: timed out)"
  else
    ops_say "window $LABEL: D998 a: MISSING step samename-review-list.py -- landed waves' same-name pairs are NOT listed"
  fi
  ws_done B0:samename-review-list.py
fi

# B1. shape guards (gate-facing)
fx preflight126-fixes.py        # appearances 'character'->'who'; string show dates; _unassigned refile
fx fix-stub-shows.py
fx fix-matches-shape.py
fx fix-end-how.py
fx fix-still-champion-untrue.py   # REIGNEND1: and take back the claim where a later reign of the same title stands
fx fix-identity-unknown-ids.py
fx sort-reigns-by-date.py
fx strip-audit-claims.py
fx fix-empty-evidence.py
fx refile-unassigned.py

# B2. privacy guards
fx widen-persona-allows.py      # page/wing allows for record personas -> generated surfaces
fx scrub-registry-privacy.py
fx fix-visibility-gated.py
fx fix-gyeah-aka.py

# B3. frontier
# J1 (lane LEADROUTE3, 2026-12-10): THE LEAD ROUTE'S STAGED INTAKE FILES FILE THEMSELVES. lead-route.py's
# intake verb (GAVELS 1106, ONE FUNNEL FOR EVERY LEAD) ends by printing that its rows are filed by the one
# door "in the window" -- and nothing scheduled that door for them, so three files (14, 33 and 4 new rows)
# sat waiting for a hand on 2026-12-10. This step is the schedule. It files nothing itself: it hands each
# unfiled intake file to add-frontier-rows.py below, one call per file, and marks a filed file so it is
# never filed twice. It runs FIRST so the rows it files and the waves' own candidates land in one window.
fx file-lead-route-intake.py               # staged lead-route intake files, through the one door
fx add-frontier-rows.py                    # candidates waves file that no applier appends
fx fix-frontier-held-on-promotion.py       # rows a held wing's own claim names read 'held'

# B4. character merges (the Janitor 2026-09-10: an original is ONE record across
#     promotions, oldest survives) and the repairs that follow a merge
fx merge-batch.py --limit 80
fx repair-merge-prefix.py
fx repair-merge-prefix-2.py
fx repair-merge-prefix-3.py
# 2026-10-08: the merge pass above can leave a survivor's identity naming its retired partner (preflight 348 stopped on three);
# resolve them here, in the same window, not only at the next preflight.
fx fix-identity-unknown-ids.py
fx repoint-retired.py

# B5. document formatting (the Janitor 2026-09-08 / 09-12): reflow hard-wrapped
#     prose, then collapse <br>+newline, which doubled every wrapped line
#     under pre-wrap. The repo's own reflow runs always; the two workshop
#     passes run only where that workshop exists.
ws_t0
ops_timed "window-step:B:reflow-period-docs.mjs" 1260 "$SCRATCH_ROOT/window$LABEL.log" -- node scripts/reflow-period-docs.mjs --write --class prose 2>&1 | tail -1
ws_done B:reflow-period-docs.mjs
for extra in reflow-mixed-docs.mjs reflow-br-pass.mjs; do
  p="$WORKSHOP_ROOT/desk/doc-formatting-2026-09-08/$extra"
  ws_t0
  [ -f "$p" ] && ops_timed "window-step:B:$extra" 1260 "$SCRATCH_ROOT/window$LABEL.log" -- node "$p" --write 2>&1 | tail -1
  ws_done "B:$extra"
done; true
fx fix-br-newline.py
fx fix-script-anchors.py        # inline <script> data must never be entity-linked

# B6. registry + page hygiene
fx gen-wing-index.py
fx fix-content-notice.py        # every served document carries the notice template
fx fix-nwwf-lot.py
fx stale-captions.py            # report only
fx harvest-served-links.py      # outbound links on held pages -> the fetch queues

ops_say "window-step total $(( $(date +%s) - WS_START ))"
ops_say "== window $LABEL done =="
