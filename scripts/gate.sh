#!/usr/bin/env bash
# The canonical gate. THE ONLY sanctioned way to run the chain.
# On success, stamps this worktree's git dir with a content digest;
# the pre-commit hook refuses any commit whose content doesn't match
# a green stamp. See the workshop's GAVELS.md 2026-08-30 (gate guardrails).
set -uo pipefail
export PATH="$HOME/.local/opt/node/bin:$PATH"

GITDIR=$(git rev-parse --git-dir) || exit 1
STAMP="$GITDIR/gate-ok"
rm -f "$STAMP"   # any prior green is void the moment a new gate starts

# c55 gate-step (D297): each step's start, end, seconds and rc go to the gate log; the && chain and CODE are unchanged.
# c358 node-heap (2026-10-15): exit 134 is SIGABRT, and for a node step that is almost always V8's
# "FATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory". Gate 501 went red twice that way
# (refresh:links, 704 s and 750 s: hook c352 changed stamp-chrome.mjs and templates/chrome.html, which are in
# cross-reference.mjs's manifest code hash, so the gate ran ONE FULL link pass over every walked page against node's
# own default ceiling of 4144 MB on this 15 GB box) and said only "GATE-RED (exit 134)", which names neither memory
# nor the ceiling. gate_oom_note says both, plus how to raise the ceiling for one run and how much memory was left.
# DIAGNOSIS ONLY: the step's real rc is returned unchanged, and the chain line, CODE, the whitespace strip, the digest
# and the stamp are untouched. The ceiling itself is NOT set here -- it lives in ONE place, package.json's
# refresh:links script, where every caller of it (this gate, npm run refresh, a lane in a scratch museum, a hand run)
# picks it up and an explicit NODE_OPTIONS in the environment still wins. `env -u NODE_OPTIONS` below is deliberate:
# the line must report node's OWN default on this box, not whatever ceiling the dying step was given.
gate_oom_note() {
  local lim av
  lim=$(env -u NODE_OPTIONS node -e 'process.stdout.write(String(Math.round(require("v8").getHeapStatistics().heap_size_limit/1048576)))' 2>/dev/null) || lim="?"
  av=$(awk '/^MemAvailable:/ { printf "%d", $2 / 1024 }' /proc/meminfo 2>/dev/null) || av="?"
  echo "gate-step $1: exit 134 is SIGABRT, which for a node step is almost always OUT OF MEMORY -- V8's" >&2
  echo "  \"FATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory\" (look for the" >&2
  echo "  \"Last few GCs\" block and the JS stacktrace above this line in the gate log)." >&2
  echo "  Node's own default ceiling on this box is ${lim} MB; NODE_OPTIONS in this gate's environment is" >&2
  echo "  [${NODE_OPTIONS:-}] (empty is the normal state), and the link pass gets a raised ceiling from" >&2
  echo "  package.json (\"refresh:links\": NODE_OPTIONS --max-old-space-size). To raise any step for ONE run:" >&2
  echo "    NODE_OPTIONS=--max-old-space-size=<MB> npm run gate      (an explicit ceiling wins over package.json's)" >&2
  echo "  MemAvailable right now: ${av} MB on a 15 GB box shared with the lanes, so a ceiling the box cannot back" >&2
  echo "  is a swap storm rather than a fix; measure the step's peak before raising it far." >&2
}
# BOUNDS (lane WATCHDOG1, 2026-11-19): every npm step of the gate runs under `timeout -k` at its own
# measured limit (step-limits.tsv, key gate-step:<step>: 3 x the p99 of 108 measured gates). rc 124/137
# is a failed step, which is a red gate -- the && chain stops, no stamp is written -- and never a skip.
. "${STEP_LIMITS_SH:-$(dirname "${BASH_SOURCE[0]}")/ops/step-limits.sh}"
gate_step() { local t0; t0=$(date +%s); echo "$(date -u +%FT%TZ) gate-step $1 start"; ops_timed "gate-step:$1" 3660 "-" -- npm run "$1"; local rc=$?; echo "$(date -u +%FT%TZ) gate-step $1 done rc=$rc secs=$(( $(date +%s) - t0 ))"; [ "$rc" -eq 134 ] && gate_oom_note "$1"; return $rc; }
# --- CHROME SCOPE (hook c758, lane GATESPLIT2) ---
# "EVERY CYCLE CHECKS WHAT CHANGED" (GAVELS 2026-11-17).  On a CYCLE run the chrome step stamps only the pages this
# cycle added or modified, through scripts/ops/chrome-cycle.sh; on the WEEKLY full run it stamps the whole tree,
# unchanged.  chrome-cycle.sh runs the same five passes in the same order and stamps the WHOLE tree itself on any
# doubt (changed-pages.sh declining, or a modified template or stamper), so this function cannot redden the gate
# and cannot leave a page stale: the only thing it decides is which npm script the chain's chrome step runs.
CHROMESTEP=chrome
gate_scope_chrome() {
  if [ "${TIER_MODE:-full}" = "full" ]; then return 0; fi
  CHROMESTEP=chrome:cycle:scoped
  echo "$(date -u +%FT%TZ) gate-tier chrome reads what changed (scripts/ops/chrome-cycle.sh; any doubt stamps all)"
  return 0
}
# --- end chrome scope (c758) ---
# c136 gate-step (D448): data/find-record-index.json, the name index behind GET /api/find-record, is rebuilt from the registry and the
# rendered pages on every gate (after stats, before privacy and check), so it cannot go stale; its own self-checks fail the gate.
# --- GATE TIERS (hook c756, lane GATETIER1) ---
# TWO TIERS (GAVELS 2026-11-17: "EVERY CYCLE ONLY WHAT CAN'T BE UNDONE; THE REST WEEKLY", and the same evening "EVERY
# CYCLE CHECKS WHAT CHANGED; THE WHOLE SITE ONCE A WEEK"). scripts/ops/tier-mode.sh is the ONE place that decides which
# this run is, from ONE stamp file (SCRATCH_ROOT/gate-full.stamp): a full run when it is missing, 7 days
# old, when any check script changed since it, or on --full. The weekly run is a MODE of this gate, not a new cron line.
# What a CYCLE run drops HERE is only what scripts/fixers/WEEKLY.txt names: validate-provenance-notes.mjs, the
# provenance-note prose reader, so the chain runs check:cycle (validate.mjs && registry-validate.mjs &&
# validate-documents.mjs) in place of check. Every other gate step is per-cycle on its own reason, recorded in the
# workshop's own SCRATCH_ROOT/gate-tiers.tsv: build:data, refresh:links, chrome and stats because the site would not build
# or a served page would break; privacy and check because their failure publishes what cannot be taken back;
# find-record:index because its served index carries names and its tier was not clear (the ruling: unclear stays).
# The chain line itself, its && order and CODE are unchanged.
. "$(cd "$(dirname "$0")/ops" && pwd)/tier-mode.sh"
tier_mode "$@"
echo "$(date -u +%FT%TZ) gate-tier $TIER_MODE: $TIER_REASON"
CHECKSTEP=check
if tier_weekly validate-provenance-notes.mjs; then
  CHECKSTEP=check:cycle
  echo "$(date -u +%FT%TZ) gate-step validate-provenance-notes.mjs skipped weekly (the chain runs check:cycle)"
fi
# --- end (hook c756, lane GATETIER1) ---
# --- CHECK SCOPE (hook c757, lane GATETIER1) ---
# "EVERY CYCLE CHECKS WHAT CHANGED" (GAVELS 2026-11-17).  On a CYCLE run the check step walks only the pages this
# cycle added or modified, through scripts/validate.mjs's own --only-files pass; on the WEEKLY full run it walks the
# whole site, unchanged.  scripts/ops/changed-pages.sh is the one place that decides what changed, and it refuses
# (rc 3) on any deletion or rename, because a removed path can 404 a link on a page we never touched.  This runs
# INSIDE the chain, after the steps that write pages (refresh:links, chrome, stats, find-record:index), because those
# are what make most of a cycle's changed pages.  It never reddens the gate: any doubt logs a line and checks all.
gate_scope_check() {
  if [ "${TIER_MODE:-full}" = "full" ]; then return 0; fi
  # --- TIER: WHAT CHANGED RUNS IN FULL (hook c784, lane TIERFIX1) ---
  # A CHANGED check script checks EVERY page, not the pages this cycle changed.  c756 bought that by running the
  # whole full tier whenever any script changed, which is why the cycle tier never ran at all; c784 scopes the
  # promise to the step the change is in, and this is the check step's share of it.  The names are the check step
  # itself (validate.mjs and the three validators), the modules validate.mjs imports (stamp-chrome, deploy-allowlist,
  # reach-lib) and changed-pages.sh, which decides the scope.  tier_full_for also answers 0 on a full run, so this
  # cannot make a full run scope.  It never reddens the gate: the worst it does is check more than it had to.
  if tier_full_for validate.mjs registry-validate.mjs validate-documents.mjs validate-provenance-notes.mjs \
                   stamp-chrome.mjs deploy-allowlist.mjs reach-lib.mjs changed-pages.sh; then
    echo "$(date -u +%FT%TZ) gate-tier check NOT scoped: a check script changed since the last green run (${TIER_CHANGED_NAMES:-}) — the whole site is checked"
    return 0
  fi
  # --- end (hook c784, lane TIERFIX1) ---
  CPOUT=""
  if CPOUT="$("$(cd "$(dirname "$0")/ops" && pwd)/changed-pages.sh" 2> /dev/null)" && [ -n "$CPOUT" ] && [ -s "$CPOUT" ]; then
    MUSEUM_CHANGED_PAGES="$CPOUT"
    export MUSEUM_CHANGED_PAGES
    CHECKSTEP=check:cycle:scoped
    echo "$(date -u +%FT%TZ) gate-tier check scoped to $(wc -l < "$CPOUT" | tr -d ' ') changed page(s) — $CPOUT"
  else
    echo "$(date -u +%FT%TZ) gate-tier check NOT scoped (changed-pages declined) — the whole site is checked"
  fi
  return 0
}
# --- end check scope (c757) ---
# --- WHAT THE PRIVACY STEP READ (hook c785's resume, fixed: lane RESUMEFIX1, 2026-12-02) ---
# gate_privacy_inputs prints ONE line into this gate's own log, immediately before the privacy step runs: a content
# digest of every input the privacy matcher reads (the ledger WITH its scope column, the whole ledger-pending
# directory, scripts/ + ops/config.env + package.json, the two registries), from scripts/ops/privacy-inputs-sig.py.
# WHY: scripts/ops/red-handler.sh may RESUME this gate at its privacy step over a SCOPED file list, which is this
# gate's own verdict only if those inputs are byte-for-byte what the RED gate's privacy step read. The handler used to
# answer that from a snapshot taken after the red gate had already exited, keyed by ledger columns that left the scope
# column out, and two changes passed the resumed step while the full check failed (RHPARSEV1, 2026-12-02: a scope
# column edited in place; rows appended between that read and that snapshot). The handler now compares this line,
# whole, against the same helper's output at the resume -- and the resumed run below re-takes it once more at its own
# privacy step, so a change in the seconds between falls back to the WHOLE tree rather than reading the list.
# IT CANNOT REDDEN THE GATE: it reads files, writes nothing, returns 0 whatever happens, and prints md5 digests only --
# no path, no row, no term. It runs in a resumed run too (the chain line is the same one), so a resumed gate that comes
# back red carries its own digest for the attempt that follows.
gate_privacy_sig() { python3 -I "$(cd "$(dirname "$0")/ops" && pwd)/privacy-inputs-sig.py" 2>/dev/null; }
gate_privacy_inputs() {
  local sig
  sig=$(gate_privacy_sig) || sig=
  if [ -n "$sig" ]; then
    echo "$(date -u +%FT%TZ) gate-privacy-inputs $sig"
  else
    echo "$(date -u +%FT%TZ) gate-privacy-inputs UNREAD (no digest could be taken; a red handler will not resume this gate)"
  fi
  return 0
}
# --- end (lane RESUMEFIX1) ---
# --- RESUME AFTER A RED (hook c785, lane REDFAST1, 2026-11-18) ---
# GATE_RESUME_FROM=privacy: this run RESUMES the gate that went red at its privacy step, on the tree that gate itself
# built. scripts/ops/red-handler.sh is the only caller, and it sets it only where it has proved that nothing has
# written to the museum tree since that gate exited (its own stat fingerprint, taken before anything in the round can
# write) and that it repaired nothing itself this round. The five steps BEFORE privacy therefore ran, passed, and
# produced exactly the bytes on disk now, so re-running them can only reproduce them: they are skipped, and said to be
# skipped, in the gate's own log. privacy and every step AFTER it run here for real, and the whitespace strip, the
# digest and the stamp below are untouched -- the stamp still covers the exact bytes the commit will carry, and it is
# still written by this file and nowhere else.
# PRIVACY IS NOT WEAKENED. GATE_RESUME_PRIVACY_FILES, when set, is a file list for the privacy step and nothing else;
# red-handler.sh builds it as the red's own pages plus every page under the scope of any ledger row added since the
# red, and leaves it EMPTY -- so the whole tree is scanned here -- whenever a deny-like row was added, a scope cannot
# be bounded, or the ledger-pending fragments moved. Every file not in it was read by the red gate's own privacy step,
# minutes earlier, on these same bytes against this same ledger.
if [ -n "${GATE_RESUME_FROM:-}" ]; then
  [ "$GATE_RESUME_FROM" = privacy ] || { echo "gate: GATE_RESUME_FROM=$GATE_RESUME_FROM: privacy is the only resume point" >&2; exit 2; }
  eval "$(declare -f gate_step | sed '1s/^[^ (]*/gate_step_whole/')"
  gate_step() {
    local t0 rc
    case "$1" in
      build:data|refresh:links|chrome|stats|find-record:index)
        echo "$(date -u +%FT%TZ) gate-step $1 skipped (hook c785: resumed from $GATE_RESUME_FROM; the red gate ran it and these are its bytes)"
        return 0 ;;
      privacy)
        if [ -n "${GATE_RESUME_PRIVACY_FILES:-}" ] && [ -s "${GATE_RESUME_PRIVACY_FILES:-}" ]; then
          # lane RESUMEFIX1, 2026-12-02: the LAST word on the scope, taken HERE, at the read itself. The handler
          # compared the privacy inputs against what the red gate read and handed the digest it compared down in
          # GATE_RESUME_PRIVACY_SIG; if anything moved in the seconds since, or no digest can be taken now, this step
          # reads the WHOLE tree instead of the list. Fail closed, and it can only ever read MORE than the list.
          local rsig
          rsig=$(gate_privacy_sig) || rsig=
          if [ -z "${GATE_RESUME_PRIVACY_SIG:-}" ] || [ -z "$rsig" ] || [ "$rsig" != "$GATE_RESUME_PRIVACY_SIG" ]; then
            echo "$(date -u +%FT%TZ) gate-resume privacy NOT scoped (lane RESUMEFIX1: a privacy input moved since the red handler's compare, or no digest could be taken) — the WHOLE tree is read"
            gate_step_whole privacy
            return $?
          fi
          t0=$(date +%s)
          echo "$(date -u +%FT%TZ) gate-step privacy start (hook c785: resumed, over $(wc -l < "$GATE_RESUME_PRIVACY_FILES" | tr -d ' ') listed file(s))"
          npm run privacy -- --only-files "$GATE_RESUME_PRIVACY_FILES"; rc=$?
          echo "$(date -u +%FT%TZ) gate-step privacy done rc=$rc secs=$(( $(date +%s) - t0 ))"
          return $rc
        fi
        gate_step_whole "$@" ;;
      *) gate_step_whole "$@" ;;
    esac
  }
  echo "$(date -u +%FT%TZ) gate-resume (hook c785): from $GATE_RESUME_FROM; privacy reads ${GATE_RESUME_PRIVACY_FILES:-the whole tree}"
fi
# --- end resume (c785) ---
gate_step build:data && gate_step refresh:links && gate_scope_chrome && gate_step "$CHROMESTEP" && gate_step stats && gate_step find-record:index && gate_privacy_inputs && gate_step privacy && gate_scope_check && gate_step "$CHECKSTEP"
CODE=$?
# WARN-ONLY credit-context privacy scan (scripts/privacy-credit-warn.mjs,
# 2026-09-03). Never allowed to redden the gate: `|| true` swallows its exit
# code, and CODE (captured above) already holds the real chain result, so
# this line runs but cannot flip the verdict either way.
# c55 gate-step (D297): the warn-only credit-warn scan now runs detached AFTER the green stamp (end of this file).
if [ $CODE -ne 0 ]; then
  echo "GATE-RED (exit $CODE) — no stamp written; commits are blocked." >&2
  exit $CODE
fi

# The regen pipeline's own generated pages (cross-reference.mjs's per-entity
# character/title/unit pages, in particular) routinely leave trailing
# whitespace on blank template lines. The shared pre-commit hook's
# `git diff --cached --check` rejects that on any newly-added file, so a
# fresh entity's first commit can never pass otherwise. Strip trailing
# whitespace, after the regen and before the stamp, on ONLY the HTML files
# this commit actually touches (new + modified vs. HEAD) — never the whole
# site's stable pre-existing pages, which would turn every gate run into an
# unrelated whitespace diff across thousands of untouched files.
{
  git diff --name-only -z -- '*.html'
  git diff --cached --name-only -z -- '*.html'
  git ls-files --others --exclude-standard -z -- '*.html'
} | tr '\0' '\n' | grep -v '^\.claude/' | sort -u \
  | while IFS= read -r f; do [ -f "$f" ] && sed -i 's/[ \t]*$//' "$f"; done

# digest all tracked + untracked-unignored content, order-stable
# hook c648 (desk card D931, 2026-11-15; the wide form of D930 (a)): these data files are DERIVED and
# are no longer tracked, so `git ls-files -co --exclude-standard` no longer lists them -- but three of
# them are still deployed (r2-sync walks the filesystem, not git) and all of them are still read from
# disk by the builders and the validators. Naming them back into the digest keeps the gate stamp
# covering the exact bytes the publish uploads. scripts/gate.sh, scripts/r2-sync.mjs,
# .git/hooks/pre-commit and .git/hooks/pre-merge-commit carry this IDENTICAL clause; if one of them
# ever drifts, every publish is refused with "stamp mismatch" and the fix is to bring all four back
# into step. Each path is conditional on existing, so a fresh clone still digests.
DIGEST=$( { { git ls-files -co --exclude-standard -z; for f in data/characters.json data/shows.json data/appearances-index.json data/matches-index.json data/wanted.json; do if [ -f "$f" ]; then printf '%s\0' "$f"; fi; done; } | sort -z -u | xargs -0 sha1sum; } | sha1sum | cut -d' ' -f1 )
printf '%s\n' "$DIGEST" > "$STAMP"
echo "GATE-GREEN — stamp $DIGEST"
# --- GATE TIERS: the green-run stamp (hook c756, lane GATETIER1; re-cut by hook c784, lane TIERFIX1) ---
# The stamp is written HERE and nowhere else: after a GREEN gate, and never after a red one, so a RED never resets
# the weekly clock and never claims anything was checked.  c784: a GREEN CYCLE run records the stamp too, with the
# per-script digests of the run that was green, so the next cycle compares against the LAST GREEN RUN and not
# against the last green FULL run -- which is what made every cycle since 871 run the whole site.  Only a green FULL
# run moves full_epoch, the weekly clock; a cycle run carries the old one forward.  tier_stamp_write decides that
# from the tier it is handed, so this file names the tier and nothing more.
# hook c785: a RESUMED run skipped the generators and its privacy step may have read a listed set of pages, so it is
# not the whole-site run the green-run stamp records and it never writes one; the next run then decides its own tier
# exactly as it would have.
if [ -z "${GATE_RESUME_FROM:-}" ]; then tier_stamp_write "${TIER_MODE:-full}"; fi
# --- end (hook c784, lane TIERFIX1) ---
# c55 gate-step (D297): the WARN-ONLY credit-context scan, off the critical path. It never set the verdict, writes only
# the workshop's credit-warn-latest.tsv (read by nothing), and took ~24 min a gate. One at a time; log in the workshop.
# c355 (2026-10-15): started as `node scripts/privacy-credit-warn.mjs` and NOT through npm, at the lowest priority
# (nice -n 19, ionice -c3). The scan now takes 43-53 min, so with back-to-back cycles it is still running when the
# after-window job tries the between-cycles hooks -- and every hook's busy check refuses while any process matches
# `[n]pm run (gate|...|privacy)`, which the npm wrapper's own process title did. That is how one warn-only scan kept
# hook c352 busy for all 30 retries after window 498 and held the next cycle behind it. With no npm wrapper there is
# no `npm run` process to match, while a REAL gate, window, chain, check or `npm run privacy` step still matches; the
# one-at-a-time guard just below matches the .mjs by name, so it is unchanged and still the only start gate.
# credit-warn LEFT THE GATE (hook c754, lane GATEINC1)
# The gate started the warn-only credit-context scan detached at the end of every run. It never set the verdict (that
# is why it could be started after the stamp at all) and nothing read what it wrote -- the line two paragraphs up says
# so in this file's own words: "writes only the workshop's credit-warn-latest.tsv (read by nothing)". At 43-53 min of
# box CPU a cycle, on a 15 GB box shared with the lanes and the queue, that is the largest single thing the cycle paid
# for and nobody collected. THE COORDINATOR, 2026-11-17: "a detector nobody reads protects nothing, but I will not
# delete it." So it is NOT deleted and NOT weakened -- it is moved and it is read:
#   WHEN:  once a day, off the cycle path, through WORKSHOP_ROOT/tools/heavy-run.sh at the same nice -n 19 / ionice -c3
#          (tools/coordinator-2026-09-03/credit-warn-daily.sh, started by standing-check-slow.sh -- machinery cron
#          already runs every 30 min -- when the last scan is over 24 h old; no schedule of its own was added);
#   READ:  tools/coordinator-2026-09-03/standing-check.sh (the copy the heartbeat runs) prints
#          credit-warn-latest.tsv's row count every heartbeat, and goes red when the count GROWS or when the scan
#          has not run for over 48 h.
# The gate itself now starts nothing after the stamp. If the daily runner ever stops, the standing check says so --
# which is more than the old arrangement could do, because nothing was looking at its output at all.
