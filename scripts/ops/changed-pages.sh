#!/usr/bin/env bash
# THE MUSEUM — the cycle run's CHANGED-PAGE LIST (hook c757, lane GATETIER1).
#
# GAVELS 2026-11-17: "EVERY CYCLE CHECKS WHAT CHANGED; THE WHOLE SITE ONCE A WEEK." This script is the one place that
# answers "what changed", for scripts/gate.sh's check step and nothing else. It prints ONE path on stdout — a file
# holding one repo-relative page path per line, the list scripts/validate.mjs's own --only-files pass (hook c340/c359)
# takes — and exits 0. On ANY doubt it exits 3 and prints the reason on stderr, and the caller runs the whole tree.
#
# WHY THIS IS SOUND, in validate.mjs's own words (its --only-files header): "a page whose bytes are unchanged since the
# last green gate can only change verdict if one of its links resolves to a path that was REMOVED, and a caller that
# scopes must escalate on any removal." So:
#   * the list is every ADDED or MODIFIED *.html in the tree, tracked or not (git status, -uall);
#   * ANY deletion or rename of ANY path (not just a page) exits 3 — a removal can break a link on a page we did not
#     touch, and that is a 404 a reader hits, which is the per-cycle class;
#   * an empty list exits 3 (validate's targeted pass fails closed on an empty list, and a tree with nothing changed
#     is the cheap case anyway);
#   * more than CHANGED_CAP changed pages exits 3 — past that the whole-tree pass is the cheaper of the two;
#   * no git, or git saying anything this script does not understand, exits 3.
# The whole-tree blocks of validate.mjs that are not page loops (the stylesheet's integrity, the top-level allowlist,
# data/*.json shapes, the nothing-living-is-served rule) run in the targeted pass too; they are not scoped by this.
#
# It MUST be called after the steps that write pages (build:data, refresh:links, chrome, stats, find-record:index) and
# immediately before check, because those steps are what make most of a cycle's changed pages.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG="$HERE/../../ops/config.env"
# shellcheck disable=SC1091
if [ -r "$CFG" ]; then . "$CFG"; fi
MUSEUM_ROOT="${MUSEUM_ROOT:-$(cd "$HERE/../.." && pwd)}"
WORKSHOP_ROOT="${WORKSHOP_ROOT:-$MUSEUM_ROOT/../archive}"

CAP="${CHANGED_CAP:-20000}"
OUT="${CHANGED_PAGES_FILE:-$WORKSHOP_ROOT/ops-scratch/gate-changed-pages.txt}"
mkdir -p "$(dirname "$OUT")"

cd "$MUSEUM_ROOT" || { echo "changed-pages: no museum root" >&2; exit 3; }
command -v git > /dev/null 2>&1 || { echo "changed-pages: no git" >&2; exit 3; }
git rev-parse --is-inside-work-tree > /dev/null 2>&1 || { echo "changed-pages: not a work tree" >&2; exit 3; }

ST="$(git -c core.quotePath=false status --porcelain=1 -uall 2>/dev/null)" || {
  echo "changed-pages: git status failed" >&2; exit 3; }

# A removal or a rename anywhere: no scoping this cycle.
if printf '%s\n' "$ST" | grep -qE '^(.?D|D.|R.|.R)'; then
  echo "changed-pages: a path was deleted or renamed — the whole tree is checked" >&2
  exit 3
fi
# Anything git reports that is not added/modified/untracked/typechange: no scoping this cycle.
if printf '%s\n' "$ST" | grep -vE '^(\?\?|[AM ][AM ]|[AM][AMT]|[ AM]T) ' | grep -q .; then
  echo "changed-pages: git status carries a state this scoping does not cover — the whole tree is checked" >&2
  exit 3
fi

TMP="$OUT.$$"
printf '%s\n' "$ST" | sed -E 's/^.{3}//' | grep -E '\.html$' | sed 's#^\./##' | LC_ALL=C sort -u > "$TMP" || true
N="$(wc -l < "$TMP" | tr -d ' ')"
if [ "$N" -eq 0 ]; then
  mv -f "$TMP" "$OUT.declined" 2> /dev/null || true
  echo "changed-pages: no changed page — the whole tree is checked" >&2
  exit 3
fi
if [ "$N" -gt "$CAP" ]; then
  mv -f "$TMP" "$OUT.declined" 2> /dev/null || true
  echo "changed-pages: $N changed pages is past the $CAP cap — the whole tree is checked" >&2
  exit 3
fi
mv -f "$TMP" "$OUT"
echo "$OUT"
