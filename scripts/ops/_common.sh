#!/usr/bin/env bash
# Sourced by every scripts/ops script. Establishes the roots, the log dir and a
# couple of shared helpers. Never run directly.
set -u

# MUSEUM_ROOT comes from THIS file's own location (scripts/ops/_common.sh ->
# two levels up), so a clone anywhere is correct with nothing edited. An
# explicit MUSEUM_ROOT in the environment still wins.
_OPS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${MUSEUM_ROOT:=$(cd "$_OPS_DIR/../.." && pwd)}"
export MUSEUM_ROOT
# shellcheck source=../../ops/config.env
. "$MUSEUM_ROOT/ops/config.env"

[ -n "$NODE_BIN" ] && export PATH="$NODE_BIN:$PATH"
mkdir -p "$SCRATCH_ROOT"

# Node is not always on the default PATH (it is not on this project's own
# machine: it lives under ~/.local/opt). Say so once, clearly, instead of
# letting every npm step fail with "command not found" thirty lines later.
if ! command -v node >/dev/null; then
  echo "ops: node is not on PATH. Set NODE_BIN to the directory holding node/npm," >&2
  echo "     e.g.  NODE_BIN=\$HOME/.local/opt/node/bin npm run preflight" >&2
  echo "     (ops/config.env documents every root; nothing here may hardcode one.)" >&2
  exit 127
fi

OPS_DIR="$_OPS_DIR"
FIXERS_DIR="$MUSEUM_ROOT/scripts/fixers"
export OPS_DIR FIXERS_DIR

# ---- helpers -------------------------------------------------------------

ops_say() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*"; }

# ops_rc_line <name> <rc> <logfile> — the invariant-12 shape: the real exit code
# is captured immediately after the command, never after a pipe, and written as
# its own line so a reader (and the readout) keys off the code, not the prose.
ops_rc_line() { printf '%s_RC=%s\n' "$1" "$2" >> "$3"; }

# ops_wave_dirs — every wave directory under the configured trees, one per line.
# Missing trees are silently skipped: a clone with no local collection simply
# yields nothing and every wave step no-ops.
# SORTED (lane SIBLING-FIELD-HOOK, 2026-10-05, D308, hook c65): by wave NAME across every tree (LC_ALL=C; the full path
# breaks a tie), so the window's order is defined and repeatable. It was raw `find` order (directory order on disk), which
# decides which of two waves touching one field lands first in a window step; land-check's L-SIBLING-FIELD now holds
# such pairs, and the order no longer depends on the filesystem.
ops_wave_dirs() {
  local t
  while IFS= read -r t; do
    [ -n "$t" ] || continue
    [ -d "$WORKSHOP_ROOT/$t" ] || continue
    find "$WORKSHOP_ROOT/$t" -maxdepth 1 -type d -name 'wave-*' 2>/dev/null
  done <<< "$WAVE_TREES" | awk -F/ '{ print $NF "\t" $0 }' | LC_ALL=C sort | cut -f2-
}

# ops_gate_running — true while a gate holds the tree. Every fixer refuses then;
# so does the window (a fixer writing under a running gate voids its stamp).
# GATE-DETECTOR 2026-10-01: only a gate working on THIS museum counts (cwd inside MUSEUM_ROOT, or MUSEUM_ROOT in its argv);
# a lane's scratch gate no longer holds the live window. scripts/fixers/gate_detect.py: exit 1 = none, anything else = running.
ops_gate_running() { python3 -I "$MUSEUM_ROOT/scripts/fixers/gate_detect.py" --root "$MUSEUM_ROOT" 'scripts/gate[.]sh|[n]pm run gate' >/dev/null 2>&1; [ $? -ne 1 ]; }

# ---- THE CYCLE LOCK ------------------------------------------------------
# (2026-11-19, HOOK c805, lane CYCLELOCK2, on top of HOOK c804, lane CYCLELOCK1. GAVELS STANDING 2026-11-17:
# the cycle, gate, red and slot machinery is the coordinator's.)
#
# ONE TAKE, CALLED BY EVERY DRIVER THAT WRITES THE MUSEUM TREE. busy-lock.sh's `cycle` scope is the lock
# WORKSHOP_ROOT/ops-scratch/cycle.lock, and a hook that must not patch a fixer, a law file or an ops script out from
# under a live cycle asks that lock and nothing else. For that answer to be worth anything the lock has to be
# HELD by everything the old /proc fallback used to watch: cycle.sh, window.sh, gate.sh, preflight.sh and
# red-handler.sh. c804 put the take in cycle.sh alone, which covered every way a CYCLE starts; the other four
# are run by hand too (`npm run preflight`, `npm run window`, `bash scripts/ops/gate.sh`, a red handler on a
# label), and a by-hand run writes the same files. So the take lives HERE, in the file all five source, and
# each of them calls it. One copy, five callers, no launcher and no driver that can forget.
#
# flock -n, NEVER A WAIT: a second run on this tree refuses AT ONCE (rc 75) with a line naming the holder, and
# never queues behind the first. Two writers at once is a defect to be told about, not a queue.
# The lock is held on fd 203 -- the fd busy-lock.sh opens for the same file -- for the whole life of the
# calling script, and the kernel releases it however that script ends (clean exit, stop, kill, OOM).
# The lock file is under WORKSHOP_ROOT, so an overlay's drivers take the OVERLAY's lock, never the live one.
#
# A LOCK HELD ABOVE US IS NOT A SECOND WRITER. Every in-cycle call is a child of a run that already holds it
# (cycle.sh -> preflight.sh / gate.sh / red-handler.sh, cycle.sh -> chain.sh -> window.sh), and so is a cycle
# under a launcher that still wraps it in `flock <file> <command>`. Taking the same file again would block
# forever, so a refused take asks ONE question first: is this file held by a process ABOVE this one? It is
# asked only after flock has said the lock is held, so an ancestor with it open IS the holder. Two signals
# answer it: OPS_CYCLE_LOCK_HELD_BY, which the run that took the lock exports and every driver it launches
# inherits (trusted only while that pid is alive AND still has the lock file open, so a stale value from an
# ended cycle can never make a driver skip a take it should make), and, for a launcher that exports nothing,
# a walk of this process's own ancestors' open files.
#
# /proc/locks records the pid that TOOK the lock, which for `flock -n 203` is a helper that has already
# exited, so it is a label and never the verdict: the holder instead WRITES ITS OWN IDENTITY into the lock
# file, and a refusal prints that line -- which run, which pid, since when. A run that finds the lock held
# above it leaves that identity alone while the pid it names is alive, so a refusal keeps naming the CYCLE
# rather than whichever of its steps looked last.
OPS_CYCLE_LOCK="$WORKSHOP_ROOT/ops-scratch/cycle.lock"

ops_cycle_lock__ancestors() {          # this process's ancestor pids, space-padded at both ends
  local p out=" "
  p=${PPID:-1}
  while [ "$p" -gt 1 ]; do
    out="$out$p "
    p=$(awk '/^PPid:/{print $2}' "/proc/$p/status" 2>/dev/null); case "${p:-}" in ''|*[!0-9]*) p=1 ;; esac
  done
  printf '%s' "$out"
}

ops_cycle_lock__has_open() {           # $1 pid, $2 resolved lock path -- 0 when that pid has the file open
  local t
  for t in /proc/"$1"/fd/*; do
    [ -e "$t" ] || continue
    [ "$(readlink -f "$t" 2>/dev/null)" = "$2" ] && return 0
  done
  return 1
}

ops_cycle_lock__held_above() {         # $1 resolved lock path -- prints the pid holding it above us; 1 = none
  local anc p
  case "${OPS_CYCLE_LOCK_HELD_BY:-}" in
    ''|*[!0-9]*) ;;
    *) if [ -d "/proc/$OPS_CYCLE_LOCK_HELD_BY" ] && ops_cycle_lock__has_open "$OPS_CYCLE_LOCK_HELD_BY" "$1"
       then printf '%s' "$OPS_CYCLE_LOCK_HELD_BY"; return 0
       fi ;;
  esac
  anc=$(ops_cycle_lock__ancestors)
  for p in $anc; do
    ops_cycle_lock__has_open "$p" "$1" && { printf '%s' "$p"; return 0; }
  done
  return 1
}

ops_cycle_lock__stamp() {              # our identity, for whoever is refused next
  printf 'pid %s  %s  started %s  museum %s\n' "$$" "$1" "$(date -u +%FT%TZ)" "$MUSEUM_ROOT" \
    > "$OPS_CYCLE_LOCK" 2>/dev/null || :
}

ops_cycle_lock__stamp_alive() {        # 0 when the identity line already there names a pid that still exists
  local p
  p=$(head -1 "$OPS_CYCLE_LOCK" 2>/dev/null | awk '{print $2}')
  case "${p:-}" in ''|*[!0-9]*) return 1 ;; esac
  [ -d "/proc/$p" ]
}

# ops_cycle_lock_take <what this run calls itself>   e.g. ops_cycle_lock_take "gate $LABEL" || exit $?
# rc 0 held (by us, or above us); 75 refused -- another run holds it, and this one does not start.
ops_cycle_lock_take() {
  local what="${1:-$(basename -- "$0")}" real cll w
  mkdir -p "$WORKSHOP_ROOT/ops-scratch" 2>/dev/null || :
  exec 203<>"$OPS_CYCLE_LOCK" || {
    echo "$what: cannot open the cycle lock $OPS_CYCLE_LOCK - stopping" >&2; return 75; }
  real=$(readlink -f "$OPS_CYCLE_LOCK" 2>/dev/null || printf '%s' "$OPS_CYCLE_LOCK")
  if flock -n 203; then
    ops_cycle_lock__stamp "$what"
    OPS_CYCLE_LOCK_HELD_BY=$$; export OPS_CYCLE_LOCK_HELD_BY
    ops_say "$what: holding $OPS_CYCLE_LOCK (pid $$)"
    return 0
  fi
  if cll=$(ops_cycle_lock__held_above "$real"); then
    exec 203<&-
    ops_cycle_lock__stamp_alive || ops_cycle_lock__stamp "$what"
    ops_say "$what: $OPS_CYCLE_LOCK is already held above this run (pid $cll: the cycle that started it, or its own launcher); not taking it twice"
    return 0
  fi
  if flock -w 1 203; then
    # the holder let go between the two tries: one second, never a queue.
    ops_cycle_lock__stamp "$what"
    OPS_CYCLE_LOCK_HELD_BY=$$; export OPS_CYCLE_LOCK_HELD_BY
    ops_say "$what: holding $OPS_CYCLE_LOCK (pid $$; taken on the second try)"
    return 0
  fi
  w=$(head -1 "$OPS_CYCLE_LOCK" 2>/dev/null | tr -dc '[:print:]' | cut -c1-120)
  exec 203<&-
  echo "$what: REFUSED - another run already holds $OPS_CYCLE_LOCK${w:+ (the lock file names: $w)}; this run does not start and does not queue behind it" >&2
  return 75
}
