#!/usr/bin/env bash
# step-limits.sh -- lane WATCHDOG1, 2026-11-19. THE ONE TIMEOUT WRAPPER.
#
# The Janitor, 2026-11-19: "A system that can stall silently for hours is
# terrible and must be fixed." Every step of the machinery runs through
# ops_timed, which bounds it with `timeout -k` at a limit derived from the
# machinery's OWN measured history (step-limits.tsv, written by
# gen-step-limits.py: max(3 x p99, 300s floor)).
#
# A TIMEOUT IS A FAILURE, never a silent skip: the step's real exit code (124,
# or 137 when the -k kill was needed) is returned to the caller unchanged, so
# the caller's existing failure path takes it -- a held wave, a red gate, a
# stopped cycle -- and one line
#
#     <stamp> STEP-TIMEOUT <key> after <limit>s (rc=<rc>) :: <command>
#
# goes to the step's own log, to stderr, and to WORKSHOP_ROOT/desk/WATCHDOG.log, which
# is the file the watchdog and the coordinator both read.
#
# Sourced, never run. It defines two functions and sets nothing else.

STEP_LIMITS_FILE="${STEP_LIMITS_FILE:-$(dirname "${BASH_SOURCE[0]}")/step-limits.tsv}"
STEP_WATCHDOG_LOG="${STEP_WATCHDOG_LOG:-${WORKSHOP_ROOT:-$(dirname "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)")/archive}/desk/WATCHDOG.log}"

# ops_limit <key> <fallback-seconds> -- the measured bound, or the caller's
# fallback when this step has no history (a new fixer, a new applier).
ops_limit() {
  local k="$1" d="${2:-600}" v=""
  if [ -f "$STEP_LIMITS_FILE" ]; then
    v=$(awk -F'\t' -v k="$k" '$1 == k { print $2; exit }' "$STEP_LIMITS_FILE" 2>/dev/null)
  fi
  case "$v" in ''|*[!0-9]*) v="$d" ;; esac
  printf '%s' "$v"
}

# ops_timed <key> <fallback-seconds> <logfile|-> -- <command> [args...]
ops_timed() {
  local k="$1" d="$2" log="$3"; shift 3
  [ "${1:-}" = "--" ] && shift
  local lim rc line
  lim=$(ops_limit "$k" "$d")
  timeout -k "${STEP_KILL_GRACE:-30}" "$lim" "$@"
  rc=$?
  if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
    line="$(date -u +%FT%TZ) STEP-TIMEOUT $k after ${lim}s (rc=$rc) :: $*"
    printf '%s\n' "$line" >&2
    [ "$log" != "-" ] && [ -n "$log" ] && printf '%s\n' "$line" >> "$log" 2>/dev/null
    printf '%s\n' "$line" >> "$STEP_WATCHDOG_LOG" 2>/dev/null
  fi
  return $rc
}
