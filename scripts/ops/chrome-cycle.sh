#!/usr/bin/env bash
# THE MUSEUM — the CYCLE run's chrome step (hook c758, lane GATESPLIT2).
#
# GAVELS 2026-11-17: "EVERY CYCLE CHECKS WHAT CHANGED; THE WHOLE SITE ONCE A WEEK." `npm run chrome` is five
# whole-tree passes; the two expensive ones are scripts/stamp-chrome.mjs's own walk of every *.html in the tree, run
# twice (once plain, once --describe). Hook c758 scoped those two passes to the pages changed against HEAD, on the
# premise that a page's chrome is a pure function of (its own bytes, templates/chrome.html, its own repo path).
#
# THAT PREMISE IS FALSE, and since hook c957 (lane CHROMEFIX1, the coordinator, 2026-11-26) THE SCOPED PASS IS OFF BY
# DEFAULT: this script stamps the WHOLE tree every cycle. The chrome also reads data/promotions.json (every wing's
# crumb and heading label, its acronym, and the name+year COLLISION SUFFIX that appears on a wing's label when another
# wing with the same name and year is added), data/site-config.json (the robots line) and each page's wing language;
# all of them are cross-page inputs, so a change to one wing's registry row, or a landing that adds a wing, makes
# pages of ANOTHER wing stale though none of their bytes changed and none is in the changed list (INPUTS.txt in lane
# CHROMEFIX1 lists them all; that list is why the whole tree is stamped rather than a list of changed wings). Cycle
# 922's gate failed "chrome is out of date" on three untouched pages of one wing for exactly this reason: the
# validator checks the whole tree, the scoped step did not. MEASURED from gate logs: the chrome step took 56 s scoped
# (cycle 922, 824 pages) and 94 s and 180 s whole tree (cycles 904 and 918, about 186,000 and 189,000 pages), so the
# scoping saved 40 to 125 s of a gate of about 30 minutes, and one drift red costs a gate run, a fixer rerun and a
# stopped cycle. CHROME_CYCLE_SCOPED=1 in the environment restores the c758 scoped path exactly (undo).
#
# THIS SCRIPT IS THE CYCLE FORM OF `npm run chrome`, and it keeps the same five passes in the same order:
#   1. stamp-chrome.mjs           scoped to what changed
#   2. stamp-pager.mjs            WHOLE, unscoped — its pages come from the registry (promotions + essays) and each
#                                 page's nav depends on its NEIGHBOURS in the sequence, so scoping it by changed
#                                 pages would leave a neighbour's prev/next stale. It is not a tree walk.
#   3. stamp-promotion-headers.mjs  WHOLE, unscoped — driven by data/promotions.json, one wing index each.
#   4. stamp-translations.mjs     WHOLE, unscoped — walks promotions/*/{archive,rp} only, and each primary/bridge
#                                 PAIR must be seen together.
#   5. stamp-chrome.mjs --describe  scoped to what changed, re-derived AFTER 2-4, because those three rewrite the
#                                 very text a description is read from (stamp-chrome.mjs's own --describe comment).
#
# IT STAMPS THE WHOLE TREE, and says so in one line, whenever there is any doubt at all:
#   * scripts/ops/changed-pages.sh declines (rc 3: a deletion or rename anywhere, an empty list, a past-cap list, or
#     anything in git status it does not understand);
#   * templates/chrome.html, or anything under scripts/ or templates/, is modified in the work tree — a template or
#     stamper change re-stamps every page, which is exactly what cross-reference.mjs already forces for itself;
#   * the changed list exists but carries no page this stamper would walk.
# It can only ever stamp MORE pages than the scoping would, never fewer, so no doubt here can leave a page stale.
#
# rc: the rc of the first pass that failed (so `npm run chrome:cycle:scoped` fails the gate exactly as `npm run
# chrome` does), 0 when all five passed.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"            # .../museum/scripts/ops
CFG="$HERE/../../ops/config.env"
# shellcheck disable=SC1091
if [ -r "$CFG" ]; then . "$CFG"; fi
MUSEUM_ROOT="${MUSEUM_ROOT:-$(cd "$HERE/../.." && pwd)}"
WORKSHOP_ROOT="${WORKSHOP_ROOT:-$MUSEUM_ROOT/../archive}"
NODE_BIN="${NODE_BIN:-node}"
SAY() { echo "$(date -u +%FT%TZ) chrome-cycle: $*"; }

cd "$MUSEUM_ROOT" || { echo "chrome-cycle: no museum root" >&2; exit 1; }

# A change to the template or to any stamper re-stamps every page.  Both checks are PATHSPEC-NARROW on purpose:
# a whole `git status -uall` over this tree's 176k files costs tens of seconds, and this question is about two
# directories.  Any git failure refuses the scoping (the whole tree), as every other doubt here does.
scope_refused() {
  git rev-parse --is-inside-work-tree > /dev/null 2>&1 || return 0
  git diff --quiet HEAD -- templates scripts 2> /dev/null || return 0
  git ls-files --others --exclude-standard -- templates scripts 2> /dev/null | grep -q . && return 0
  return 1
}

# Prints the path of a changed-page list, or nothing.
changed_list() {
  local out="$1" p
  [ -r "$HERE/changed-pages.sh" ] || return 1
  p="$(CHANGED_PAGES_FILE="$out" bash "$HERE/changed-pages.sh" 2> /dev/null)" || return 1
  [ -n "$p" ] && [ -s "$p" ] || return 1
  printf '%s\n' "$p"
}

SCOPE=0
if [ "${CHROME_CYCLE_SCOPED:-0}" = "1" ]; then
  SCOPE=1
  if scope_refused; then
    SCOPE=0
    SAY "the template or a stamper is modified in the work tree — the WHOLE tree is stamped"
  fi
else
  SAY "the WHOLE tree is stamped every cycle (hook c957); CHROME_CYCLE_SCOPED=1 restores the scoped pass"
fi

L1=""
if [ "$SCOPE" = "1" ]; then
  L1="$(changed_list "$WORKSHOP_ROOT/ops-scratch/gate-chrome-pages.txt")" || L1=""
  if [ -n "$L1" ]; then
    SAY "pass 1 scoped to $(wc -l < "$L1" | tr -d ' ') changed page(s) — $L1"
  else
    SAY "changed-pages declined — the WHOLE tree is stamped"
  fi
fi

RC=0
run() {   # run <label> <node args...>
  local label="$1"; shift
  "$NODE_BIN" "$@"; local rc=$?
  [ "$rc" -ne 0 ] && { SAY "$label rc=$rc"; RC=$rc; }
  return $rc
}

if [ -n "$L1" ]; then
  run stamp-chrome scripts/stamp-chrome.mjs --only-files "$L1" || exit $RC
else
  run stamp-chrome scripts/stamp-chrome.mjs || exit $RC
fi
# A mark laid down between pass 1 and the three stampers: every page written from here on is newer than it.
REF="$WORKSHOP_ROOT/ops-scratch/.chrome-cycle-describe-ref"
mkdir -p "$(dirname "$REF")" 2> /dev/null
: > "$REF" 2> /dev/null || REF=""

run stamp-pager scripts/stamp-pager.mjs || exit $RC
run stamp-promotion-headers scripts/stamp-promotion-headers.mjs || exit $RC
run stamp-translations scripts/stamp-translations.mjs || exit $RC

# The describe pass reads the pages AS THEY NOW STAND, so its list is the first list PLUS every page written since
# the mark — which is exactly what the three stampers above just rewrote.  The second list is built with `find`
# rather than a second `git status -uall`, because the question here is "what has been written in the last minute",
# the tree has 176k files, and a whole status over it costs more than the pass it is scoping.  It can only ever be
# a SUPERSET of the pages whose bytes changed, never a subset: the first list is every page changed against HEAD,
# and the mark catches everything written after it.
L2=""
if [ "$SCOPE" = "1" ] && [ -n "$L1" ] && [ -n "$REF" ]; then
  L2="$WORKSHOP_ROOT/ops-scratch/gate-chrome-pages-describe.txt"
  { cat "$L1"
    find . \( -name .git -o -name .claude -o -name node_modules -o -name functions -o -name templates \) -prune \
      -o -name '*.html' -newer "$REF" -print 2> /dev/null | sed 's#^\./##'
  } | LC_ALL=C sort -u > "$L2.$$" && mv -f "$L2.$$" "$L2" || L2=""
  if [ -n "$L2" ] && [ -s "$L2" ]; then
    SAY "the --describe pass is scoped to $(wc -l < "$L2" | tr -d ' ') page(s) (the first list + what passes 2-4 wrote) — $L2"
  else
    L2=""
    SAY "the --describe list could not be built — the WHOLE tree is described"
  fi
fi
if [ -n "$L2" ]; then
  run stamp-chrome-describe scripts/stamp-chrome.mjs --only-files "$L2" --describe || exit $RC
else
  run stamp-chrome-describe scripts/stamp-chrome.mjs --describe || exit $RC
fi

exit $RC
