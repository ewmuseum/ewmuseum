#!/usr/bin/env bash
# PREFLIGHT — the standing fixers, then the regen chain, then the registry check.
#
#     scripts/ops/preflight.sh [label] [extra-fixer.py ...]
#     scripts/ops/preflight.sh --fixers-only        (npm run fixers)
#
# Runs, in this order:
#   1. every fixer named in scripts/fixers/ORDER.txt, in that order
#   2. any extra one-off fixers passed on the command line
#   3. build:data -> stats -> worker:headers -> the data validators (the gate runs the
#      full invariant-2 chain and check; PREFLIGHT-DEDUPE 2026-10-02)
#
# --fixers-only stops after step 1: the standing fixers and nothing else.
#
# Writes $SCRATCH_ROOT/preflight<label>.log and records PREFLIGHT_RC as its own
# line in that log (invariant 12: the real exit code, captured immediately after
# the command and never after a pipe). Exit 0 means the log is CLEAN — no ✗, no
# traceback — which is the only state from which the gate should be launched.
#
# Preflight is deliberately allowed to change the tree; the gate that follows is
# not. Nothing here commits, publishes or pushes.
set -u
. "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
# BOUNDS (lane WATCHDOG1, 2026-11-19): every fixer and every regen/validator step below runs through
# ops_timed, bounded at its own measured limit (step-limits.tsv; a fixer with no history falls back to the
# 540 s that 3 x the p99 of all 71,416 measured fixer runs gives). A timed-out fixer writes a STEP-TIMEOUT
# line into this preflight's log, and the NOT-CLEAN grep below counts that line, so the preflight goes RED
# and the cycle stops before the gate: a fixer that hangs is never a silent skip.
. "${STEP_LIMITS_SH:-$(dirname "${BASH_SOURCE[0]}")/step-limits.sh}"

FIXERS_ONLY=0
if [ "${1:-}" = "--fixers-only" ]; then FIXERS_ONLY=1; shift; fi
# --- GATE TIERS (hook c756, lane GATETIER1) ---
# TWO TIERS (GAVELS 2026-11-17, as scripts/gate.sh carries it). scripts/ops/tier-mode.sh decides, from the one stamp,
# whether this is a CYCLE run or the WEEKLY FULL run; `--full` (either side of --fixers-only) or TIER_FULL=1 forces a
# full run, and --full is taken off the argument list so it is never read as a one-off fixer path. On a cycle run the
# fixers named in scripts/fixers/WEEKLY.txt are skipped, each with its own log line, and so is the WEEKLY step-3
# validator; everything not named there runs, so a new or unclear fixer is per-cycle by default.
if [ "${1:-}" = "--full" ]; then TIER_FULL=1; shift; fi
if [ "${1:-}" = "--fixers-only" ]; then FIXERS_ONLY=1; shift; fi
. "$(dirname "${BASH_SOURCE[0]}")/tier-mode.sh"
tier_mode
export TIER_MODE TIER_REASON   # hook c787 (lane PREFLIGHTINC1): a fixer may read the tier it runs in
# --- end (hook c756, lane GATETIER1) ---
LABEL="${1:-$(date -u +%Y%m%d-%H%M%S)}"
[ $# -gt 0 ] && shift
LOG="$SCRATCH_ROOT/preflight$LABEL.log"
TOLOG="$LOG.steptimeouts"   # WATCHDOG1: STEP-TIMEOUT lines from the fixer pass, which runs before $LOG exists
SOFTLOG="$LOG.softtimeouts"  # PREFLT890 (2026-11-22): the same lines for a TIMEOUT-SOFT fixer -- NOT counted
SOFTSTATE="$WORKSHOP_ROOT/ops-scratch/preflight-soft-timeouts.tsv"
# A TIMED-OUT FIXER THAT CHANGED NOTHING IS NOT AN UNCLEAN TREE (lane PREFLT890, 2026-11-22; cycle 890 stopped on
# apply-documents-missing.py's 300 s kill with 23 READY waves behind it, having changed nothing: that fixer writes
# documents.json once, with one json.dump after its loop). scripts/fixers/TIMEOUT-SOFT.txt names the fixers whose
# every write is one end-of-run dump, so a kill cannot leave a half-written tree; their STEP-TIMEOUT line is logged
# and owed to the next cycle instead of counted. WATCHDOG1's rule stands: the line is printed, it is in
# $STEP_WATCHDOG_LOG, and the ${PREFLIGHT_SOFT_STRIKES:-2}nd CONSECUTIVE timeout of one fixer counts RED.
timeout_soft() { [ -f "$FIXERS_DIR/TIMEOUT-SOFT.txt" ] && grep -qxF "$1" "$FIXERS_DIR/TIMEOUT-SOFT.txt"; }
soft_count() { [ -f "$SOFTSTATE" ] || { echo 0; return; }; awk -F'\t' -v f="$1" '$1==f{c=$2+0} END{print c+0}' "$SOFTSTATE"; }
soft_set() {
  local t="$SOFTSTATE.$$"
  { [ -f "$SOFTSTATE" ] && awk -F'\t' -v f="$1" '$1!=f' "$SOFTSTATE"; printf '%s\t%s\n' "$1" "$2"; } > "$t" 2>/dev/null \
    && mv "$t" "$SOFTSTATE" 2>/dev/null || rm -f "$t" 2>/dev/null
}
: > "$TOLOG" 2>/dev/null || true

# ---- THE CYCLE LOCK (hook c805, lane CYCLELOCK2, 2026-11-19) -------------
# This driver writes the museum tree, so it holds SCRATCH_ROOT/cycle.lock for its whole life: the one
# take, in scripts/ops/_common.sh. Preflight runs every standing fixer and the regen chain, which is the widest
# write the machinery makes; a by-hand `npm run preflight` or `npm run fixers` held nothing until c805.
# Inside a cycle the lock is already held above this run and the helper runs straight on, so nothing
# about a cycle changes. By hand, while a cycle or another driver holds it, this run REFUSES at once
# (rc 75) instead of writing under it -- a held lock, which is what busy-lock.sh's `cycle` scope asks
# for. Its /proc sweep for driver names stays live all the same: cycle.lock.ARMED is deliberately NOT
# written while a bare `npm run gate` (museum/scripts/gate.sh) still holds no lock of its own.
ops_cycle_lock_take "preflight $LABEL" || exit $?

ops_say "preflight $LABEL: museum=$MUSEUM_ROOT workshop=$WORKSHOP_ROOT"

# ---- 1. the standing fixers, in ORDER.txt order --------------------------
ran=0 missing=0 weekly=0   # weekly: skipped on a cycle run (hook c756)
while IFS= read -r f; do
  case "$f" in ''|'#'*) continue ;; esac
  # hook c756 (gate tiers): a WEEKLY.txt fixer is skipped on a cycle run, with its own log line naming it.
  if tier_weekly "$f"; then ops_say "fixer $f skipped weekly"; weekly=$((weekly + 1)); continue; fi
  if [ -f "$FIXERS_DIR/$f" ]; then
    # c58 fixer-time (D308): wall seconds and rc per fixer, appended to the workshop timing file (never fatal).
    # $LOG is truncated by step 3's regen chain, so a fixer's STEP-TIMEOUT line goes to $TOLOG beside it
    # and the NOT-CLEAN check below reads both.
    # PREFLT890: a TIMEOUT-SOFT fixer's kill line goes to $SOFTLOG and is owed, not counted (see TOLOG above).
    c58_tl="$TOLOG"; timeout_soft "$f" && c58_tl="$SOFTLOG"
    c58_t0=$(date +%s); ops_timed "preflight-fixer:$f" 540 "$c58_tl" -- python3 -I "$FIXERS_DIR/$f"; c58_rc=$?
    if { [ $c58_rc -eq 124 ] || [ $c58_rc -eq 137 ]; } && timeout_soft "$f"; then
      c58_sc=$(( $(soft_count "$f") + 1 )); soft_set "$f" "$c58_sc"
      if [ "$c58_sc" -ge "${PREFLIGHT_SOFT_STRIKES:-2}" ]; then
        printf '%s\n' "$(date -u +%FT%TZ) STEP-TIMEOUT preflight-fixer:$f timed out in $c58_sc CONSECUTIVE cycles (TIMEOUT-SOFT allows $(( ${PREFLIGHT_SOFT_STRIKES:-2} - 1 ))): counted" >> "$TOLOG"
        ops_say "fixer $f: timeout number $c58_sc in a row — counted RED"
      else
        ops_say "fixer $f timed out and is TIMEOUT-SOFT (one end-of-run write, so the kill left the tree unchanged): logged, owed to the next cycle, strike $c58_sc of ${PREFLIGHT_SOFT_STRIKES:-2}"
      fi
    elif [ $c58_rc -eq 0 ] && timeout_soft "$f"; then soft_set "$f" 0; fi
    [ $c58_rc -eq 0 ] || ops_say "fixer $f exited non-zero (continuing — fixers are advisory)"
    printf '%s\t%s\t%s\t%s\n' "$LABEL" "$f" "$(( $(date +%s) - c58_t0 ))" "$c58_rc" >> "$WORKSHOP_ROOT/ops-scratch/preflight-fixer-times.tsv" 2>/dev/null || true
    ran=$((ran + 1))
  else
    ops_say "MISSING fixer $f"
    missing=$((missing + 1))
  fi
done < "$FIXERS_DIR/ORDER.txt"
ops_say "preflight $LABEL: $ran standing fixer(s) run, $missing missing, $weekly skipped weekly (tier $TIER_MODE)"
[ "$FIXERS_ONLY" -eq 1 ] && { ops_say "--fixers-only: stopping before the regen chain"; exit 0; }

# ---- 2. one-off fixers the caller passed ---------------------------------
for f in "$@"; do
  [ -f "$f" ] || { ops_say "MISSING one-off fixer $f"; continue; }
  ops_timed "preflight-fixer:$(basename "$f")" 540 "$TOLOG" -- python3 -I "$f" \
    || ops_say "one-off fixer $f exited non-zero (continuing)"
done

# ---- 3. the data check (PREFLIGHT-DEDUPE 2026-10-02; GAVELS 2026-10-02 DIRECTION, D225) ----
# The gate (scripts/gate.sh) runs the whole regen chain and the full check (invariant 2, unchanged). This step no
# longer repeats the page regeneration the gate repeats (refresh:links, chrome) nor validate.mjs. It runs:
#   build:data      the shard monoliths (registry-validate hard-fails on a stale one)
#   stats           _headers (clacks, robots), index doors, curation.html's version line. worker:headers bakes
#                   _headers, so stats must come first; the gate's own stats rewrites the same bytes.
#   worker:headers  the gate never runs it
#   then the three data validators, each to the end so every red shows at once: registry-validate,
#   validate-documents, validate-provenance-notes. All of the last 20 cycles' preflight reds came from these.
# registry-validate also polices what refresh:links writes (pages, registers, data/*-index.json, affiliations
# rendered, data-entity links). Before a refresh those lines are stale by construction after any window that mints,
# retires or renames, so they are DEFERRED: rewritten from "✗" to "↷ deferred to gate:" in the log and never red
# here. The gate's check judges them after its own refresh, and its red handler (cycle.sh step 3) takes a red.
# &&-guarded where order matters (invariant 12): a failed regen step stops before any validator.
cd "$MUSEUM_ROOT" || exit 1
{
  ops_timed "gate-step:build:data" 300 "$TOLOG" -- npm run build:data \
    && ops_timed "gate-step:stats" 300 "$TOLOG" -- npm run stats \
    && ops_timed "preflight-step:worker:headers" 600 "$TOLOG" -- npm run worker:headers
} > "$LOG" 2>&1
RC=$?
if [ "$RC" -eq 0 ]; then
  DEFER='run `npm run refresh(:links)?`|entity link references unknown id'
  RVOUT="$LOG.registry-validate"
  ops_timed "preflight-step:registry-validate" 2400 "$TOLOG" -- node scripts/registry-validate.mjs > "$RVOUT" 2>&1
  rv=$?
  sed -E "/^  ✗ .*($DEFER)/s/^  ✗ /  ↷ deferred to gate: /" "$RVOUT" >> "$LOG"
  hard=$(grep -c '^  ✗ ' "$LOG")
  deferred=$(grep -c '^  ↷ deferred to gate: ' "$LOG")
  rm -f "$RVOUT"
  # rv≠0 with every ✗ deferred is clean here; rv≠0 with no ✗ line at all is a crash and stays red.
  if [ "$rv" -ne 0 ] && { [ "$hard" -ne 0 ] || [ "$deferred" -eq 0 ]; }; then RC=$rv; fi
  echo "preflight data check: registry-validate rc=$rv: $hard hard error line(s), $deferred deferred to the gate" >> "$LOG"
  ops_timed "preflight-step:validate-documents" 2400 "$TOLOG" -- node scripts/validate-documents.mjs >> "$LOG" 2>&1 || RC=$?
  # hook c756 (gate tiers) moved the provenance-note reader to the WEEKLY tier; hook c811 (lane LAWTWIN1,
  # 2026-11-19) puts THIS PREFLIGHT STEP back on every cycle. It costs 12 s median, 30 s peak (the
  # "preflight: validate-provenance-notes.mjs" row of the workshop's own SCRATCH_ROOT/gate-tiers.tsv), and what it
  # catches can otherwise sit landed for a week and then redden a cycle after the fact: cycle 876 went red on a
  # 245-char summary window 875 had landed, which cost one preflight and a restart. WEEKLY.txt is NOT touched, so
  # scripts/gate.sh still runs check:cycle on a cycle run and the gate's own full check still judges this reader on
  # the weekly tier; only this step changes tier. registry-validate and validate-documents are per-cycle already,
  # for the same reason, and the three now redden together.
  ops_timed "preflight-step:validate-provenance-notes" 3600 "$TOLOG" -- node scripts/validate-provenance-notes.mjs data/promotions.json . >> "$LOG" 2>&1 || RC=$?
fi
# c66 DEPLOY ALLOWLIST (D308; CYCLE-TIME-AUDIT target 3): gate 248 run 1 went red on the top-level allowlist only after
# its ~60-minute refresh. This is the gate's own check (validate.mjs's TOP-LEVEL ALLOWLIST block: the same git file
# list, the same .claude/ exclusion, the same isAllowedTopLevel() from scripts/deploy-allowlist.mjs, one line per
# offending top-level segment), run here so the red comes in seconds. It runs even after a failed regen step, so every
# red shows at once; a ✗ line in the log makes this preflight NOT CLEAN by the grep below. validate.mjs is unchanged.
c66_t0=$(date +%s)
ops_timed "preflight-step:deploy-allowlist" 300 "$TOLOG" -- node --input-type=module -e '
import { execSync } from "node:child_process";
import { isAllowedTopLevel } from "./scripts/deploy-allowlist.mjs";
let files;
try {
  files = execSync("git ls-files -co --exclude-standard -z", { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).split("\0").filter((f) => f && !f.startsWith(".claude/"));
} catch (e) { console.log("  ✗ deploy allowlist: git ls-files failed (" + String(e.message).split("\n")[0] + ")"); process.exit(1); }
const bad = new Map();
for (const rel of files) { const n = rel.split("/"); if (!isAllowedTopLevel(n[0], n.length > 1) && !bad.has(n[0])) bad.set(n[0], rel); }
for (const [seg, ex] of bad) console.log(`  ✗ deploy allowlist: top-level path "${seg}" (e.g. ${ex}) is not in scripts/deploy-allowlist.mjs; the gate (validate.mjs) would red on it`);
console.log(`preflight deploy-allowlist check: ${files.length} path(s), ${bad.size} top-level path(s) outside the allowlist`);
process.exit(bad.size ? 1 : 0);
' >> "$LOG" 2>&1 || { c66_rc=$?; [ "$RC" -ne 0 ] || RC=$c66_rc; }
echo "preflight-step deploy-allowlist secs=$(( $(date +%s) - c66_t0 ))" >> "$LOG"
ops_rc_line PREFLIGHT "$RC" "$LOG"

# A preflight is "clean" when its log carries no failure marker. The grep is the
# same one the scratchpad cycle used: ✗ from the validators, a Python traceback
# from a fixer, a TypeError from a regen script. 'stamped'/'recently-added' are
# ordinary chatty output from the stampers and never mean failure.
# 2026-09-22 (preflight 165): validators that report "N problem(s)" (validate-provenance-notes) count too, or a red
# preflight reports "0 failure line(s)".
n=$(grep -E '✗|Traceback|TypeError|[1-9][0-9]* problem\(s\)|STEP-TIMEOUT' "$LOG" | grep -vc 'stamped\|recently-added')
# WATCHDOG1: a STEP-TIMEOUT from the fixer pass lands in $TOLOG (written before $LOG exists) and counts the
# same. A step that had to be killed is a failure, not a skip: the preflight goes red and the cycle stops.
if [ -s "$TOLOG" ]; then n=$((n + $(grep -c 'STEP-TIMEOUT' "$TOLOG"))); cat "$TOLOG" >> "$LOG"; fi
# PREFLT890: the soft lines are shown and journaled but never counted; STEP-SOFTOUT so no grep above reads them.
if [ -s "$SOFTLOG" ]; then sed 's/STEP-TIMEOUT/STEP-SOFTOUT (TIMEOUT-SOFT: one end-of-run write, tree unchanged; owed to the next cycle)/' "$SOFTLOG" >> "$LOG"; fi
if [ "$RC" -ne 0 ] || [ "$n" -ne 0 ]; then
  ops_say "preflight $LABEL NOT CLEAN (PREFLIGHT_RC=$RC, $n failure line(s)) — see $LOG"
  grep -E '✗|Traceback|TypeError|[1-9][0-9]* problem\(s\)|STEP-TIMEOUT' "$LOG" | grep -v 'stamped\|recently-added' | head -20
  exit 1
fi
# Commit hygiene BEFORE the gate: the pre-commit hook refuses trailing whitespace
# and conflict markers in anything staged, so a stray space in a ported script
# must fail here in seconds, not after a green 25-minute gate (cycle 148, 2026-09-19).
# WATCHDOG1: both git reads bounded; a hung git here held nothing back but the whole cycle.
ws=$( (cd "$MUSEUM_ROOT" && { timeout -k 10 300 git diff --check; git ls-files --others --exclude-standard -z | xargs -0 -n1 -I{} timeout -k 10 60 git diff --check --no-index /dev/null {}; } 2>/dev/null) | head -20)
if [ -n "$ws" ]; then
  ops_say "preflight $LABEL NOT CLEAN — whitespace/conflict-marker errors the commit hook would refuse:"
  printf '%s\n' "$ws"
  exit 1
fi
ops_say "preflight $LABEL CLEAN (PREFLIGHT_RC=0) — safe to gate"
