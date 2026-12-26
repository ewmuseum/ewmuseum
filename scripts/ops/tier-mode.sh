#!/usr/bin/env bash
# TIER MODE (hook c756, lane GATETIER1, 2026-11-17; re-cut by hook c784, lane TIERFIX1, 2026-11-18) — THE ONE PLACE
# that decides whether this run is a CYCLE run or the WEEKLY FULL run. Sourced by scripts/ops/preflight.sh and
# scripts/gate.sh; never run on its own, and it starts nothing and writes nothing but the stamp.
#
# THE RULINGS. GAVELS 2026-11-17 "TWO GATE TIERS: EVERY CYCLE ONLY WHAT CAN'T BE UNDONE; THE REST WEEKLY" (the
# Janitor: "Daily gates need to focus things we can't make mistakes on: we can't publish a privacy violation and
# clean it up after the fact. Weekly gates can focus on smaller quality of life points that aren't necessary.
# Whatever else that means we can move to weekly we should.") and, the same evening, "EVERY CYCLE CHECKS WHAT
# CHANGED; THE WHOLE SITE ONCE A WEEK" ("once a week we could schedule a full-site update"). A step whose tier is
# unclear stays per-cycle. The tier of every step is recorded, with its reason and its cost, in the workshop's
# own SCRATCH_ROOT/gate-tiers.tsv; the WEEKLY ones are named in scripts/fixers/WEEKLY.txt, which is the only list either
# runner reads.
#
# WHAT c784 CHANGED, AND WHY. c756's rule "any check script changed since the stamp => the whole FULL tier" meant the
# cycle tier never ran once: the between-cycles hooks change a script almost every window, and the stamp was written
# only after a GREEN FULL gate, so cycle 871's red left every following cycle full as well (coordinator's measure,
# 2026-11-18: EVERY recent cycle ran "tier full", 103 fixers, 0 skipped weekly). The ruling does not ask for that. It
# asks that what changed be checked. So, since c784:
#   (1) the FULL run happens when the stamp is TIER_FULL_DAYS (7) days old, or on --full / TIER_FULL=1, or when there
#       is no stamp (or no per-script record) to compare against, or when one of the RUNNERS changed — the four files
#       that decide WHICH steps run at all (scripts/gate.sh, scripts/ops/preflight.sh, this file, package.json);
#   (2) a change to any OTHER check script runs the CYCLE tier PLUS that script itself in full: tier_weekly refuses
#       to skip a WEEKLY.txt step whose own script changed, and tier_full_for tells a caller that scopes a step to
#       the changed pages (gate.sh's check scope, and the privacy and chrome scopes of the hooks beside it) to run
#       that step over EVERY page this cycle. A changed fixer runs over every page because preflight runs it at all;
#       a changed privacy or check step runs unscoped because its caller asks tier_full_for first;
#   (3) the stamp is written after a GREEN run of EITHER tier, recording the per-script digests of the run that was
#       green, so the next run compares against the LAST GREEN RUN and not against the last green FULL run. Only a
#       green FULL run moves full_epoch, so the weekly clock is untouched by a cycle run and a RED never resets it
#       (nothing is written at all unless the gate is green).
# Nothing here weakens what a cycle checks: privacy, the ledger, takedowns, withheld and care material and memorial
# handling were never in WEEKLY.txt and are not now, and a changed privacy script makes its step run over every page.
#
# USAGE
#   . "$(dirname "$0")/tier-mode.sh"      (gate.sh: .../scripts/ops/tier-mode.sh)
#   tier_mode "$@"                        sets TIER_MODE=cycle|full, TIER_REASON, TIER_CHANGED, TIER_CHANGED_NAMES
#   tier_weekly <step-name>               0 when THIS run may skip that step (cycle run, listed, and not changed)
#   tier_full_for <name> [<name> ...]     0 when this run must cover EVERY page for that step (full run, or one of
#                                         the named scripts changed since the last green run) — ask before scoping
#   tier_stamp_write [cycle|full]         record this run as the last GREEN run (gate.sh, after GATE-GREEN only)
#
# THE STAMP (SCRATCH_ROOT/gate-full.stamp) and its per-script record (the same path + ".scripts", one
# "<sha1>  <path relative to the museum root>" line per check script, exactly as sha1sum prints it). The stamp holds:
#   epoch=       the last GREEN run of either tier (what "changed since" is measured from)
#   full_epoch=  the last GREEN FULL run (the weekly clock; an older c756 stamp with no full_epoch reads epoch)
#   hash=        sha1 of the whole per-script record of that green run
#   tier=        which tier that green run was
# Overrides, for a proof on a scratch copy only: TIER_STAMP (the stamp file), TIER_FULL_DAYS, TIER_RUNNERS.

tier_mode_dir() { cd "$(dirname "${BASH_SOURCE[0]}")" && pwd; }          # .../museum/scripts/ops
tier_museum_root() { cd "$(tier_mode_dir)/../.." && pwd; }               # .../museum

tier_stamp_file() {
  if [ -n "${TIER_STAMP:-}" ]; then printf '%s\n' "$TIER_STAMP"; return 0; fi
  local d
  d="${WORKSHOP_ROOT:-$(cd "$(tier_mode_dir)/../../../archive" 2>/dev/null && pwd)}"
  printf '%s\n' "${d:-/nonexistent}/ops-scratch/gate-full.stamp"
}

tier_scripts_file() { printf '%s\n' "$(tier_stamp_file).scripts"; }

tier_weekly_file() { printf '%s\n' "$(tier_mode_dir)/../fixers/WEEKLY.txt"; }

# The four files that decide WHICH steps a run performs. A change to one of them is the one script change that still
# buys a whole FULL run: a step this runner added has never walked the whole site, and no per-step rule can see that.
# Paths are relative to the museum root, one per line.
tier_runners() {
  if [ -n "${TIER_RUNNERS:-}" ]; then printf '%s\n' "$TIER_RUNNERS"; return 0; fi
  printf '%s\n' 'scripts/gate.sh' 'scripts/ops/preflight.sh' 'scripts/ops/tier-mode.sh' 'package.json'
}

# One "<sha1>  <path>" line per script either runner can run (a fixer, a validator, a stamper, the runners
# themselves, ORDER.txt, WEEKLY.txt, package.json), paths relative to the museum root so a scratch copy compares
# against a live stamp unchanged. Sorted, so neither the digest nor the comparison depends on the walk order.
tier_mode_scripts_list() {
  local r
  r="$(tier_museum_root)" || return 1
  (
    cd "$r" || exit 1
    {
      find scripts -type f \( -name '*.sh' -o -name '*.mjs' -o -name '*.py' -o -name '*.json' -o -name '*.txt' \) \
        -not -path '*/node_modules/*' -print0 2>/dev/null | xargs -0 sha1sum 2>/dev/null
      [ -f package.json ] && sha1sum package.json
    } | LC_ALL=C sort -k2
  )
}

tier_mode_scripts_hash() { tier_mode_scripts_list | sha1sum | cut -d' ' -f1; }

# Reads one "key=value" line out of the stamp.
tier_stamp_field() { sed -n "s/^$2=//p" "$1" 2>/dev/null | head -1; }

tier_mode() {
  local a full=0 stamp sf sepoch fepoch shash age max gone n
  TIER_CHANGED=""; TIER_CHANGED_NAMES=""; TIER_STAMP_FULL_EPOCH=""
  TIER_SCRIPTS_SNAPSHOT="$(tier_mode_scripts_list)"
  TIER_SCRIPTS_HASH="$(printf '%s\n' "$TIER_SCRIPTS_SNAPSHOT" | sha1sum | cut -d' ' -f1)"
  for a in "$@"; do [ "$a" = "--full" ] && full=1; done
  [ "${TIER_FULL:-0}" = "1" ] && full=1
  stamp="$(tier_stamp_file)"; sf="$(tier_scripts_file)"
  if [ "$full" = "1" ]; then TIER_MODE=full; TIER_REASON="asked for (--full or TIER_FULL=1)"; return 0; fi
  if [ ! -r "$stamp" ]; then TIER_MODE=full; TIER_REASON="no green-run stamp at $stamp"; return 0; fi
  sepoch="$(tier_stamp_field "$stamp" epoch)"
  fepoch="$(tier_stamp_field "$stamp" full_epoch)"
  shash="$(tier_stamp_field "$stamp" hash)"
  case "$sepoch" in ''|*[!0-9]*) TIER_MODE=full; TIER_REASON="the stamp $stamp carries no epoch"; return 0 ;; esac
  case "$fepoch" in ''|*[!0-9]*) fepoch="$sepoch" ;; esac   # a c756 stamp has no full_epoch: its epoch WAS a full run
  TIER_STAMP_FULL_EPOCH="$fepoch"
  age=$(( $(date +%s) - fepoch ))
  max=$(( ${TIER_FULL_DAYS:-7} * 86400 ))
  if [ "$age" -ge "$max" ]; then
    TIER_MODE=full; TIER_REASON="the last full run was $(( age / 86400 )) day(s) ago"; return 0
  fi
  if [ ! -r "$sf" ]; then
    TIER_MODE=full
    TIER_REASON="no per-script record beside the stamp ($sf): this run is full and writes one"
    return 0
  fi
  # What changed since the last GREEN run: a script whose digest differs, and a script that is new. A script that is
  # GONE is counted in the reason but is nothing this run could execute.
  TIER_CHANGED="$(printf '%s\n' "$TIER_SCRIPTS_SNAPSHOT" \
    | awk 'NR==FNR { h[$2] = $1; next } { if (!($2 in h) || h[$2] != $1) print $2 }' "$sf" - )"
  gone="$(printf '%s\n' "$TIER_SCRIPTS_SNAPSHOT" \
    | awk 'NR==FNR { n[$2] = 1; next } { if (!($2 in n)) print $2 }' - "$sf" | grep -c . )"
  TIER_CHANGED_NAMES="$(printf '%s\n' "$TIER_CHANGED" | grep . | sed 's|.*/||' | tr '\n' ' ' | sed 's/ $//')"
  n="$(printf '%s\n' "$TIER_CHANGED" | grep -c .)"
  # A RUNNER changed: the set of steps itself may be different from the one the last green run walked.
  local rr
  while IFS= read -r rr; do
    [ -n "$rr" ] || continue
    if printf '%s\n' "$TIER_CHANGED" | grep -qxF -- "$rr"; then
      TIER_MODE=full; TIER_REASON="a runner changed since the last green run ($rr); the whole site runs once"
      return 0
    fi
  done <<EOF
$(tier_runners)
EOF
  TIER_MODE=cycle
  if [ "$n" -eq 0 ] && [ "$gone" -eq 0 ]; then
    TIER_REASON="the last full run was $(( age / 3600 )) h ago and no check script has changed since the last green run"
  else
    TIER_REASON="the last full run was $(( age / 3600 )) h ago; $n check script(s) changed and $gone removed since the last green run, and each changed one runs over everything this cycle: ${TIER_CHANGED_NAMES:-none}"
  fi
  return 0
}

# 0 = this run must cover EVERYTHING for the named step: a full run, or one of the named scripts changed since the
# last green run. A caller that would scope a step to the changed pages asks this first and does not scope on a 0.
# Each name matches either a path relative to the museum root or a bare file name.
tier_full_for() {
  [ "${TIER_MODE:-full}" = "full" ] && return 0
  [ -n "${TIER_CHANGED:-}" ] || return 1
  local a l
  for a in "$@"; do
    while IFS= read -r l; do
      [ -n "$l" ] || continue
      [ "$l" = "$a" ] && return 0
      [ "${l##*/}" = "$a" ] && return 0
    done <<EOF
$TIER_CHANGED
EOF
  done
  return 1
}

# THE STEPS THAT CAN NEVER BE DEFERRED, whatever WEEKLY.txt says (GATETIER1's own recommended revision to c756,
# WORKSHOP_ROOT/ops-scratch/gate-tiers-pass2.txt item 6, unactioned until now; GAVELS STANDING 2026-11-17 "PRIVACY IS THE
# BAR"). Every CYCLE row of SCRATCH_ROOT/gate-tiers.tsv whose reason is privacy, the ledger, an allow, a redaction
# marker, a contact detail, a served-path scrub or memorial handling. The list is law; WEEKLY.txt is a file, and a
# file can be edited by a hand or a hook that did not weigh this. None of these names is in WEEKLY.txt today, so the
# per-cycle and weekly sets are exactly what c756 left: this guard changes nothing now and refuses a future mistake.
tier_protected() {
  case "$1" in
    privacy-check.mjs|land-check.py|check-memorial-exemption.py) return 0 ;;
    scrub-registry-privacy.py|scrub-workshop-paths.py) return 0 ;;
    fix-contact-lines.py|fix-disclosure-counts.py) return 0 ;;
    fix-redaction-marker-rename.py|fix-redaction-marker-canon.py|fix-redaction-marker-link.py) return 0 ;;
    fix-redaction-marker-escape.py|fix-bare-redaction-markers.py) return 0 ;;
    widen-persona-allows.py|fix-allow-follows-tenure.py|fix-az-allow-cards.py) return 0 ;;
  esac
  return 1
}

# 0 = this run may skip <step>: a cycle run, <step> is named in WEEKLY.txt, <step> is not a protected step, AND
# <step>'s own script did not change since the last green run. On a full run, with no WEEKLY.txt, for a protected
# step, or for a step whose script changed, nothing is ever skipped (a missing list cannot silently drop a check,
# and a changed step is exactly what this cycle must run).
tier_weekly() {
  local f
  [ "${TIER_MODE:-full}" = "cycle" ] || return 1
  f="$(tier_weekly_file)"
  [ -r "$f" ] || return 1
  grep -v '^[[:space:]]*#' "$f" | grep -qxF -- "$1" || return 1
  if tier_protected "$1"; then
    echo "tier: REFUSED to defer $1 — it protects against publishing what cannot be taken back (privacy, the ledger, an allow, a redaction marker, a contact detail, a served-path scrub or memorial handling). It runs this cycle; take its line out of $f." >&2
    return 1
  fi
  if tier_full_for "$1"; then return 1; fi
  return 0
}

# Written by the GREEN end of a run of EITHER tier, and by nothing else (scripts/gate.sh, after GATE-GREEN). It
# records the per-script digests of the run that was green, so the next run compares against it; only a GREEN FULL
# run moves full_epoch, the weekly clock. A red gate writes nothing, so a red never resets either clock.
tier_stamp_write() {
  local stamp sf tier snap hash now fep
  tier="${1:-${TIER_MODE:-full}}"
  [ "$tier" = "full" ] || tier=cycle
  stamp="$(tier_stamp_file)"; sf="$(tier_scripts_file)"
  snap="${TIER_SCRIPTS_SNAPSHOT:-}"
  if [ -n "$snap" ]; then hash="${TIER_SCRIPTS_HASH:-$(printf '%s\n' "$snap" | sha1sum | cut -d' ' -f1)}"
  else snap="$(tier_mode_scripts_list)"; hash="$(printf '%s\n' "$snap" | sha1sum | cut -d' ' -f1)"; fi
  now="$(date +%s)"
  if [ "$tier" = "full" ]; then fep="$now"
  else
    fep="${TIER_STAMP_FULL_EPOCH:-}"
    [ -n "$fep" ] || fep="$(tier_stamp_field "$stamp" full_epoch)"
    [ -n "$fep" ] || fep="$(tier_stamp_field "$stamp" epoch)"
    case "$fep" in ''|*[!0-9]*) fep="$now" ;; esac
  fi
  mkdir -p "$(dirname "$stamp")" 2>/dev/null || true
  printf '%s\n' "$snap" > "$sf.new" 2>/dev/null && mv -f "$sf.new" "$sf" 2>/dev/null \
    || { echo "tier: could not write the per-script record $sf" >&2; return 1; }
  { printf 'epoch=%s\n' "$now"
    printf 'full_epoch=%s\n' "$fep"
    printf 'hash=%s\n' "$hash"
    printf 'tier=%s\n' "$tier"
    printf 'at=%s\n' "$(date -u +%FT%TZ)"
  } > "$stamp.new" 2>/dev/null && mv -f "$stamp.new" "$stamp" 2>/dev/null \
    || { echo "tier: could not write the green-run stamp $stamp" >&2; return 1; }
  if [ "$tier" = "full" ]; then
    echo "tier: FULL run recorded in $stamp (the next ${TIER_FULL_DAYS:-7} days of cycles run the CYCLE tier)"
  else
    echo "tier: green CYCLE run recorded in $stamp (the next run compares against THIS run's scripts; the weekly clock is unmoved, last full $(( ( $(date +%s) - fep ) / 3600 )) h ago)"
  fi
}
