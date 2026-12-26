#!/usr/bin/env bash
# THE ROSTER REGHARD PRE-PASS (hook c838, lane REGHARD2, 2026-11-20; supersedes c816's per-wave L-REGHARD).
#
#     scripts/ops/reghard-roster.sh <label> <wave dir> [<wave dir> ...]
#
# WHY. scripts/registry-validate.mjs holds 263 HARD rules over wave-written data that land-check has no twin
# for (lane LAWTWIN1's count: titles 72, ENTITY_ALLOWED 35, unitRoster 33, stip CODE 26, liveness 20,
# link-out 19, reigns 15, awards 14, relationships 12, rp-catalog 8, shard integrity 9). A wave can pass
# land-check and then redden the NEXT cycle: preflight.sh step 3 stops the cycle on any hard "  x " line,
# with every wave behind it waiting, and by then the rows are landed, so the only repair is a correction wave.
#
# WHY NOT c816's SHAPE. c816 built a post-apply tree BY HAND (c433's _sr_tree + c458's appliers + A3's
# apply-shard-append) and ran the validator on it once per wave. That tree is not the tree the gate reads:
# no apply-delta (so no page the wave ships is on disk), no apply-external-figures, no inductions/wing-merge/
# pages-withdraw, and none of the preflight fixers whose own job is to make the rows the validator then
# checks (fix-shard-assignment.py, refile-unassigned.py, fix-missing-shard-files.py). All 99 HARD lines its
# sweep attributed to READY waves were artefacts of that gap, and so were all four live holds it produced in
# window 877 (NEFW-LF182G, FPWBK-P7, MBC-LF012C, WWA-P03), which held 19 more waves stacked behind them.
# Hand-chasing parity with 25 appliers and ~103 fixers is the stale-copy failure the law exists to avoid.
#
# WHAT THIS RUNS INSTEAD -- the museum's own machinery, on an overlay of the live tree, ONCE PER WINDOW:
#   1. tools/scratch-museum.sh make <overlay> --git. overlayfs; the live museum and workshop are mounted
#      READ-ONLY inside it, so no step below can write the live tree whatever it does.
#   2. the museum's own scripts/ops/window.sh in c634 STACK MODE over the whole roster, A only, every wave
#      TRUSTED: its land-check ran at mark time and runs again for real in the live A2, so it is not repeated
#      here. Every window applier runs, in the window's own order. Measured: 7 s for 5 waves.
#   3. npm run build:data, then node scripts/registry-validate.mjs -- the museum's own validator, WHOLE. No
#      rule, enum or message is copied anywhere, so a rule it grows tomorrow is enforced the day it ships.
#   4. ADDED = the "  x " lines this run has and the BASELINE does not. The baseline is the same validator on
#      the same tree without the roster, taken FREE from this cycle's own preflight log when that log is
#      still current (preflight.sh already runs exactly this read), else run once on the overlay first.
#   5. nothing added -> the roster is clean, done. Something added -> scripts/fixers/ORDER.txt is run on the
#      overlay (the same fixer pass the next preflight runs before the gate) and the validator re-read. Only
#      the lines that SURVIVE the fixers can redden a gate, and only those hold.
#   6. each surviving line is attributed by reghard-attribute.py to the wave(s) whose own delta supplies an id
#      or page the line names. A line no wave claims is reported against the roster and holds NOTHING: it
#      would have reddened the next preflight anyway, and this names it hours earlier.
#
# Writes $SCRATCH_ROOT/reghard-<label>.log and $SCRATCH_ROOT/reghard-<label>-holds.tsv (wave <TAB> line).
# Exit 0 roster clean; 1 holds written; 2 usage; 5 the pre-pass could not run. window.sh holds NOTHING on
# any rc but 1, so a failure here costs only its own minutes and the window lands what it would have landed.
set -u
. "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
LABEL="${1:-}"; [ $# -ge 1 ] && shift
[ -n "$LABEL" ] && [ $# -ge 1 ] || { echo "usage: reghard-roster.sh <label> <wave dir>..."; exit 2; }
LOG="$SCRATCH_ROOT/reghard-$LABEL.log"
HOLDS="$SCRATCH_ROOT/reghard-$LABEL-holds.tsv"
exec > >(tee -a "$LOG") 2>&1
: > "$HOLDS"

SM="$WORKSHOP_ROOT/tools/scratch-museum.sh"
[ -f "$SM" ] || { echo "reghard-roster: $SM missing; not run"; exit 5; }
LIVE_M=$(readlink -f "$MUSEUM_ROOT")
# THE OVERLAY'S DEST IS NOT $SCRATCH_ROOT (hook c897, lane MACHFIX3, 2026-11-22). It was, and in the live
# cycle $SCRATCH_ROOT is the workshop's own ops-scratch dir, so scratch-museum.sh refused every make from window 888 on:
# "refused: .../archive/ops-scratch/reghard-overlay-<label>-<pid> is inside the live museum or workshop"
# -> "overlay make failed; not run" -> rc 5, nothing held, every cycle since. THE RULE IS RIGHT, THE PATH
# WAS WRONG: the workshop half of this overlay has the live archive/ as its LOWERDIR, so a dest inside
# archive/ puts the upper and work dirs inside their own lower, which is what check_dest (scratch-museum.sh
# line 54) exists to refuse. Every other caller of it already keeps its overlay outside the tree --
# chain-check-chain.sh uses ${CHAIN_SCRATCH:-/tmp/wwv-chain-check}, stack-check-wave.sh
# ${STACK_SCRATCH:-/tmp/wwv-stack-check} -- and this follows that convention. The log and the holds file
# stay in $SCRATCH_ROOT, where the window reads them.
REGHARD_SCRATCH="${REGHARD_SCRATCH:-/tmp/wwv-reghard}"
mkdir -p "$REGHARD_SCRATCH" || { echo "reghard-roster: cannot make $REGHARD_SCRATCH; not run"; exit 5; }
D="$REGHARD_SCRATCH/reghard-overlay-$LABEL-$$"
NB="${NODE_BIN:-}"
t() { date +%s; }
say() { ops_say "reghard $LABEL: $*"; }
cleanup() { [ "${REGHARD_KEEP:-0}" = 1 ] || bash "$SM" drop "$D" >/dev/null 2>&1; }
trap cleanup EXIT

bash "$SM" make "$D" --git >/dev/null || { echo "reghard-roster: overlay make failed; not run"; exit 5; }
ONLY=""; TRUST=""; NW=0
for W in "$@"; do
  case "$W" in "$WORKSHOP_ROOT"/*) ;; *) say "skipping $W (not under the workshop)"; continue ;; esac
  REL=${W#"$WORKSHOP_ROOT"/}
  mkdir -p "$D/.w-upper/$REL" && date > "$D/.w-upper/$REL/READY" \
    || { echo "reghard-roster: cannot mark $REL in the overlay; not run"; exit 5; }
  ONLY="$ONLY $D/workshop/$REL"; TRUST="$TRUST $(basename "$W")"; NW=$((NW + 1))
done
[ "$NW" -gt 0 ] || { say "no wave in the roster; nothing to check"; exit 0; }
mkdir -p "$D/scratch"

# THE DEFERRED FAMILY IS PREFLIGHT'S OWN, NOT A LIST OF THIS SCRIPT'S. preflight.sh step 3 runs
# build:data -> stats -> worker:headers and then rewrites every "  x " line whose own remedy is the gate's
# refresh into "deferred to gate"; those lines are NOT a red there and must not be a hold here. This runs
# the same two regen steps and reuses that script's own DEFER expression, read out of preflight.sh at run
# time so a change to it is inherited, with the expression below only as the fallback. Deferred lines are
# COUNTED and the first three printed every run -- never silently dropped (c816's one good habit).
DEFER=$(sed -n "s/^  DEFER='\(.*\)'$/\1/p" "$OPS_DIR/preflight.sh" | head -1)
[ -n "$DEFER" ] || DEFER='run `npm run refresh(:links)?`|entity link references unknown id'

rv() {   # $1 out file, $2 label -> $1.hard carries the lines that are NOT deferred
  local t0; t0=$(t)
  bash "$SM" run "$D" -- env -C "$D/museum" NODE_BIN="$NB" \
    bash -c 'case "$NODE_BIN" in ?*) PATH="$NODE_BIN:$PATH" ;; esac
             npm run build:data >/dev/null 2>&1
             npm run stats >/dev/null 2>&1
             node scripts/registry-validate.mjs' > "$1" 2>&1
  grep '^  ✗ ' "$1" | grep -Ev "$DEFER" | sort -u > "$1.hard"
  local d; d=$(grep -c '^  ✗ ' "$1")
  say "registry-validate ($2): $(grep -c . "$1.hard") hard line(s), $(( d - $(grep -c . "$1.hard") )) deferred to the gate, in $(( $(t) - t0 ))s"
  grep '^  ✗ ' "$1" | grep -E "$DEFER" | head -3 | sed 's/^/  deferred: /'
}

# ---- the baseline: this cycle's own preflight read of the same tree, free where it is current ----
B="$D/scratch/base.txt"
PF="$SCRATCH_ROOT/preflight$LABEL.log"
if [ -f "$PF" ] && grep -q '^preflight data check: registry-validate ' "$PF" \
   && [ ! "$MUSEUM_ROOT/data/shards" -nt "$PF" ]; then
  grep '^  ✗ ' "$PF" | grep -Ev "$DEFER" | sort -u > "$B.hard" || true
  say "baseline taken from preflight$LABEL.log ($(grep -c . "$B.hard") hard line(s)); no run of its own"
else
  rv "$B" "baseline, no wave landed"
fi
cp -p "$B.hard" "$B.s"

# ---- the window's own A pass, on the overlay, whole roster, every applier ----
T0=$(t)
WINDOW_LIVE_MUSEUM=$LIVE_M; export WINDOW_LIVE_MUSEUM
bash "$SM" run "$D" -- env -C "$D/museum/scripts/ops" NODE_BIN="$NB" \
  WINDOW_STACK_ONLY="$ONLY" WINDOW_STACK_TRUST="$TRUST" bash ./window.sh "reghard-$LABEL" \
  > "$D/scratch/window.out" 2>&1
WRC=$?
say "overlay window A (c634 stack mode, $NW wave(s)): rc $WRC in $(( $(t) - T0 ))s"
grep -E '^(HELD|== applying)' "$D/scratch/window.out" | sed 's/^/  overlay-window: /'

rv "$D/scratch/after.txt" "after the window's own appliers"
comm -23 "$D/scratch/after.txt.hard" "$B.s" > "$D/scratch/added.txt"
N=$(grep -c . "$D/scratch/added.txt")
say "$N hard line(s) the roster adds before the preflight fixers"
[ "$N" = 0 ] && { say "ROSTER CLEAN -- nothing held"; exit 0; }

# ---- stage 2: the fixer pass the next preflight runs before the gate ----
T0=$(t)
bash "$SM" run "$D" -- env -C "$D/museum" NODE_BIN="$NB" bash -c '
  while IFS= read -r f; do case "$f" in ""|"#"*) continue ;; esac
    [ -f "scripts/fixers/$f" ] && python3 -I "scripts/fixers/$f" >/dev/null 2>&1
  done < scripts/fixers/ORDER.txt' > "$D/scratch/fixers.out" 2>&1
say "ORDER.txt fixer pass on the overlay: $(( $(t) - T0 ))s"
rv "$D/scratch/after2.txt" "after the appliers AND the preflight fixers"
comm -23 "$D/scratch/after2.txt.hard" "$B.s" > "$D/scratch/survived.txt"
S=$(grep -c . "$D/scratch/survived.txt")
say "$S hard line(s) survive the fixers (these are what the next preflight would read)"
[ "$S" = 0 ] && { say "ROSTER CLEAN after the fixer pass -- nothing held"; exit 0; }

python3 -I "$OPS_DIR/reghard-attribute.py" "$D/scratch/survived.txt" "$@" > "$HOLDS" 2>&1 \
  || { say "attribution failed; nothing held"; : > "$HOLDS"; exit 5; }
say "holds:"
sed 's/^/  HOLD /' "$HOLDS"
exit 1
