#!/usr/bin/env bash
# CHAIN — commit exactly the stamped tree, publish it, push it, then open the
# gate-free window.
#
#     scripts/ops/chain.sh [label] [--dry-run] [--no-window] [--no-push] [--no-publish]
#
# Order is load-bearing and is the order the scratchpad chain used:
#
#   1. refuse without a green stamp (the stamp IS the authorisation to commit)
#   2. npm run worker:headers   — stamp-stats rewrites _headers every cycle and
#      r2-sync refuses a headers.json that is stale against it. That refusal was
#      silent from chain 133 to chain 145 and the live site went three days
#      stale; the regeneration is a step of the chain now, not a thing someone
#      remembers.
#   3. git add -A && git commit -F ops/commit-stub.txt
#   3b. the data store (hook DONATE2, 2026-12-29): a copy of the three cross-reference
#      indexes, keyed by the commit hash, so the monthly donation can take the commit's
#      own copy at any hour instead of waiting all day for a clean data/. It never fails
#      the chain: every arm ends in a line.
#   4. r2-sync  (publish)   -> ops/DEPLOY-FAILED on failure
#   4b. RETIRED 2026-12-01 (hook c969, search cutover step 6b): the AI Search sync
#      launch is gone; 4c's D1 sync is the live search index. Rollback: CUTOVER.txt step 6 ROLLBACK
#   5. git push             -> ops/PUSH-FAILED  on failure
#   6. the gate-free window (scripts/ops/window.sh)
#
# Every stage is &&-guarded where a failure must stop the next stage; the commit
# is guarded by the stamp check with && and never with ';' (invariant 12).
#
# --dry-run prints the plan — the stub, the waves it would apply, the publish
# and push it would run — and changes nothing at all.
set -u
. "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
# BOUNDS (lane WATCHDOG1, 2026-11-19): r2-sync has been bounded since 2026-09-29 (cycle 216's stalled
# upload held the window for hours); the headers regen, the commit, the push and the window it opens were
# not. Each runs through ops_timed now, at its measured limit, and a timeout keeps the step's own failure
# path -- DEPLOY-FAILED, PUSH-FAILED, the WINDOW_RC line -- with a STEP-TIMEOUT line beside it.
. "${STEP_LIMITS_SH:-$(dirname "${BASH_SOURCE[0]}")/step-limits.sh}"

DRY=0 WINDOW=1 PUSH=1 PUBLISH=1 LABEL=""
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    --no-window) WINDOW=0 ;;
    --no-push) PUSH=0 ;;
    --no-publish) PUBLISH=0 ;;
    --*) echo "unknown flag $a" >&2; exit 2 ;;
    *) LABEL="$a" ;;
  esac
done
[ -n "$LABEL" ] || LABEL="$(date -u +%Y%m%d-%H%M%S)"

STUB="$MUSEUM_ROOT/ops/commit-stub.txt"
STAMP="$(cd "$MUSEUM_ROOT" && git rev-parse --git-dir)/gate-ok"
cd "$MUSEUM_ROOT" || exit 1

# ---- the plan ------------------------------------------------------------
if [ "$DRY" -eq 1 ]; then
  echo "== chain $LABEL — DRY RUN, nothing will be changed =="
  echo
  echo "museum root   : $MUSEUM_ROOT"
  echo "workshop root : $WORKSHOP_ROOT $([ -d "$WORKSHOP_ROOT" ] || echo '(absent — wave steps would no-op)')"
  echo "scratch root  : $SCRATCH_ROOT"
  echo "green stamp   : $([ -f "$STAMP" ] && cat "$STAMP" || echo 'NONE — the real chain would refuse here')"
  echo
  echo "-- commit stub ($STUB):"
  sed 's/^/   /' "$STUB"
  echo
  echo "-- tree: $(git status --porcelain | wc -l) path(s) would be staged by 'git add -A'"
  echo
  echo "-- would run: npm run worker:headers"
  echo "-- would run: git add -A && git commit -F ops/commit-stub.txt"
  [ "$PUBLISH" -eq 1 ] && echo "-- would run: node scripts/r2-sync.mjs --budget ${R2_SYNC_BUDGET:-35m}   (publish, bounded at ${R2_SYNC_TIMEOUT:-45m}; failure or partial -> ops/DEPLOY-FAILED)"
  [ "$PUSH" -eq 1 ] && echo "-- would run: git push origin $(git branch --show-current)   (failure -> ops/PUSH-FAILED)"
  echo
  if [ "$WINDOW" -eq 1 ]; then
    echo "-- would then open the gate-free window (scripts/ops/window.sh):"
    ready=0 applied=0
    while IFS= read -r w; do
      [ -n "$w" ] || continue
      if [ -f "$w/READY" ] && [ ! -f "$w/APPLIED" ]; then
        echo "     apply  $(basename "$w")"; ready=$((ready + 1))
      elif [ -f "$w/APPLIED" ]; then
        applied=$((applied + 1))
      fi
    done <<< "$(ops_wave_dirs)"
    echo "     $ready wave(s) READY and unapplied, $applied already applied"
    echo "     then: promotions-append, shard paths, frontier rows, the standing window fixers"
  fi
  echo
  echo "== end of plan (no commit, no publish, no push) =="
  exit 0
fi

# ---- 0. how did the LAST chain's detached search-index sync end? ---------
# lane D1SYNC1, 2026-12-09. The chain launches d1-search-sync detached and can never know its
# result (step 4 below); runs 986, 987 and 988 each died three seconds in and the chain still said
# "launched, detached" and "CHAIN DONE". Nobody was told for two days. So the FIRST thing a chain
# does now is read the newest d1-search-sync log and say, in one line, whether the index was
# actually updated. It is a report, never a gate: it cannot refuse, hold or slow the chain.
_D1H="$WORKSHOP_ROOT/ops-scratch/lanes/COORD/d1-sync-health.sh"
if [ -r "$_D1H" ]; then
  ops_say "chain $LABEL: last search-index sync :: $(bash "$_D1H" 2>&1 | head -1)"
else
  ops_say "chain $LABEL: last search-index sync :: ACT (the health check $_D1H is missing)"
fi

# ---- 1. the stamp is the authorisation -----------------------------------
[ -f "$STAMP" ] || { ops_say "chain $LABEL: NO GREEN STAMP — refusing to commit"; exit 2; }

# ---- 2. worker headers ---------------------------------------------------
ops_timed "preflight-step:worker:headers" 600 "$SCRATCH_ROOT/worker-headers$LABEL.log" -- npm run worker:headers > "$SCRATCH_ROOT/worker-headers$LABEL.log" 2>&1 \
  || ops_say "chain $LABEL: worker:headers FAILED — r2-sync will refuse a stale headers.json"

# ---- 3. the commit -------------------------------------------------------
# LC_ALL=C: the gate ran under C and the pre-commit digest sorts the file list,
# so the commit must share the locale or the stamp can never match.
export LC_ALL=C
ops_timed "chain:git-add" 900 "-" -- git add -A
# 2026-09-29: an empty tree diff is not a failure (cycles 212-215 stalled on it and skipped their windows)
if git diff --cached --quiet; then
  ops_say "chain $LABEL: nothing to commit (the tree already matches HEAD) — continuing to the window"
else
  ops_timed "chain:git-commit" 900 "-" -- git commit -q -F "$STUB" || { ops_say "chain $LABEL: COMMIT FAILED"; exit 3; }
  ops_say "chain $LABEL: committed $(git log --oneline -1)"
fi

# ---- 3b. the data store (hook DONATE2, the coordinator 2026-12-29) --------
# THE DONATION MUST NOT NEED A CLEAN WORKING TREE. Three of the five D931-untracked generated files
# (data/appearances-index.json, data/matches-index.json, data/wanted.json) are cross-reference.mjs's
# output: publish-public.sh cannot rebuild them inside its export (refresh:links is a whole-site pass,
# 1673 s and about 7 GB on chain 1069, which would also rewrite every generated page), and it used to
# take them out of the WORKING TREE, which is only right while data/ is clean -- so the monthly
# donation refused all day and December's waited from the 27th. RIGHT HERE, and nowhere else in the
# day, the working tree IS the commit: the gate wrote these three, the commit took everything else,
# and no window has opened yet. So a copy made here is the commit's by construction, and keyed by the
# commit hash it stays the commit's however far the tree moves afterwards.
# The other two (characters.json, shows.json) are NOT stored: publish-public builds them inside the
# export from its own committed shards in 21 s (hook DONATE2 there).
# IT CANNOT FAIL, STOP, SLOW OR REDDEN A LANDING. Every arm ends in a line and returns 0, never in an
# exit; the copy is bounded by its own timeout (DATA_AT_COMMIT_TIMEOUT_S, 300 s against a measured 3-10 s
# for 274 MB), so it can never hang a chain; it writes nothing the gate, the validators or
# standing-check read, and nothing at all under the museum tree.
# NOTHING IS EVER DELETED HERE, AND NO PART CAN PILE UP (reader JANITORV4's F3, 2026-12-29):
#   - an entry past the keep count is MOVED ASIDE into the house bin,
#     <workshop>/ops-scratch/trash/<day>-donate-store-<sha>/. There is no rm in this step, in any arm.
#   - the copy is written into ONE FIXED SLOT, <store>/.partial, which the NEXT run takes over (the three
#     names in it are fixed, so a dead run's bytes are simply overwritten). A chain killed mid-copy
#     therefore leaves at most ONE 274 MB part, never one per run, and it stands where a hand can read
#     or bin it.
#   - both readers ignore it: publish-public opens exactly <store>/<sha>/MD5SUMS, and the prune below
#     moves only a bare 40-hex name -- never .partial, never a stranger, never the entry just written.
STORE_ROOT="${DATA_AT_COMMIT_ROOT:-${WORKSHOP_ROOT:-$(dirname "$MUSEUM_ROOT")/archive}/ops-scratch/data-at-commit}"
STORE_KEEP="${DATA_AT_COMMIT_KEEP:-3}"
STORE_TRASH="${DATA_AT_COMMIT_TRASH:-${WORKSHOP_ROOT:-$(dirname "$MUSEUM_ROOT")/archive}/ops-scratch/trash}"
store_at_commit() {
  local sha dest part free_kb need_kb f bin
  sha=$(git rev-parse --verify HEAD 2>/dev/null) || { ops_say "chain $LABEL: data-at-commit: no HEAD to key the store on"; return 0; }
  [[ $sha =~ ^[0-9a-f]{40}$ ]] || { ops_say "chain $LABEL: data-at-commit: HEAD is not a 40-character hash"; return 0; }
  dest="$STORE_ROOT/$sha"
  [ -f "$dest/MD5SUMS" ] && { ops_say "chain $LABEL: data-at-commit: the store already holds ${sha:0:11}"; return 0; }
  need_kb=0
  for f in data/appearances-index.json data/matches-index.json data/wanted.json; do
    [ -f "$MUSEUM_ROOT/$f" ] || { ops_say "chain $LABEL: data-at-commit: $f is not in the tree; nothing stored"; return 0; }
    need_kb=$(( need_kb + $(du -k "$MUSEUM_ROOT/$f" | cut -f1) ))
  done
  mkdir -p "$STORE_ROOT" || { ops_say "chain $LABEL: data-at-commit: cannot make $STORE_ROOT"; return 0; }
  free_kb=$(df -Pk "$STORE_ROOT" | awk 'NR==2 {print $4}')
  [ "${free_kb:-0}" -ge $(( need_kb + 2 * 1024 * 1024 )) ] || { ops_say "chain $LABEL: data-at-commit: less than 2 GB would be left under $STORE_ROOT; nothing stored"; return 0; }
  part="$STORE_ROOT/.partial"                      # THE ONE FIXED SLOT (F3): taken over, never multiplied
  mkdir -p "$part/data" || { ops_say "chain $LABEL: data-at-commit: cannot open the .partial slot; nothing stored"; return 0; }
  for f in data/appearances-index.json data/matches-index.json data/wanted.json; do
    timeout "${DATA_AT_COMMIT_TIMEOUT_S:-300}" cp -p "$MUSEUM_ROOT/$f" "$part/$f" \
      || { ops_say "chain $LABEL: data-at-commit: the copy of $f did not finish; nothing stored, the part stands in $part for the next run to take over"; return 0; }
  done
  ( cd "$part" && LC_ALL=C md5sum data/appearances-index.json data/matches-index.json data/wanted.json > MD5SUMS ) \
    || { ops_say "chain $LABEL: data-at-commit: the md5s could not be written; nothing stored, the part stands in $part"; return 0; }
  mv -T "$part" "$dest" || { ops_say "chain $LABEL: data-at-commit: the entry could not be put in place; the part stands in $part"; return 0; }
  ops_say "chain $LABEL: data-at-commit: stored the three cross-reference indexes for ${sha:0:11} ($(( need_kb / 1024 )) MB) under $STORE_ROOT"
  ls -1dt "$STORE_ROOT"/* 2>/dev/null | sed -n "$(( STORE_KEEP + 1 )),\$p" | while IFS= read -r old; do
    [[ ${old##*/} =~ ^[0-9a-f]{40}$ ]] || continue
    { [ -d "$old" ] && [ -f "$old/MD5SUMS" ] && [ "$old" != "$dest" ]; } || continue
    bin="$STORE_TRASH/$(date +%F)-donate-store-${old##*/}"
    if mkdir -p "$STORE_TRASH" && mv -T "$old" "$bin"; then
      ops_say "chain $LABEL: data-at-commit: moved the old entry ${old##*/} aside to $bin (nothing deleted)"
    else
      ops_say "chain $LABEL: data-at-commit: the old entry ${old##*/} could not be moved aside; it stands where it is"
    fi
  done
  return 0
}
store_at_commit

# ---- 4. publish ----------------------------------------------------------
if [ "$PUBLISH" -eq 1 ]; then
  # Bounded (2026-09-29, cycle 216: a stalled upload held the window for hours).
  # GNU timeout signals its own process group, so node AND its wrangler children
  # end. A failed or timed-out publish marks DEPLOY-FAILED and the chain
  # continues: the commit stands and the next chain's r2-sync diffs against the
  # bucket's manifest.
  # Checkpointed (2026-10-04, chain 248: a 91,198-put diff timed out at put 5,800
  # with nothing recorded, so every later chain redid the same diff). r2-sync's
  # --budget, set BELOW the timeout, stops new puts, drains, writes a checkpoint
  # manifest (old manifest + confirmed puts) and exits 5; the next chain carries on
  # from it. The 10 min between budget and timeout cover the drain and the final
  # checkpoint write; a hard timeout still loses at most the last checkpoint
  # interval (500 puts or 2 min), never the run.
  # hook c219 (D495): a ONE-SHOT yes for r2-sync's >10% prune guard. The flag file is consumed (removed) before the run,
  # so it applies to exactly one chain. Create it only on the Janitor's word.
  R2_YES=""; _yes_flag="${WORKSHOP_ROOT:-$(dirname "$MUSEUM_ROOT")/archive}/ops-scratch/R2-SYNC-YES-ONCE"   # hook c289: derived from the museum root
  if [ -e "$_yes_flag" ]; then rm -f "$_yes_flag" && R2_YES="--yes" && ops_say "chain $LABEL: r2-sync runs once with --yes (D495 flag consumed)"; fi
  timeout -k 120 "${R2_SYNC_TIMEOUT:-45m}" node scripts/r2-sync.mjs --budget "${R2_SYNC_BUDGET:-35m}" $R2_YES > "$SCRATCH_ROOT/r2-sync$LABEL.log" 2>&1
  rrc=$?
  # hook c233 (D495): the yes is for one COMPLETED run. A partial or timed-out run deletes nothing (deletes follow the
  # puts), so the flag is written back and the next chain carries the same yes.
  if [ -n "$R2_YES" ] && { [ "$rrc" -eq 5 ] || [ "$rrc" -eq 124 ] || [ "$rrc" -eq 137 ]; }; then
    date -u +%FT%TZ > "$_yes_flag" && ops_say "chain $LABEL: r2-sync ended partial (rc=$rrc); the D495 yes carries to the next chain"
  fi
  ops_say "chain $LABEL: r2-sync rc=$rrc :: $(grep -E 'r2-sync: (done|PARTIAL)' "$SCRATCH_ROOT/r2-sync$LABEL.log" | tail -1)"
  if [ "$rrc" -ne 0 ]; then
    case "$rrc" in
      3) why="the bucket's manifest could not be read (retried) — nothing uploaded; the next chain retries" ;;
      4) why="the bucket reports NO manifest — a full upload needs a deliberate 'r2-sync --first-run'" ;;
      5) why="PARTIAL — the ${R2_SYNC_BUDGET:-35m} budget ran out; progress kept in the checkpointed manifest, the next chain carries on: $(grep -oE '[0-9]+ put\(s\) and [0-9]+ delete\(s\) remain' "$SCRATCH_ROOT/r2-sync$LABEL.log" | tail -1)" ;;
      124|137) why="timed out after ${R2_SYNC_TIMEOUT:-45m} — partial; the manifest holds the last checkpoint, the next chain carries on from it" ;;
      *) why="see $SCRATCH_ROOT/r2-sync$LABEL.log" ;;
    esac
    printf '%s rc=%s chain=%s %s\n' "$(date -u +%FT%TZ)" "$rrc" "$LABEL" "$why" > "$MUSEUM_ROOT/ops/DEPLOY-FAILED"
    if [ "$rrc" -eq 5 ]; then st="DEPLOY PARTIAL"; else st="DEPLOY FAILED"; fi
    ops_say "chain $LABEL: $st rc=$rrc ($why) — $(tail -2 "$SCRATCH_ROOT/r2-sync$LABEL.log" | tr '\n' ' ')"
  else
    rm -f "$MUSEUM_ROOT/ops/DEPLOY-FAILED"
  fi
fi

# ---- 4b. RETIRED: the AI Search sync (D294, hook c85; removed by hook c969) --
# The AI Search sync (scripts/ops/ai-search-sync.py) was retired on 2026-12-01 by the
# search cutover (AI Search out, D1 in; CUTOVER.txt step 6b): no chain launches it.
# The live search index is the D1 sync of 4c below. ROLLBACK: CUTOVER.txt step 6
# ROLLBACK (delete net/ai-search/SYNC-OFF and restore the launch block from the
# c969 backup, chain.sh.bak-20261201-c969).

# ---- 4c. the D1 text-search index (CUTOVER step 4, hook c966) --------------
# DETACHED, exactly as 4b above: scripts/ops/d1-search-sync.py brings the D1
# full-text index (database museum-search, table pages + pages_fts) in step
# with what r2-sync has just published -- deletions first, then the changed
# texts, in part rows. The chain never waits for it and never reads its exit,
# so a failed or slow index update cannot hold up or fail the commit, the
# publish, the push or the window. It marks
# $WORKSHOP_ROOT/net/d1-search/SYNC-FAILED when it fails, and does nothing at
# all while net/d1-search/SYNC-OFF exists; the next chain run recomputes the
# whole diff. Not launched after a failed publish. Both indexes are kept in
# step until the cutover drops the AI Search one (CUTOVER step 6).
if [ "$PUBLISH" -eq 1 ] && [ -f "$OPS_DIR/d1-search-sync.py" ]; then
  case "${rrc:-1}" in
    0|5)
      # 203<&- (hook c804): the cycle holds cycle.lock on fd 203 for its whole life, and this is
      # another child that OUTLIVES the cycle. Without the close it would inherit that fd and go on
      # holding cycle.lock after the cycle had ended -- the false-busy defect c789 was cut to end.
      setsid nohup python3 "$OPS_DIR/d1-search-sync.py" --label "$LABEL" > "$SCRATCH_ROOT/d1-search-sync$LABEL.log" 2>&1 < /dev/null 203<&- &
      # lane D1SYNC1, 2026-12-09: the line says what it can honestly say. The job is detached, so
      # this chain never learns how it ended; the next chain's step 0 reads its log and says so.
      ops_say "chain $LABEL: d1-search-sync launched, detached (pid $!; log d1-search-sync$LABEL.log)"
      ops_say "chain $LABEL: d1-search-sync result NOT KNOWN to this chain (it is detached): the next chain's step 0, or bash \$WORKSHOP_ROOT/ops-scratch/lanes/COORD/d1-sync-health.sh, says whether the index was updated" ;;
    *) ops_say "chain $LABEL: d1-search-sync not launched (r2-sync rc=${rrc:-?})" ;;
  esac
fi

# ---- 5. push -------------------------------------------------------------
# hook c161 (2026-10-08): GitHub is the backup and mirror source, not the deploy path (r2-sync publishes), and an hourly push
# was spending the month's Actions minutes in eight days. Push at most once per 20 hours; commits stay local between pushes.
# A file PUSH-NOW in the scratch root forces a push on the next chain; both live in the scratch root, never in the museum tree.
LAST_PUSH_FILE="$SCRATCH_ROOT/last-push.epoch"
if [ "$PUSH" -eq 1 ] && [ ! -f "$SCRATCH_ROOT/PUSH-NOW" ] && [ -s "$LAST_PUSH_FILE" ] \
   && [ $(( $(date +%s) - $(cat "$LAST_PUSH_FILE" 2>/dev/null || echo 0) )) -lt 72000 ]; then
  ops_say "chain $LABEL: push deferred (pushes run at most once per 20 hours; last $(date -d @"$(cat "$LAST_PUSH_FILE")" '+%F %H:%M'))"
  PUSH=0
fi
if [ "$PUSH" -eq 1 ]; then
  BR="$(git branch --show-current)"
  # hook c648 (desk card D931, 2026-11-15): THE 90 MB WARN, before the push, so the machine finds the
  # next too-big file instead of a refused push finding it. GitHub refuses any file over 100 MB; this
  # names every tracked blob in the unpushed range that has passed 90 MB and goes on pushing (a warn,
  # never a block: the push itself is the authority on what GitHub takes). The fix for a named file is
  # almost always that it is generated and should stop being tracked (D930 (a), D931); anything else is
  # a desk question.
  C648_BIG=$(git rev-list --objects "origin/$BR..$BR" 2>/dev/null \
    | git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' 2>/dev/null \
    | awk '$1 == "blob" && $2 + 0 >= 94371840 { p = $0; sub(/^[^ ]+ [^ ]+ /, "", p); printf "%s (%s bytes)\n", p, $2 }' \
    | sort -u)
  if [ -n "$C648_BIG" ]; then
    ops_say "chain $LABEL: WARNING (hook c648): a tracked blob in origin/$BR..$BR has passed 90 MB; GitHub refuses any file over 100 MB:"
    printf '%s\n' "$C648_BIG" | while IFS= read -r c648_l; do ops_say "chain $LABEL:   $c648_l"; done
  fi
  ops_timed "chain:git-push" 1800 "$SCRATCH_ROOT/push$LABEL.log" -- git push -q origin "$BR" 2>> "$SCRATCH_ROOT/push$LABEL.log"
  prc=$?
  ops_say "chain $LABEL: push rc=$prc :: $(git rev-list --count "origin/$BR..$BR" 2>/dev/null) ahead"
  if [ "$prc" -ne 0 ]; then date > "$MUSEUM_ROOT/ops/PUSH-FAILED"; else rm -f "$MUSEUM_ROOT/ops/PUSH-FAILED" "$SCRATCH_ROOT/PUSH-NOW"; date +%s > "$LAST_PUSH_FILE"; fi
fi

ops_say "CHAIN $LABEL DONE"

# ---- 5c. the check-owed pass (HOOK c830, lane PQWIN1, 2026-11-20; GAVELS STANDING 2026-11-17 MACHINERY IS THE
# COORDINATOR'S and QUEUE FIRST) -----------------------------------------
# THE ROOT. window.sh reads READY ONCE, at its own start (its line 80, window 164's rule). A wave a lane fixed
# during this cycle's preflight (~20 min) or gate (~60-75 min) could not be marked READY then: prequeue-laws.sh
# exits 9 while a live tree writer or the gate's heavy box (c808) runs, and mark-ready.sh refuses without a fresh
# passing verdict (c822). So the fix was done in time and the wave still waited a WHOLE further cycle.
# THIS IS THE ONE PLACE WHERE NEITHER HOLDS: the gate has ended and released its heavy box, and the window's
# writes have not begun. The pass runs the full law set (prequeue-laws.sh, serial, one at a time -- c737's rule
# is untouched) on each listed, unlanded, not-READY wave whose elders are APPLIED or READY, and marks READY
# (mark-ready.sh, so the c822 verdict and the commit line are checked exactly as always) the ones that pass.
# BOUNDED, so a long list never starves the window it sits in front of: check-owed.sh runs at most 6 law sets and
# 900 s of its own, tested before each set starts, and ops_timed kills the step at 1200 s. Waves it does not
# reach stay listed and the next cycle's pass takes them; nothing is ever dropped.
# IT CANNOT RACE A WRITER: it runs inside the cycle, which holds cycle.lock on fd 203 for its whole life, and
# prequeue-laws.sh's own busy check stands over it unchanged.
# IT NEVER FAILS THE CHAIN: nothing is guarded on its rc, which is recorded as CHECK_OWED_RC. The tool lives in
# the workshop, so a clone with no workshop simply has no step here.
if [ "$WINDOW" -eq 1 ]; then
  CHECK_OWED="${CHECK_OWED_SH:-${WORKSHOP_ROOT:-$(dirname "$MUSEUM_ROOT")/archive}/tools/coordinator-2026-09-03/check-owed.sh}"
  # THE PASS'S TIME, FROM ONE VARIABLE (lane PASSTIME1, 2026-11-24). MEASURED: the bound that stopped this pass
  # was never the 6-set MAX (2 of 27 passes over 7 days) but the RESERVE against the 900 s budget -- a set starts
  # only with 600 s left, so the pass has a 300 s START WINDOW, of which listing+admission takes a median 59 s.
  # At a median 54 s a law set that is 2-4 sets a cycle against 218 owed waves (cycle 900: 2 run, 218 left).
  # THE COUNT IS NOT A BOUND (lane LAWCAP1, hook c940, 2026-11-24). MEASURED on check-owed901.log: the pass ran
  # its 60 law sets 06:53:09 to 07:33:20 -- 2411 s, about 40 s a set -- marked 42 READY, then refused 98 further
  # listed waves for the COUNT alone with 1189 s of its 3600 s budget unspent. So MAX is one set per SECOND of
  # budget: it cannot bind inside the 4380 s ceiling, leaving the BUDGET and its 600 s RESERVE the only bounds.
  # CHECK_OWED_PASS_S is the whole knob: the pass's budget; its MAX set past binding as above; and this step's
  # kill at budget + 600 s, which is one law set's own CHECK_OWED_PQ_TIMEOUT_S. RESERVE is unchanged at 600 s --
  # it IS that one law set's time.
  # THE CEILING: cycle:chain-with-window is 34500 + the chain before this step (measured max 480 s over the last
  # cycles) + this step's kill + two 30 s kill graces <= 40020 s (step-limits.tsv), so the budget is capped at 4380 s.
  # THE SWITCH BACK: CHECK_OWED_PASS_S=900 takes this step's old path byte for byte -- no env word is set and the
  # kill is the literal 1200 again.
  CHECK_OWED_PASS_S=${CHECK_OWED_PASS_S:-3480}
  # (verifier PASSVERIFY1) a leading zero would break the arithmetic below and stop the chain before the window, and
  # an uncapped value could pass the chain's own limit: both fall to a safe value here.
  case "$CHECK_OWED_PASS_S" in ''|*[!0-9]*|0*) CHECK_OWED_PASS_S=900 ;; esac
  # CHAINPQT1: budget and cap 3,480 s, not 3,600 and 4,380: 34,500 + 480 + this step's kill (3,480 + 1,500) + 60 = 40,020.
  [ "$CHECK_OWED_PASS_S" -le 3480 ] 2>/dev/null || CHECK_OWED_PASS_S=3480
  # CHAINPQT1 (the coordinator, 2026-12-22): ONE LAW SET OF THIS PASS GETS WHAT THE OFF-CYCLE DRAIN GIVES IT, 1,500 s
  # (check-owed-drain.sh: DGIVEUP + 600), not check-owed.sh's default 600: blocks of 38 and 39 pages were killed at
  # 600 s on 2026-12-22 with land-check.py alone at 496 s, ten minutes of the pass each and no verdict. The step's own
  # wall below moves with it, so a set begun with RESERVE left is never cut by the wall. Switch back:
  # CHECK_OWED_PASS_PQT=600, or CHECK_OWED_PASS_S=900 (the old path sets no env word at all, as before).
  CO_PQT=${CHECK_OWED_PASS_PQT:-1500}; case "$CO_PQT" in ''|*[!0-9]*|0*) CO_PQT=1500 ;; esac
  if [ "$CHECK_OWED_PASS_S" = 900 ]; then CO_W=""; CO_KILL=1200
  else CO_W=1; CO_KILL=$(( CHECK_OWED_PASS_S + CO_PQT )); fi
  if [ -f "$CHECK_OWED" ]; then
    ops_timed "chain:check-owed" "$CO_KILL" "$SCRATCH_ROOT/check-owed$LABEL.log" -- \
      env ${CO_W:+CHECK_OWED_BUDGET_S=$CHECK_OWED_PASS_S} ${CO_W:+CHECK_OWED_MAX=$CHECK_OWED_PASS_S} ${CO_W:+CHECK_OWED_PQ_TIMEOUT_S=$CO_PQT} \
      bash "$CHECK_OWED" pass > "$SCRATCH_ROOT/check-owed$LABEL.log" 2>&1
    ops_rc_line CHECK_OWED "$?" "$SCRATCH_ROOT/check-owed$LABEL.log"
    ops_say "chain $LABEL: check-owed pass :: $(tail -1 "$SCRATCH_ROOT/check-owed$LABEL.log" 2>/dev/null | cut -c1-200)"
  fi
fi

# ---- 6. the gate-free window --------------------------------------------
if [ "$WINDOW" -eq 1 ]; then
  ops_timed "cycle:window" 34140 "$SCRATCH_ROOT/window$LABEL.log" -- bash "$OPS_DIR/window.sh" "$LABEL"
  ops_rc_line WINDOW "$?" "$SCRATCH_ROOT/window$LABEL.log"
fi
