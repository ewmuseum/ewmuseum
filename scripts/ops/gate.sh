#!/usr/bin/env bash
# GATE — runs the canonical gate under the locale the commit will use.
#
#     scripts/ops/gate.sh [label]
#
# This is a THIN WRAPPER. The gate itself is scripts/gate.sh and stays the one
# sanctioned implementation: it runs the chain, strips the regen's trailing
# whitespace from the HTML this commit touches, and writes the green stamp
# ($GITDIR/gate-ok) that .git/hooks/pre-commit compares against a fresh digest
# of the tree. Nothing here re-implements any of that, and nothing here may:
# hand-rolling a gate check is prohibited (GAVELS 2026-08-30, gate guardrails),
# as is --no-verify.
#
# What the wrapper adds is exactly two things:
#   * LC_ALL=C, because the pre-commit digest sorts the file list and a gate and
#     its commit must share a locale or the stamp will never match;
#   * a log and a GATE_RC line for the cycle to read.
#
# Exit code is the gate's own. Green (0) means a stamp was written and a commit
# of THIS EXACT content will pass the hook; anything else means no stamp exists
# and commits are blocked, which is the correct outcome.
set -u
. "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

# ---- THE HEAVY-BOX LOCK (hook c808, lane LCSCALE1, 2026-11-19): one heavy run on the box at a time, whoever started
# it -- this gate, a lane's overlay window, a land-check (the scaled copy takes the same lock) or a proof. Taken once,
# blocking, on fd 237 (fd 9 is heavy-run.sh own slot lock and gets closed), held for this wrapper's whole life; the kernel releases it when the process exits. Skipped when
# HEAVY_BOX_LOCK_HELD=1 says a caller up the tree holds it (a second take of the same file is a separate lock and would
# deadlock the holder against itself), and exported so the gate's own children skip it. It is taken AFTER the cycle
# lock, which is the order every path here uses: no holder of heavy-box ever waits for cycle.lock.
if [ "${HEAVY_BOX_LOCK_HELD:-0}" != 1 ]; then
  exec 237>"${WORKSHOP_ROOT:-$(dirname "$MUSEUM_ROOT")/archive}/ops-scratch/heavy-box.lock" || true
  flock -w 10800 237 || echo "heavy-box: wait over 3 h, gate runs unlocked" >&2   # bounded, coordinator 2026-11-19
fi
export HEAVY_BOX_LOCK_HELD=1

# BOUNDS (lane WATCHDOG1, 2026-11-19): the canonical gate runs under a measured bound and so does
# every npm step inside it (scripts/gate.sh's gate_step). A timeout is a RED GATE -- no stamp, the
# cycle's red handler takes it -- with one STEP-TIMEOUT line in the gate log and desk/WATCHDOG.log.
. "${STEP_LIMITS_SH:-$(dirname "${BASH_SOURCE[0]}")/step-limits.sh}"

LABEL="${1:-$(date -u +%Y%m%d-%H%M%S)}"
LOG="$SCRATCH_ROOT/gate$LABEL.log"

# ---- THE CYCLE LOCK (hook c805, lane CYCLELOCK2, 2026-11-19) -------------
# This driver writes the museum tree, so it holds SCRATCH_ROOT/cycle.lock for its whole life: the one
# take, in scripts/ops/_common.sh. Until c805 a by-hand `bash scripts/ops/gate.sh` held nothing while it ran the
# canonical gate over the whole tree, and busy-lock.sh's `cycle` scope read FREE.
# Inside a cycle the lock is already held above this run and the helper runs straight on, so nothing
# about a cycle changes. By hand, while a cycle or another driver holds it, this run REFUSES at once
# (rc 75) instead of writing under it -- a held lock, which is what busy-lock.sh's `cycle` scope asks
# for. Its /proc sweep for driver names stays live all the same: cycle.lock.ARMED is deliberately NOT
# written while a bare `npm run gate` (museum/scripts/gate.sh) still holds no lock of its own.
ops_cycle_lock_take "gate $LABEL" || exit $?

cd "$MUSEUM_ROOT" || exit 1
ops_say "gate $LABEL: running the canonical gate (scripts/gate.sh) under LC_ALL=C"
LC_ALL=C ops_timed "cycle:gate" 11160 "$LOG" -- npm run gate > "$LOG" 2>&1
RC=$?
ops_rc_line GATE "$RC" "$LOG"

if [ "$RC" -eq 0 ]; then
  ops_say "GATE $LABEL GREEN — $(grep 'GATE-GREEN' "$LOG" | tail -1)"
else
  ops_say "GATE $LABEL RED (GATE_RC=$RC) — no stamp written, commits blocked. Log: $LOG"
  grep -E '✗|PRIVACY-FAIL|GATE-RED' "$LOG" | head -20
fi
exit $RC
