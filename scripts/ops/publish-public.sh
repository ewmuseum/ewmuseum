#!/usr/bin/env bash
# scripts/ops/publish-public.sh: publish a scanned snapshot of the museum's committed tree to the PUBLIC repository.
#
# THE RULINGS (the Janitor, archive of rulings 2026-10-07):
#   D429 "repos too, index from day one": the repositories open with the site, on a fresh history.
#   D433 "as recommended" (1A, 2a, 3 replace):
#     1A  the cycle keeps committing to the PRIVATE repository exactly as now; a separate, scanned step (this script)
#         publishes snapshots of the clean tree to the PUBLIC repository.
#     2a  the public repository leaves out CLAUDE.md, ops/lane-rules/ and the commit stub (ops/commit-stub.txt); it keeps the
#         site, its data, the scripts that build and check it, SCHEMA and the other docs, with workshop folder names scrubbed.
#   D463 (the Janitor, desk send 2026-10-09; hook c190), note verbatim: "I think curation.md should be limited to our private
#     repo and workshop and not served." So the snapshot ALSO leaves out CURATION.md and docs/LAW-INDEX.md -- the law finding
#     aid, which restates the principles and lists the withheld file's own anchors. The public law is curation.html.
#     docs/CODEX.md joins them on the same rule (hook c390, CURATION v143 #current-law-codex): the codex IS the law in its
#     current form, so it is the last file that may go public while CURATION.md stays private.
#     3   the old personal GitHub account name is replaced by the museum's own organization everywhere it appears.
#
# hook DONATE3 (the coordinator, 2026-12-29): WHAT THE PUBLIC COPY LEAVES OUT IS NOW ONE LIST, AND ONE ONLY.
#   The December donation refused at 23:30 on two files that are not pages at all: ops/match-anchors-places.tsv (the
#   readers' intake, which COPIES LINES OF SERVED PAGES, so the names in those pages stand in it as plain non-served
#   text: classes takedown, username, operator-word) and ops/source-link-nonexistent.txt (one operator-word inside a
#   dead address). The scan did its duty and is not loosened by a line of this change: no class is dropped, no hit is
#   excused. The two tables are WORKSHOP TABLES -- an intake and a mend list -- and they simply do not belong in a
#   public snapshot, so they JOIN the files it leaves out. Until tonight that list was written out FIVE times (the
#   removal, the check that they are gone, the changed-file list's own filter, the line the script prints, and this
#   comment), which is five chances to add a file to four of them. It is now the array EXCLUDE, below step 3, and
#   every one of those five places reads it. NOTHING THE EXPORT RUNS AND NO READER OF THE PUBLIC COPY NEEDS EITHER
#   FILE: see the EXCLUDE comment for the four programs that read them and what each does when the file is not there.
#   The same hook also puts the NON-SERVED scan FIRST (step 4) and guards the next new table (step 3c).
#
# WHAT IT DOES (nothing here touches the private repository, its working tree, its stamp or its remotes):
#   1. takes the private HEAD (every commit there passed the pre-commit hook, which refuses any tree the gate did not stamp
#      green; when the stamp file still holds HEAD's digest it says so);
#   2. exports it with `git archive` into a fresh directory under PUBLISH_WORK (outside both repositories), then
#      fills in the five D931-untracked generated data files the archive cannot carry: two are BUILT inside the
#      export from its own committed shards and three come from chain.sh's per-commit store (hook DONATE2, below).
#      Nothing after `git archive` reads the live working tree on that road, so the donation no longer waits for a
#      clean data/ and may run at any hour;
#   3. removes everything the array EXCLUDE names (and any *.orig) and checks it is gone; 3c leaves out, BY NAME IN THE
#      OUTPUT, any file under ops/ that the last public snapshot did not carry (hook DONATE3);
#   4. scans the export, THE NON-SERVED FILES FIRST and a hit among them refusing AT ONCE, before a served file is read
#      (hook DONATE3: tonight the answer that two workshop tables were wrong took two and a half hours, all of it the
#      served takedown read); then the served files, exactly as before. ANY hit in a refusal class REFUSES (exit 3,
#      nothing committed). Same classes, same report, same exit code. The classes, never printing a match:
#        abs-local     the machine's own absolute paths (the museum, the workshop, $HOME, /home|/Users/<user>, the agent tmp),
#                      every file
#        home-path     any /home/<x>/ or /Users/<x>/ path, every non-served file
#        username      the local username as a word, every non-served file (the served prose may use the plain word)
#        workshop      a workshop path (archive/<x>, the workshop's own collection folders), every file; a served page's own
#                      address (promotions/<wing>/archive/...), a wing-relative page (archive/<x>.html) and a forum
#                      archive/index.php URL are not paths and never match
#        c111-data     the gate's PATH-SCRUB check (hook c111) on data/*.json and data/shards/*/*.json, both halves refusing
#        secret-shape  key/token shapes, private-key blocks, a high-entropy credential assignment, a key file by name
#        secret-value  the values of the local untracked secret files (.dev.vars, worker/.dev.vars, PUBLISH_SECRET_VALUES_FILE)
#        operator-word the word the operation once used for the Janitor (built below, never spelled), every non-served file
#        old-account   the old personal GitHub account name, by fingerprint (sha1), every file and the commit message
#        privacy-page  privacy-lookup.py `page` over every non-served file: a deny row (any deny status) with no covering
#                      allow and not memorial-exempt, or a takedown-library count; an annotation row (a deny wording that is
#                      not the exact word 'deny') defers to the exact deny row(s) for its term, checked on their own scope,
#                      and refuses only when no exact deny row for the term exists (land-check.py L-PRIVSTATUS; hook c164)
#        takedown      privacy-lookup.py `takedown`: a non-served file with any count refuses; a served file with a full-name
#                      hit refuses (bare/fused/residual counts on served pages are reported: those pages pass the live gate and
#                      the site already serves them); a full-name hit is the library's full-name form, plus an engine's "Mr."
#                      form only on its subject's own page (the engine's rewrite itself leaves a Mr. form on a page not about
#                      him: reported, not refused; hook c164); served files are scanned whole on the first snapshot and with --full,
#                      otherwise those new or changed since the last public snapshot
#        size          a file over 100 MB (GitHub refuses it); a file step 3b compresses is checked by its .gz
#   3b. (hook c642, the Janitor's D919 (a)) carries every file over 100 MB (100 x 1024 x 1024 bytes, the size class's own
#      limit, GitHub's) as <name>.gz (gzip -9 -n: no name or time stored, the same bytes every run) and adds one line to the
#      public copy's README.md naming each such file and how to open it (gunzip). The scans read the plain file (its text
#      is what they check; the .gz is not read twice); it leaves the export once the scan has run. The private
#      repository, its working tree and the live site keep the plain file;
#   5. writes ONE commit in the local public clone (PUBLIC_CLONE, a bare repository; created with `git init --bare` on the
#      first run, which makes a fresh root): its tree is exactly the scanned export, its parent the clone's main (later runs add
#      one commit on top; public history is never rewritten), authored and committed as the museum (the private repo's own
#      user.name/user.email, signed when the private repo signs), message "Museum snapshot <date> (<private HEAD short sha>)"
#      plus the attribution trailer the chain's HEAD commit carries;
#   6. prints what a push would send. Pushing is the separate flag --push: a plain fast-forward `git push origin main`, never
#      a force push, run only when the scans of this same run passed.
#
# Usage: publish-public.sh [--scan-only] [--full] [--keep] [--push]
#   --scan-only  scan, report, commit nothing.   --full  scan every served file with the takedown libraries.
#   --keep       keep the export directory.      --push  push main to the public remote after the commit (never default).
# Environment (no machine path is written in this file):
#   MUSEUM_ROOT          the private repository (default: the repository this script sits in)
#   WORKSHOP_ROOT        the workshop, for the privacy ledger (default: the folder named archive beside the repository)
#   PRIVACY_LOOKUP       privacy-lookup.py (required; the workshop's read-only lookup tool)
#   PUBLIC_CLONE         the local bare clone of the public repository (required; created on the first run)
#   PUBLIC_REMOTE_URL    the public repository's URL, set as the clone's origin when it is created (needed only for --push)
#   PUBLISH_WORK         where the export goes (default ${TMPDIR:-/tmp}; must be outside both repositories)
#   PUBLISH_SECRET_VALUES_FILE  optional: a local file, one secret value per line, scanned for and never printed
#   PUBLISH_MIN_FREE_GB  memory floor (default 4)     PUBLISH_JOBS  parallel takedown scanners (default 1)
#   NODE_BIN             the DIRECTORY holding node for the in-export build:data, as ops/config.env means it
#                        (hook DONATE2; default: node on PATH. A path to the program itself is accepted too)
#   PUBLISH_BUILD_HEAP_MB  that build's heap cap (default 4096; the build's measured peak is 2.1 GB)
#   PUBLISH_DATA_STORE   the per-commit store of the three cross-reference indexes chain.sh writes
#                        (hook DONATE2; default WORKSHOP_ROOT/ops-scratch/data-at-commit)
#   PUBLISH_SKIP_SERVED_TAKEDOWN=1  allowed only with --scan-only (a quick read of the other classes)
# hook c164 (2026-10-08, the D460 launch scan): the annotation-row, engine Mr.-form and config.env rules above.
set -u
TAG=publish-public
die() { echo "$TAG: $*" >&2; exit "${RC:-1}"; }
SCAN_ONLY=0; FULL=0; KEEP=0; PUSH=0
for a in "$@"; do
  case "$a" in
    --scan-only) SCAN_ONLY=1 ;; --full) FULL=1 ;; --keep) KEEP=1 ;; --push) PUSH=1 ;;
    *) die "unknown argument $a (usage: [--scan-only] [--full] [--keep] [--push])" ;;
  esac
done
[ "$SCAN_ONLY" = 1 ] && [ "$PUSH" = 1 ] && die "--push and --scan-only together make no sense; nothing done"
[ "${PUBLISH_SKIP_SERVED_TAKEDOWN:-0}" = 1 ] && [ "$SCAN_ONLY" != 1 ] && die "PUBLISH_SKIP_SERVED_TAKEDOWN=1 is for --scan-only; nothing done"

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
M=$(readlink -f "${MUSEUM_ROOT:-$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null)}") || die "no museum repository"
[ -n "$M" ] && git -C "$M" rev-parse --git-dir >/dev/null 2>&1 || die "MUSEUM_ROOT is not a git repository; nothing done"
WS=$(readlink -f "${WORKSHOP_ROOT:-$(dirname "$M")/archive}")
[ -n "${PRIVACY_LOOKUP:-}" ] && [ -f "$PRIVACY_LOOKUP" ] || die "PRIVACY_LOOKUP (privacy-lookup.py) is not set or missing; nothing done"
[ -f "$WS/privacy/redaction-ledger.tsv" ] || die "no privacy ledger under WORKSHOP_ROOT; nothing done"
[ -n "${PUBLIC_CLONE:-}" ] || die "PUBLIC_CLONE (the local bare clone of the public repository) is not set; nothing done"
PC=$(readlink -m "$PUBLIC_CLONE")
WORKBASE=$(readlink -f "${PUBLISH_WORK:-${TMPDIR:-/tmp}}") || die "PUBLISH_WORK missing"
[ -d "$WORKBASE" ] || die "PUBLISH_WORK $WORKBASE is not a directory; nothing done"
inside() { case "$1/" in "$2"/*) return 0 ;; esac; return 1; }
inside "$WORKBASE" "$M" && die "PUBLISH_WORK is inside the private repository; nothing done"
inside "$WORKBASE" "$PC" && die "PUBLISH_WORK is inside the public clone; nothing done"
inside "$PC" "$M" && die "PUBLIC_CLONE is inside the private repository; nothing done"
inside "$M" "$PC" && die "the private repository is inside PUBLIC_CLONE; nothing done"
MINGB=${PUBLISH_MIN_FREE_GB:-4}
AVAIL_KB=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)
[ "${AVAIL_KB:-0}" -ge $((MINGB * 1024 * 1024)) ] || die "less than ${MINGB} GB of memory available; nothing done (one heavy run at a time)"
FREE_KB=$(df -Pk "$WORKBASE" | awk 'NR==2 {print $4}')
[ "${FREE_KB:-0}" -ge $((6 * 1024 * 1024)) ] || die "less than 6 GB free under PUBLISH_WORK; nothing done"

# one run at a time per public clone
mkdir -p "$(dirname "$PC")" || die "cannot create $(dirname "$PC")"
exec 9>"$PC.publish.lock" || die "cannot open the lock"
flock -n 9 || die "another publish-public run holds $PC.publish.lock; nothing done"

STAMP=$(date +%Y%m%d-%H%M%S); DAY=$(date +%F)
HEAD_SHA=$(git -C "$M" rev-parse --verify HEAD) || die "no HEAD"
SHORT=$(git -C "$M" rev-parse --short=11 "$HEAD_SHA")
WORK=$(mktemp -d "$WORKBASE/publish-public-$STAMP-XXXX") || die "mktemp failed"
TREE=$WORK/tree; REPORT=$WORKBASE/publish-public-$STAMP.scan.tsv
cleanup() { if [ "$KEEP" = 1 ]; then echo "$TAG: export kept at $TREE"; else rm -rf "$WORK"; fi; }
trap cleanup EXIT
echo "$TAG: private HEAD $SHORT; export under $WORK"

# 1-2. export the committed tree, then check it against the gate stamp (the pre-commit hook's own digest)
mkdir "$TREE" && git -C "$M" archive --format=tar "$HEAD_SHA" | tar -x -C "$TREE" || RC=4 die "git archive failed; nothing committed"
# hook c648 (desk card D931, 2026-11-15; the wide form of D930 (a)): the generated data files over
# 50 MB are no longer tracked, so `git archive` cannot carry them. Without them the public snapshot
# would silently lose the characters registry, the shows monolith and the two big indexes, and c642's
# step 3b would find nothing over 100 MB to compress, so D919's README line would vanish too.
#
# hook DONATE2 (the coordinator, 2026-12-29): THE DONATION MUST NOT NEED A CLEAN WORKING TREE.
# c648 took all five out of the WORKING TREE, which is only the build of the exported sources when the
# export is HEAD and data/ has not moved since. Windows and the filing line leave data/ dirty nearly all
# day, so both guards refused nearly all day and the December donation waited from 27 December. The five
# now come from sources that belong to the COMMIT, and the two guards are gone from the road the five
# normally travel:
#   data/characters.json, data/shows.json  -- BUILT HERE, INSIDE THE EXPORT, by the export's OWN committed
#     scripts/build-data.mjs out of the export's OWN committed data/shards/ and data/shards/_headers/.
#     It is the same program and the same sources the gate runs (gate.sh's build:data step, the first of
#     the regen chain), it imports nothing but node builtins and scripts/shard-lib.mjs (the museum has no
#     node_modules at all, so the export needs none), and build-data.mjs is deterministic by construction
#     -- every type's rows gathered from every shard and then stable-sorted, its own header says why.
#     MEASURED on HEAD 17f17139d95 (lane DONATE2's PROOF.txt): 21 s, 2.1 GB peak RSS, and byte-identical
#     both to the five TRACKED monoliths the same build writes (below) and to the live files the commit's
#     own gate wrote -- while data/ was dirty with 101 changed shard files.
#   data/appearances-index.json, data/matches-index.json, data/wanted.json -- cross-reference.mjs's
#     output, which this script CANNOT rebuild: refresh:links is a whole-site pass (1673 s and about 7 GB
#     on chain 1069's gate) that also rewrites every generated page, so running it in the export would
#     cost half an hour, risk the box, and leave a tree that is no longer the commit's. They are taken
#     instead from THE STORE: the copy scripts/ops/chain.sh keeps at each commit, keyed by the commit
#     hash, at <workshop>/ops-scratch/data-at-commit/<sha>/ (chain.sh, hook DONATE2). The store is
#     written at the one moment the working tree IS the commit, so a stored file is the commit's by
#     construction; its MD5SUMS is verified here before a byte of it is used.
# THE FALLBACK IS c648's OWN ROAD, so this is never weaker than what it replaces: with no verified store
# entry for HEAD_SHA the three come from the working tree under c648's two guards, and their refusal
# wordings are kept to the letter ("data/ is dirty," / "can only come from the working tree, but the
# export") because ia-monthly.sh reads them to tell a tree race from a refusal of the month.
# THE BUILD'S OWN SELF-CHECK: build-data.mjs writes all SEVEN monoliths, and five of them (units, rps,
# reigns, titles, awards) are TRACKED and came out of `git archive` moments ago. Their bytes must come
# back identical, or the build does not agree with the commit -- a stale committed monolith, a shard
# written after the gate, a privacy set-aside line added since -- and nothing is committed. The two
# untracked ones ride on exactly that proof.
# NOTHING OF THE SCANS MOVES: every scan in step 4 still runs over the FINAL tree, after this build and
# after the exclusions, and still refuses on a hit.
C648_BUILT="data/characters.json data/shows.json"
C648_XREF="data/appearances-index.json data/matches-index.json data/wanted.json"
C648_TRACKED="data/units.json data/rps.json data/reigns.json data/titles.json data/awards.json"
BUILDLOG=$WORKBASE/publish-public-$STAMP.build-data.log
# lane DONATE2B, 2026-12-29: NODE_BIN is the DIRECTORY holding node, exactly as ops/config.env declares it
# and scripts/ops/_common.sh uses it ("NODE_BIN=$HOME/.local/opt/node/bin npm run preflight"), NOT the name
# of a program. The first cut read it as a program name, which no caller in this house means; a program
# name is still accepted, because a caller who passes one means node either way.
NODE_USE=node
if [ -n "${NODE_BIN:-}" ]; then
  if [ -d "$NODE_BIN" ]; then
    case ":$PATH:" in *":$NODE_BIN:"*) ;; *) PATH="$NODE_BIN:$PATH" ;; esac
  elif [ -x "$NODE_BIN" ]; then
    NODE_USE=$NODE_BIN
  fi
fi
command -v "$NODE_USE" >/dev/null 2>&1 \
  || RC=4 die "no node to run the export's own build:data: NODE_BIN is '${NODE_BIN:-unset}' and node is not on the PATH. NODE_BIN is the DIRECTORY holding node (ops/config.env), e.g. NODE_BIN=\$HOME/.local/opt/node/bin; nothing committed"
[ -f "$TREE/scripts/build-data.mjs" ] || RC=4 die "the export carries no scripts/build-data.mjs, so the registry cannot be built from it; nothing committed"
( cd "$TREE" && LC_ALL=C md5sum $C648_TRACKED ) > "$WORK/tracked-before.md5" \
  || RC=4 die "the export is missing one of the tracked monoliths ($C648_TRACKED); nothing committed"
# WORKSHOP_ROOT is passed so the build honours the PRIVACY SET-ASIDE exactly as the live build does
# (hook c747: a line can only hold a row out or mask a field -- it can never add a row or unmask one).
( cd "$TREE" && WORKSHOP_ROOT="$WS" nice -n 10 "$NODE_USE" --max-old-space-size="${PUBLISH_BUILD_HEAP_MB:-4096}" scripts/build-data.mjs ) > "$BUILDLOG" 2>&1 \
  || RC=4 die "the export's own build:data failed (see $BUILDLOG); nothing committed"
( cd "$TREE" && LC_ALL=C md5sum $C648_TRACKED ) > "$WORK/tracked-after.md5" \
  || RC=4 die "a tracked monolith went missing under the export's build:data; nothing committed"
cmp -s "$WORK/tracked-before.md5" "$WORK/tracked-after.md5" \
  || RC=4 die "the export's build:data did not reproduce the commit's own tracked monoliths byte for byte, so the registry it builds is not $SHORT's (a stale committed monolith, a shard written after the gate, or a privacy set-aside added since the gate): run the gate and let a chain commit, then donate again; nothing committed"
for C648_GEN in $C648_BUILT; do
  [ -s "$TREE/$C648_GEN" ] || RC=4 die "the export's build:data wrote no $C648_GEN; nothing committed"
  echo "$TAG: $C648_GEN ($(stat -c %s "$TREE/$C648_GEN") bytes) BUILT inside the export from its own committed data/shards (untracked by D931; step 3b carries anything over 100 MB as .gz)"
done
echo "$TAG: the export's build:data reproduced all five tracked monoliths byte for byte ($(sed 's/ .*//' "$WORK/tracked-after.md5" | cut -c1-8 | tr '\n' ' '))"
# the three cross-reference outputs: the store first, c648's working-tree road as the fallback
STORE_ROOT=${PUBLISH_DATA_STORE:-$WS/ops-scratch/data-at-commit}
STORE=$STORE_ROOT/$HEAD_SHA
XREF_SRC=""
if [ -d "$STORE" ] && [ -f "$STORE/MD5SUMS" ]; then
  if ( cd "$STORE" && LC_ALL=C md5sum --quiet -c MD5SUMS ) >/dev/null 2>&1; then
    XREF_SRC=$STORE; echo "$TAG: the store holds $SHORT's own copy of the three cross-reference indexes (md5s verified): $STORE"
  else
    echo "$TAG: the store entry for $SHORT does not verify against its own MD5SUMS; ignoring it and reading the working tree instead"
  fi
else
  echo "$TAG: the store holds no entry for $SHORT (chain.sh writes one at each commit); reading the working tree instead"
fi
if [ -z "$XREF_SRC" ]; then
  [ "$(git -C "$M" rev-parse "$HEAD_SHA")" = "$(git -C "$M" rev-parse HEAD)" ] \
    || RC=4 die "data/appearances-index.json can only come from the working tree, but the export is $SHORT and HEAD has moved since; nothing committed"
  # --no-optional-locks: a plain `git status` takes .git/index.lock and rewrites .git/index -- a WRITE into
  # the museum, which can fail a chain's own `git add -A` (lane IAMONTHLYV1's FAIL, 2026-12-18).
  [ -z "$(git -C "$M" --no-optional-locks status --porcelain -- data)" ] \
    || RC=4 die "data/ is dirty, so the working tree's cross-reference indexes are not built from the exported sources, and the store holds no entry for $SHORT; nothing committed"
  XREF_SRC=$M
fi
for C648_GEN in $C648_XREF; do
  [ -f "$XREF_SRC/$C648_GEN" ] || RC=4 die "$C648_GEN is missing from $XREF_SRC (it is untracked by D931; run: npm run refresh); nothing committed"
  mkdir -p "$TREE/$(dirname "$C648_GEN")" || RC=4 die "mkdir for $C648_GEN in the export failed; nothing committed"
  cp -p "$XREF_SRC/$C648_GEN" "$TREE/$C648_GEN" || RC=4 die "copy of $C648_GEN into the export failed; nothing committed"
  echo "$TAG: $C648_GEN ($(stat -c %s "$TREE/$C648_GEN") bytes) copied into the export from $([ "$XREF_SRC" = "$M" ] && echo "the working tree" || echo "the store") (untracked by D931; step 3b carries anything over 100 MB as .gz)"
done
GITDIR=$(git -C "$M" rev-parse --absolute-git-dir)
DIGEST=$(cd "$TREE" && git -C "$M" ls-tree -r -z --name-only "$HEAD_SHA" | LC_ALL=C sort -z | (cd "$TREE" && LC_ALL=C xargs -0 sha1sum) | sha1sum | cut -d' ' -f1)
if [ -f "$GITDIR/gate-ok" ] && [ "$(cat "$GITDIR/gate-ok")" = "$DIGEST" ]; then
  echo "$TAG: the green gate stamp holds exactly this tree"
else
  echo "$TAG: the gate stamp has moved on since HEAD's commit (a gate ran or is running); HEAD itself was stamped green when committed (the pre-commit hook refuses any other tree)"
fi

# 3. what the public copy leaves out, and any editor leftover
#
# ================= THE ONE LIST (hook DONATE3, the coordinator, 2026-12-29) =================
# EVERY place that needs to know what the public copy leaves out reads THIS ARRAY and nothing else:
#   (a) the removal, just below;  (b) the check that each one is gone, after it;  (c) the line the script prints at the
#   end of step 3;  (d) the changed-file list's own left_out() in step 4 (passed through $LEFTOUT);  (e) the comment at
#   the head of this file, which now points here instead of spelling the list a second time.
# Each entry is a path relative to the export root; a directory covers everything under it. ADD A FILE HERE AND NOWHERE
# ELSE. (The three pattern rules -- *.orig, *.bak-*, js/r/*.mp4 -- are patterns, not names, and keep their own lines.)
#   CLAUDE.md, ops/lane-rules/, ops/commit-stub.txt   D433 2a (the Janitor, 2026-10-07)
#   CURATION.md, docs/LAW-INDEX.md                    hook c190 (the Janitor's D463): the law stays private;
#   docs/CODEX.md                                     curation.html is the public law. CODEX by hook c390 (CURATION
#                                                     v143): the codex is the law in its current form.
#   ops/match-anchors-places.tsv                      hook DONATE3: the match-link readers' intake. It COPIES LINES OF
#                                                     SERVED PAGES, so every name in those pages stands in it as plain
#                                                     NON-SERVED text -- which is why the December donation refused on
#                                                     it (takedown 104, username 3, operator-word 4). It is a workshop
#                                                     table, not a page, and the snapshot has never carried it.
#   ops/source-link-nonexistent.txt                   hook DONATE3: the c1003 mend list (one operator-word, line 371,
#                                                     inside an address that never existed). A workshop mend list.
# DOES ANY PROGRAM NEED THE TWO TABLES? NO -- not one the export itself runs, and not one a reader of the public copy
# can run and miss them. The export runs exactly ONE program of the museum's own, scripts/build-data.mjs (step 2), and
# it reads neither. Four programs read them, all of them workshop maintenance that a public clone has no waves to run,
# and EVERY ONE treats the file's absence as "nothing to do" (never an error, never a wrong answer):
#   scripts/fixers/match_anchor_rule.py:325 load_places() -- "A file that is not there is not an error: no show has a
#     place, and no page is stamped. That is also the switch (the SECOND ORDER, 4) at its gentlest" (lines 326-328).
#   scripts/fixers/stamp-match-anchors.py:72 PLACESP, read at :327 inside `try: ... except OSError: _ptext = ''`, over
#     the header at :321-325 -- "THE PLACES FILE IS THE WHOLE INPUT. No file, or an empty one, and no page is ever
#     stamped". (:70 ops/match-anchors-wings.txt and :69 ops/match-anchors-state.json are its other two, both absent
#     from the public copy already and both read the same forgiving way, :128-135.)
#   scripts/fixers/fix-source-link-nonexistent.py:173-176 -- it walks its two list files and `if not os.path.exists(
#     cand): continue`, then prints "both lists are complete; nothing to do" and returns 0 (:183-184).
#   scripts/ops/land-check.py:6124 _c1003_read_list() -- wrapped in try/except returning frozenset() (:6111-6121), and
#     the law's own header at :6095 says it FAILS CLOSED: "an unreadable list exempts nothing ... so every count blocks
#     exactly as it blocks today". The strictest reading of the law is what a public clone gets.
# ============================================================================================
EXCLUDE=(
  CLAUDE.md
  ops/lane-rules
  ops/commit-stub.txt
  CURATION.md
  docs/LAW-INDEX.md
  docs/CODEX.md
  ops/match-anchors-places.tsv
  ops/source-link-nonexistent.txt
)
# (a) the removal. LEFTOUT collects every path this step takes out, by name, for (c) and (d).
LEFTOUT=$WORK/left-out.z; : > "$LEFTOUT"
for x in "${EXCLUDE[@]}"; do
  rm -rf "$TREE/$x"
  printf '%s\0' "$x" >> "$LEFTOUT"
done
find "$TREE" -name '*.orig' -type f -delete
find "$TREE" -name '*.bak-*' -type f -delete   # PUBCOPY1: an editor/hook backup is not a script the public copy builds or checks with
rm -f "$TREE"/js/r/*.mp4   # hook c212: the easter-egg videos stay off the public repository (the listener code may go)
# hook c164 (D433 2a, workshop folder names scrubbed): ops/config.env's WAVE_TREES default lists the workshop's own wave folders.
# The public snapshot carries it EMPTY (a clone with no workshop applies no waves, the documented no-op; a clone that has one
# sets WAVE_TREES in its environment). The private file is untouched. Refuses unless the default is found exactly once.
if [ -f "$TREE/ops/config.env" ]; then
  python3 -I - "$TREE/ops/config.env" <<'PYW' || RC=4 die "ops/config.env: the WAVE_TREES default was not found exactly once; nothing committed"
import re, sys
p = sys.argv[1]; t = open(p, encoding="utf-8").read()
rx = re.compile(r'WAVE_TREES="\$\{WAVE_TREES:-(.*?)\}"', re.S)
if len(rx.findall(t)) != 1: sys.exit(1)
open(p, "w", encoding="utf-8").write(rx.sub(lambda m: 'WAVE_TREES="${WAVE_TREES:-}"', t))
PYW
fi
# (b) the check that every one of them is gone -- THE SAME LIST, never a second copy of it (hook DONATE3)
for x in "${EXCLUDE[@]}"; do [ -e "$TREE/$x" ] && RC=4 die "exclusion $x still present; nothing committed"; done   # hook c190, c390, DONATE3
[ -n "$(find "$TREE" -name '*.orig' -print -quit)" ] && RC=4 die "an .orig file is still present; nothing committed"
[ -n "$(find "$TREE" -name '*.bak-*' -print -quit)" ] && RC=4 die "a .bak-* file is still present; nothing committed"
[ -n "$(find "$TREE/js/r" -name '*.mp4' -print -quit 2>/dev/null)" ] && RC=4 die "an easter-egg video under js/r/ is still present; nothing committed"   # hook c212
# 3c. A GUARD AGAINST THE NEXT ONE (hook DONATE3, the coordinator, 2026-12-29).
# ops/ is the workshop's own drawer inside the museum repository: tonight it held 16 files, of which the LAST PUBLIC
# SNAPSHOT carried exactly ONE (ops/config.env, and that one scrubbed by c164 just above). The other fifteen are lane
# rules, the commit stub, and SEVEN workshop tables written since 26 December -- two of which refused the December
# donation after two and a half hours of scanning. The next table will arrive the same way, and nobody will remember
# this script. So: ANY FILE UNDER ops/ THAT THE LAST PUBLIC SNAPSHOT DID NOT CARRY IS NAMED IN THE OUTPUT AND LEFT
# OUT, unless it stands on the short list of ops/ files already known to be public.
#   THE SHORT LIST IS NOT WRITTEN IN THIS FILE AND IS NOT MAINTAINED BY HAND. It IS the last public snapshot's own
#   ops/ tree, read straight out of the bare clone and nothing else: `git --git-dir=$PC ls-tree -r -z --name-only
#   refs/heads/main -- ops`. That is a READ of a bare repository -- no working tree, no checkout, no fetch, no network,
#   no write of any kind -- and it is the one list that cannot drift from what the public copy actually holds: a file
#   is "known to be public" exactly when the public copy already published it. A file that the house later decides
#   SHOULD be public goes in by the ordinary road (it is published once with --full or by a hand that names it here),
#   and from the snapshot after that it is on the list by itself.
#   THE FIRST SNAPSHOT (no main in the clone) HAS NO SUCH LIST, so this guard cannot tell new from old and LEAVES
#   NOTHING OUT; it says so. Nothing hides there: with no parent the scan reads EVERY served file in full (`first =
#   not PARENT` in step 4) and every non-served file is read in full on every run.
#   IT LEAVES OUT, IT DOES NOT REFUSE: a new table is a thing the workshop wrote for itself, not a fault, and the
#   donation should not wait a month for it. The names are printed, so the reader of the log sees exactly what the
#   snapshot declined to carry; the EXCLUDE list above is where a file goes when the house has ruled on it for good.
#   mv, never rm: the files go to $WORK/held-ops/ and leave with the export (or stay under --keep, for a reader).
PC_OPS=$WORK/public-ops.z; : > "$PC_OPS"; PUB_MAIN=""
if [ -d "$PC" ] && git --git-dir="$PC" rev-parse --is-bare-repository >/dev/null 2>&1; then
  PUB_MAIN=$(git --git-dir="$PC" rev-parse -q --verify refs/heads/main 2>/dev/null || true)
fi
NEW_OPS=0
if [ -n "$PUB_MAIN" ]; then
  git --git-dir="$PC" ls-tree -r -z --name-only "$PUB_MAIN" -- ops > "$PC_OPS" \
    || RC=4 die "cannot read the last public snapshot's own ops/ tree from $PC; nothing committed"
  echo "$TAG: 3c: the last public snapshot (${PUB_MAIN:0:11}) carries $(tr -cd '\0' < "$PC_OPS" | wc -c) file(s) under ops/"
  if [ -d "$TREE/ops" ]; then
    while IFS= read -r -d '' rel; do
      if grep -qzxF -- "$rel" "$PC_OPS"; then continue; fi
      mkdir -p "$(dirname "$WORK/held-ops/$rel")" || RC=4 die "mkdir for $rel under held-ops failed; nothing committed"
      mv -- "$TREE/$rel" "$WORK/held-ops/$rel" || RC=4 die "moving the new $rel out of the export failed; nothing committed"
      printf '%s\0' "$rel" >> "$LEFTOUT"
      NEW_OPS=$((NEW_OPS + 1))
      echo "$TAG: 3c: LEFT OUT $rel -- new under ops/ since the last public snapshot and not a file known to be public (hook DONATE3)"
    done < <(cd "$TREE" && find ops -type f -print0 | LC_ALL=C sort -z)
  fi
  [ "$NEW_OPS" = 0 ] && echo "$TAG: 3c: no new file under ops/ since the last public snapshot"
else
  echo "$TAG: 3c: the public clone has no main yet, so there is no list of ops/ files known to be public; nothing is left out by 3c (the first snapshot scans every file in full)"
fi
# 3b. hook c642 (the Janitor's D919 (a)): every file over 100 MB is carried as <name>.gz, named in the README line below.
# The plain file stays in the export through the scan (the scans read its text) and moves out to $WORK/held after it.
LIMIT=$((100 * 1024 * 1024)); BIG=$WORK/compressed.z; HELD=$WORK/held; : > "$BIG"
while IFS= read -r -d '' f; do
  rel=${f#"$TREE"/}
  [ -e "$f.gz" ] && RC=4 die "$rel.gz is already in the export; nothing committed"
  gzip -9 -n -c -- "$f" > "$f.gz" || RC=4 die "gzip of $rel failed; nothing committed"
  gzip -dc -- "$f.gz" | cmp -s -- "$f" - || RC=4 die "$rel.gz does not unpack to $rel; nothing committed"
  printf '%s\0' "$rel" >> "$BIG"
  echo "$TAG: $rel is over 100 MB ($(stat -c %s "$f") bytes): carried as $rel.gz ($(stat -c %s "$f.gz") bytes)"
done < <(find "$TREE" -type f -size +"$LIMIT"c -print0 | LC_ALL=C sort -z)
if [ -s "$BIG" ]; then
  [ -f "$TREE/README.md" ] || RC=4 die "README.md is missing, so the compressed-file line has no place; nothing committed"
  python3 -I - "$TREE/README.md" "$BIG" <<'PYZ' || RC=4 die "README.md: the compressed-file line could not be written; nothing committed"
import sys
p, big = sys.argv[1], sys.argv[2]
names = [x.decode("utf-8") for x in open(big, "rb").read().split(b"\0") if x]
one = len(names) == 1
line = ("In this public copy, %s %s stored compressed as %s, because GitHub refuses any file over 100 MB; to open %s, run gunzip -k on %s (for example: gunzip -k %s)."
        % (", ".join(names), "is" if one else "are", ", ".join(n + ".gz" for n in names), "it" if one else "them",
           "the .gz file" if one else "each .gz file", names[0] + ".gz"))
t = open(p, encoding="utf-8").read()
if line in t: sys.exit(0)
L = t.split("\n"); k = next((i for i, l in enumerate(L) if l == "## License"), None)
if k is None: t = t.rstrip("\n") + "\n\n" + line + "\n"
else: L[k:k] = [line, ""]; t = "\n".join(L)
open(p, "w", encoding="utf-8").write(t)
PYZ
  echo "$TAG: README.md names the compressed file(s)"
fi
NFILES=$(find "$TREE" \( -type f -o -type l \) | wc -l)
# (c) the line it prints -- THE SAME LIST again, read, not spelled (hook DONATE3)
echo "$TAG: export ready, $NFILES files ($(printf '%s, ' "${EXCLUDE[@]}" | sed 's/, $//') left out$([ "$NEW_OPS" -gt 0 ] && echo ", and $NEW_OPS file(s) new under ops/ named by 3c above") )"

# the commit message (scanned with the tree): the chain's attribution trailer, read from the private HEAD commit
MSG=$WORK/message.txt
{ printf 'Museum snapshot %s (%s)\n\n' "$DAY" "$SHORT"
  # hook c162 (the Janitor's D461): the co-author line only; the session link never goes public
  git -C "$M" log -1 --format=%B "$HEAD_SHA" | grep -E '^Co-Authored-By: ' ; } > "$MSG"

# the public clone (created on the first run: a fresh root)
if [ ! -e "$PC" ]; then
  [ "$SCAN_ONLY" = 1 ] || { git init -q --bare -b main "$PC" || RC=5 die "git init --bare failed"
    [ -n "${PUBLIC_REMOTE_URL:-}" ] && git --git-dir="$PC" remote add origin "$PUBLIC_REMOTE_URL"
    echo "$TAG: created the public clone (bare, empty: the first snapshot will be its root)"; }
fi
PARENT=""
if [ -d "$PC" ]; then
  git --git-dir="$PC" rev-parse --is-bare-repository 2>/dev/null | grep -qx true || RC=5 die "PUBLIC_CLONE is not a bare git repository; nothing done"
  PARENT=$(git --git-dir="$PC" rev-parse -q --verify refs/heads/main 2>/dev/null || true)
fi

# which served files the takedown libraries read: all on the first snapshot or with --full, else new/changed since main
CHANGED=$WORK/changed.z
if [ -n "$PARENT" ] && [ "$FULL" != 1 ]; then
  python3 -I - "$M" "$HEAD_SHA" "$PC" "$PARENT" "$CHANGED" "$LEFTOUT" <<'PY' || RC=4 die "changed-file list failed"
import subprocess, sys
M, head, pc, parent, out, leftout = sys.argv[1:]
def tree(args):
    d = {}
    for rec in subprocess.run(args, capture_output=True, check=True).stdout.split(b"\0"):
        if rec:
            meta, path = rec.split(b"\t", 1); d[path] = meta.split()[2]
    return d
new = tree(["git", "-C", M, "ls-tree", "-r", "-z", head])
old = tree(["git", "--git-dir", pc, "ls-tree", "-r", "-z", parent])
# hook c190 (the Janitor's D463): the withheld law files are filtered here too, so an incremental snapshot never offers
# them to the takedown and privacy scans as changed paths, and never carries them into the public tree.
# (d) hook DONATE3: THE SAME LIST, read from $LEFTOUT -- every name step 3 took out, the EXCLUDE array and 3c's new
# ops/ files alike, a directory entry covering everything under it. This file is no longer a second copy of the list.
NAMES = [x for x in open(leftout, "rb").read().split(b"\0") if x]
left_out = lambda p: any(p == e or p.startswith(e + b"/") for e in NAMES) or p.endswith(b".orig") or b".bak-" in p.rsplit(b"/", 1)[-1] or (p.startswith(b"js/r/") and p.endswith(b".mp4"))   # hook c212
open(out, "wb").write(b"".join(p + b"\0" for p, s in new.items() if old.get(p) != s and not left_out(p)))
PY
  echo "$TAG: incremental: $(tr -cd '\0' < "$CHANGED" | wc -c) path(s) new or changed since the last public snapshot"
else
  : > "$CHANGED"; echo "$TAG: full takedown read of every served file (first snapshot or --full)"
fi

# 4. the scans
export TREE M WS PRIVACY_LOOKUP REPORT MSG CHANGED FULL PARENT BIG   # BIG: hook c642
export SKIP_SERVED_TD=${PUBLISH_SKIP_SERVED_TAKEDOWN:-0} JOBS=${PUBLISH_JOBS:-1} SECRET_FILE=${PUBLISH_SECRET_VALUES_FILE:-}
nice -n 10 python3 -I - <<'PY'
import collections, hashlib, math, os, pwd, re, sys
sys.dont_write_bytecode = True
T, M, WS, PL, REPORT, MSG = (os.environ[k] for k in ("TREE", "M", "WS", "PRIVACY_LOOKUP", "REPORT", "MSG"))
FULL = os.environ["FULL"] == "1"; PARENT = os.environ.get("PARENT", ""); SKIP_TD = os.environ["SKIP_SERVED_TD"] == "1"
JOBS = max(1, int(os.environ.get("JOBS") or 1))
# hook c642: the files step 3b compressed (plain names); their .gz is size-checked but not read (its text is the plain file's)
BIG = set(x.decode("utf-8", "surrogateescape") for x in open(os.environ["BIG"], "rb").read().split(b"\0") if x)
BIGGZ = set(x + ".gz" for x in BIG)
hits = []                                   # (class, file, line, count): never the matched text
def hit(c, f, ln, n=1): hits.append((c, f, ln, n))
adv = collections.Counter()

# served / not served: the deploy's own rule (.assetsignore top-level names, dotfiles, functions/ and worker/)
ign = {"functions", "worker"}
try:
    for l in open(os.path.join(T, ".assetsignore"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#"): ign.add(l.rstrip("/"))
except OSError: pass
def served(rel):
    top = rel.split("/")[0]
    return not (top in ign or top.startswith("."))

# runtime-derived machine strings (this file spells none of them)
user = pwd.getpwuid(os.getuid()).pw_name
home = os.path.realpath(os.path.expanduser("~"))
loc = {os.path.realpath(M), os.path.realpath(WS), os.path.dirname(os.path.realpath(M)), home, "/home/" + user, "/Users/" + user,
       "/tmp/claude-%d" % os.getuid()}
par = os.path.dirname(os.path.realpath(M))
if par.startswith(home + "/") and par.count("/") - home.count("/") >= 2:
    loc.add("/".join(par.split("/")[-2:]))            # the museum's parent, relative to home (two levels), e.g. a/b
loc = sorted((x for x in loc if len(x) >= 6 and x != "/"), key=len, reverse=True)
ABS_LOCAL = re.compile("|".join(re.escape(x) for x in loc))
HOME_PATH = re.compile(r"(?<![\w.~%-])/(?:home|Users)/[A-Za-z_][\w.-]*/")
USERNAME = re.compile(r"(?<![\w])" + re.escape(user) + r"(?![\w])", re.I) if len(user) >= 4 else None
WSP_NAMES = r"(?:archive|url-walk|ops-scratch|fwrestling-census|direct-collected|wwv-vault|usenet-retro|usenet-collected|usenet-rspwf-late|museum-scratch|prose-waves|frontier-log|ia-overnight|geocities-torrent)"
WORKSHOP = re.compile(r"(?<![\w./:@~%-])" + WSP_NAMES + r"/[^\s\"'`<>;,()\]\[{}|\\]*")
def workshop_ok(t):
    t = t.rstrip(".:")
    return re.match(r"^archive/[^/]+\.html?$", t) or t.startswith("archive/index.php") or t in ("archive/",)
# the gate's c111 check, as registry-validate.mjs spells it (PS_ABS, PS_WSP), both halves refusing here
PS_LB = r"(?:(?<![\w./:@~%-])|(?<=\\[nt]))"
PS_ABS = re.compile(PS_LB + r"/(?:home|tmp|mnt|var|root|Users)/[^\s\";,()<>]*")
PS_WSP = re.compile(PS_LB + r"(?:archive|url-walk|ops-scratch|fwrestling-census|direct-collected|wwv-vault)/[^\s\";,()<>]*")
SECRET = re.compile(r"(?<![\w-])(?:sk-[A-Za-z0-9_-]{20,}|sk-ant-[\w-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{40,}|glpat-[\w-]{20,}"
                    r"|AKIA[0-9A-Z]{16}|xox[baprs]-[\w-]{10,}|AIza[\w-]{35}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
CRED = re.compile(r"(?i)\b(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|auth)\b[\"']?\s*[:=]\s*[\"']([A-Za-z0-9+/=_.-]{20,})[\"']")
def high_entropy(v):
    if not (re.search(r"\d", v) and re.search(r"[a-z]", v) and re.search(r"[A-Z]", v)): return False
    c = collections.Counter(v); return -sum(n / len(v) * math.log2(n / len(v)) for n in c.values()) >= 3.5
KEYFILE = re.compile(r"(?:^|/)(?:\.env(?:\..*)?|\.dev\.vars|id_(?:rsa|ed25519|ecdsa)|.*\.pem|.*\.p12|.*\.key)$")
OPWORD = re.compile(r"(?<![\w])" + "found" + "ers?" + r"(?![\w])", re.I)
# D1049 (the Janitor, 2026-12-19): a word of the class below that stands inside a path token which
# IS a page this snapshot serves is that page's own public name, already public under it, and does
# not refuse. The token is the longest run of path characters around the match; it must be relative
# and name a served file OF THIS EXPORT. The same word in a note, a reason, a title, or in any key
# that is not a served page's path, refuses exactly as before; no other class changes.
# A LINK IS NEVER A PAGE'S OWN PATH: the token must resolve to ITSELF under the export root, so a
# symlink standing in the served tree, a link out of the tree and a linked folder all still refuse.
_PATHCH = re.compile(r"[A-Za-z0-9._/-]")
def own_served_path(t, m):
    a, b = m.start(), m.end()
    while a > 0 and _PATHCH.match(t[a - 1]): a -= 1
    while b < len(t) and _PATHCH.match(t[b]): b += 1
    tok = t[a:b]
    return ("/" in tok and not tok.startswith("/") and ".." not in tok.split("/")
            and served(tok) and os.path.isfile(os.path.join(T, tok))
            and os.path.realpath(os.path.join(T, tok)) == os.path.join(os.path.realpath(T), os.path.normpath(tok)))
# the old personal GitHub account name (D433 item 3), by sha1 of the lowercased name: the name itself is not written here
OLD_ACCOUNT_FP = {"31bb988b1393057e02cbedc230ca3c5cb64a7151"}
ACCT_SHAPE = re.compile(r"(?<![\w-])[A-Za-z]{3,20}[0-9]{2,6}(?![\w-])")
# secret values: the local untracked secret files and the optional list, never printed
vals = set()
for f in (os.path.join(M, ".dev.vars"), os.path.join(M, "worker", ".dev.vars")):
    try:
        for l in open(f, encoding="utf-8"):
            if "=" in l and not l.lstrip().startswith("#"):
                v = l.split("=", 1)[1].strip().strip("\"'")
                if len(v) >= 8: vals.add(v)
    except OSError: pass
if os.environ.get("SECRET_FILE"):
    try:
        for l in open(os.environ["SECRET_FILE"], encoding="utf-8"):
            v = l.strip()
            if len(v) >= 6 and not v.startswith("#"): vals.add(v)
    except OSError: print("publish-public: PUBLISH_SECRET_VALUES_FILE unreadable", file=sys.stderr); sys.exit(2)
VALS = re.compile("|".join(re.escape(v) for v in sorted(vals, key=len, reverse=True))) if vals else None

def lines_of(t, rx):
    out = collections.Counter()
    for m in rx.finditer(t): out[t.count("\n", 0, m.start()) + 1] += 1
    return out
def scan_text(rel, t, is_served, data_check):
    def each(c, rx, keep=None):
        n = collections.Counter()
        for m in rx.finditer(t):
            if keep and not keep(m): continue
            n[t.count("\n", 0, m.start()) + 1] += 1
        for ln, k in sorted(n.items()): hit(c, rel, ln, k)
    each("abs-local", ABS_LOCAL)
    each("workshop", WORKSHOP, lambda m: not workshop_ok(m.group(0)))
    each("secret-shape", SECRET)
    each("secret-shape", CRED, lambda m: high_entropy(m.group(1)))
    if VALS: each("secret-value", VALS)
    each("old-account", ACCT_SHAPE, lambda m: hashlib.sha1(m.group(0).lower().encode()).hexdigest() in OLD_ACCOUNT_FP)
    if not is_served:
        each("home-path", HOME_PATH)
        if USERNAME: each("username", USERNAME)
        each("operator-word", OPWORD, lambda m: not own_served_path(t, m))   # D1049
    if data_check:
        each("c111-data", PS_ABS)
        each("c111-data", PS_WSP, lambda m: not re.match(r"^archive/[^/]+\.html?$", m.group(0).rstrip(".:")) and not m.group(0).startswith("archive/index.php"))

# THE ORDER (hook DONATE3, the coordinator, 2026-12-29). Tonight's run started at 20:58 and said at 23:30 that two
# WORKSHOP TABLES held hits. Two and a half hours of that was the served takedown read; the two files that were wrong
# are non-served, and their own classes answer in minutes. So the walk below now CLASSIFIES AND STATS ONLY -- it reads
# no file's text -- and the work is in two phases:
#   PHASE 1  every NON-SERVED file, whole: its text classes, its privacy-ledger rows and the takedown libraries at
#            their strictest, plus the commit message. A hit here REFUSES AT ONCE, exit 3, before one served file is
#            read. (The walk's own three checks -- a key file by name, a symlink out of the tree, a file over 100 MB --
#            cost nothing but a stat and are counted in the same gate: refusing sooner is never a loosening, and these
#            three are exactly the hits that need no library at all.)
#   PHASE 2  every SERVED file's text, then the served takedown read over the files in scope -- EXACTLY AS BEFORE,
#            same classes, same report, same exit code, same parallel pool, same wordings.
# NOTHING IS DROPPED OR EXCUSED. A clean run reads every byte it read before, in a different order; a refusing run
# refuses on the same classes and the same rows, sooner, and says plainly that the served scan did not run.
nonserved, servedf = [], []
for root, ds, fs in os.walk(T):
    ds.sort()
    for f in sorted(fs):
        p = os.path.join(root, f); rel = os.path.relpath(p, T)
        if KEYFILE.search(rel): hit("secret-shape", rel, 0)
        if os.path.islink(p):
            tgt = os.readlink(p)
            if os.path.isabs(tgt) or not os.path.realpath(p).startswith(os.path.realpath(T) + "/"): hit("abs-local", rel, 0)
            continue
        sz = os.path.getsize(p)
        if sz > 100 * 1024 * 1024 and rel not in BIG: hit("size", rel, 0)   # hook c642: a compressed file leaves after the scan
        if rel in BIGGZ: continue   # hook c642: its text is the plain file's, scanned under the plain name
        (servedf if served(rel) else nonserved).append(rel)
def scan_file(rel, is_served):
    """one file's text classes, read here and nowhere else (hook DONATE3: the walk no longer reads it)."""
    b = open(os.path.join(T, rel), "rb").read()
    if b"\0" in b[:8000]: return
    dc = rel.startswith("data/") and rel.endswith(".json") and (rel.count("/") == 1 or rel.startswith("data/shards/"))
    scan_text(rel, b.decode("utf-8", "replace"), is_served, dc)

# privacy-lookup.py, imported once (the workshop's read-only tool: it never returns a term, only fingerprints and counts; the
# takedown libraries are reached only through its own import)
import importlib.util, multiprocessing as mp
os.environ["MUSEUM_ROOT"] = T; os.environ["WORKSHOP_ROOT"] = WS; os.chdir(T)
try:
    _spec = importlib.util.spec_from_file_location("privacy_lookup", PL); pl = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(pl)
    LROWS = pl.ledger(); MEM = pl.memorial_names()
    ROWBY = {(x.src, x.line): x for x in LROWS}; EXACT_DENY = {x.low for x in LROWS if x.status == "deny"}   # hook c164
except BaseException as e:
    print("publish-public: privacy-lookup.py failed to load (%s)" % type(e).__name__, file=sys.stderr); sys.exit(2)
def libs_of(rel):
    # (hits_full, hits_bare, fused, residual) per library, or None when a library failed to import or scan
    try: rows = pl.lib_rows(rel, pl.page_text(rel), pl.served_path(rel))
    except BaseException: return None
    out = []
    for r in rows:
        v = r[2:6]
        if any(isinstance(x, str) and (x.endswith("FAILED") or ":" in x) for x in v): return None
        out.append(tuple(x if isinstance(x, int) else 0 for x in v))
    return out
def td_one(rel): return rel, libs_of(rel)
def served_full(rel):
    # hook c164: on a served page, an engine's (mack/matw) "Mr." form is a full-name hit only on its subject's own page: the
    # engine's own rewrite leaves it on a page not about him ("MR LEFT"). Its full-name form always counts; vondoom and ayj as
    # before. -> (full, mr_left), or (None, 0) when a library failed to import or scan.
    try:
        text = pl.page_text(rel); sp = pl.served_path(rel); full = left = 0
        for label, kind, h in pl.libs():
            if kind == "err": return None, 0
            d = pl.lib_scan(label, kind, h, text); f = d["hits_full"] if isinstance(d["hits_full"], int) else 0
            if kind == "eng":
                mr = pl._n(getattr(h, "MR_RE", None), text)
                with pl._quiet(): his = bool(h.his_page(text, sp))
                if mr and not his: f -= mr; left += mr
            full += f
        return full, left
    except BaseException: return None, 0
def td_record(rel, res, strict):
    if res is None: hit("takedown", rel, 0); return
    full = sum(x[0] for x in res); rest = sum(sum(x[1:]) for x in res)
    if strict and (full or rest): hit("takedown", rel, 0, full + rest)
    elif not strict:
        if full:
            full, left = served_full(rel)
            if full is None: hit("takedown", rel, 0); return
            if left: adv["served pages with an engine's Mr. form on a page not about its subject (the engine leaves it; reported, not refused)"] += 1
        if full: hit("takedown", rel, 0, full)
        if rest: adv["served pages with takedown bare/fused/residual counts (they pass the live gate; reported, not refused)"] += 1

# the report and the summary, written once, by whichever phase ends the run (hook DONATE3)
td_served = []
def finish(served_scan_ran):
    with open(REPORT, "w", encoding="utf-8") as o:
        o.write("class\tfile\tline\tcount\n")
        for h in hits: o.write("%s\t%s\t%s\t%s\n" % h)
    by = collections.Counter(); files = collections.defaultdict(set)
    for c, f, ln, n in hits: by[c] += n; files[c].add(f)
    if served_scan_ran:
        print("publish-public: scanned %d non-served + %d served files (takedown libraries read %d served); report %s"
              % (len(nonserved), len(servedf), len(td_served), REPORT))
    else:
        print("publish-public: scanned %d non-served files and REFUSED THERE; the %d served files were NOT read "
              "(hook DONATE3: the non-served scan runs first and answers in minutes); report %s"
              % (len(nonserved), len(servedf), REPORT))
    for c in sorted(by): print("  REFUSE %-14s %6d hit(s) in %d file(s)" % (c, by[c], len(files[c])))
    for k, n in sorted(adv.items()): print("  note   %s: %d" % (k, n))
    sys.exit(3 if hits else 0)

# ---- PHASE 1: every non-served file, whole. Its text classes, then its ledger rows -- a deny row (any deny status)
# with no covering allow and not memorial-exempt refuses -- then any takedown-library count, which refuses.
for rel in nonserved:
    scan_file(rel, False)   # hook DONATE3: the text classes, here instead of in the walk
    try:
        for r in pl.page_rows(LROWS, MEM, rel, pl.served_paths(rel), pl.page_text(rel)):
            st, mem, cover = str(r[6]), r[9], r[12]
            if st.lower().startswith("deny") and cover == "none" and not mem:
                # hook c164: an annotation row defers to the exact deny row(s) for its term (land-check.py L-PRIVSTATUS)
                if st.strip() != "deny" and ROWBY.get((r[1], r[2])) is not None and ROWBY[(r[1], r[2])].low in EXACT_DENY:
                    adv["annotation deny rows on non-served files deferred to their exact deny row (land-check L-PRIVSTATUS)"] += 1
                    continue
                hit("privacy-page", rel, 0, 1)
    except BaseException: hit("privacy-page", rel, 0)
    td_record(rel, libs_of(rel), True)
msg = open(MSG, encoding="utf-8").read()
scan_text("(commit message)", msg, False, False)
# ---- THE GATE (hook DONATE3): a hit among the non-served files REFUSES NOW, with the report written and the classes
# printed, and not one served file is read for it. This is the whole of tonight's two and a half hours.
if hits: finish(False)

# ---- PHASE 2: the served files' text, then the served takedown read over the files in scope -- exactly as before.
for rel in servedf:
    scan_file(rel, True)   # hook DONATE3: the text classes, here instead of in the walk
# takedown over the served files in scope: a full-name hit refuses
changed = set(x.decode("utf-8", "surrogateescape") for x in open(os.environ["CHANGED"], "rb").read().split(b"\0") if x)
first = not PARENT
td_served = [] if SKIP_TD else [r for r in servedf if FULL or first or r in changed]
if JOBS > 1 and len(td_served) > 200:
    with mp.get_context("fork").Pool(JOBS) as pool:
        for rel, res in pool.imap_unordered(td_one, td_served, chunksize=64): td_record(rel, res, False)
else:
    for rel in td_served: td_record(rel, libs_of(rel), False)
if SKIP_TD: adv["served takedown read SKIPPED (--scan-only quick read)"] += 1

finish(True)
PY
SRC=$?
# hook c642: the scanned plain file(s) leave the export (moved to $WORK/held); the .gz stays. Done on a refused scan too, so a
# kept export (--keep) always shows the tree a commit would hold.
if [ -s "$BIG" ] && { [ $SRC -eq 0 ] || [ $SRC -eq 3 ]; }; then
  while IFS= read -r -d '' rel; do
    mkdir -p "$(dirname "$HELD/$rel")" && mv -- "$TREE/$rel" "$HELD/$rel" || RC=4 die "moving the plain $rel out of the export failed; nothing committed"
    [ -f "$TREE/$rel.gz" ] || RC=4 die "$rel.gz is missing from the export; nothing committed"
  done < "$BIG"
  [ -n "$(find "$TREE" -type f -size +"$LIMIT"c -print -quit)" ] && RC=4 die "a file over 100 MB is still in the export; nothing committed"
  NFILES=$(find "$TREE" \( -type f -o -type l \) | wc -l)
  echo "$TAG: $(tr -cd '\0' < "$BIG" | wc -c) file(s) over 100 MB carried compressed (.gz only); export now $NFILES files"
fi
if [ $SRC -ne 0 ]; then
  [ $SRC -eq 3 ] && { echo "$TAG: REFUSED: the export has scan hits (classes above; file:line in the report, no match text). Nothing committed."; exit 3; }
  echo "$TAG: the scan failed (rc $SRC); nothing committed"; exit 4
fi
echo "$TAG: 0 scan hits"
[ "$SCAN_ONLY" = 1 ] && { echo "$TAG: --scan-only: nothing committed"; exit 0; }

# 5. one commit in the public clone: exactly the scanned tree, on top of main (or a fresh root)
export GIT_INDEX_FILE=$WORK/index
G() { git --git-dir="$PC" --work-tree="$TREE" -c core.autocrlf=false -c core.safecrlf=false "$@"; }
(cd "$TREE" && G add -A -f .) || RC=5 die "git add failed; nothing committed"
NEWTREE=$(G write-tree) || RC=5 die "write-tree failed; nothing committed"
NIDX=$(G ls-files | wc -l)
[ "$NIDX" = "$NFILES" ] || RC=5 die "the index holds $NIDX files, the export $NFILES; nothing committed"
NAME=$(git -C "$M" config user.name); MAIL=$(git -C "$M" config user.email)
[ -n "$NAME" ] && [ -n "$MAIL" ] || RC=5 die "the private repository has no museum user.name/user.email; nothing committed"
SIGN=(); SFLAG=()   # commit-tree does not read commit.gpgsign: the private repo's signing setup is passed and -S asked for
if [ "$(git -C "$M" config --bool commit.gpgsign 2>/dev/null)" = true ]; then
  SIGN=(-c "gpg.format=$(git -C "$M" config gpg.format || echo openpgp)" -c "user.signingkey=$(git -C "$M" config user.signingkey)"); SFLAG=(-S)
fi
if [ -n "$PARENT" ] && [ "$(git --git-dir="$PC" rev-parse "$PARENT^{tree}")" = "$NEWTREE" ]; then
  echo "$TAG: the public main already holds exactly this tree; no new commit"
  NEWC=$PARENT
else
  PARG=(); [ -n "$PARENT" ] && PARG=(-p "$PARENT")
  NEWC=$(GIT_AUTHOR_NAME="$NAME" GIT_AUTHOR_EMAIL="$MAIL" GIT_COMMITTER_NAME="$NAME" GIT_COMMITTER_EMAIL="$MAIL" \
         git --git-dir="$PC" -c "user.name=$NAME" -c "user.email=$MAIL" "${SIGN[@]}" commit-tree "${SFLAG[@]}" "$NEWTREE" "${PARG[@]}" -F "$MSG") \
    || RC=5 die "commit-tree failed; nothing committed"
  git --git-dir="$PC" update-ref -m "$TAG $SHORT" refs/heads/main "$NEWC" "$PARENT" || RC=5 die "update-ref failed (main moved?); nothing committed"
  [ -z "$PARENT" ] && echo "$TAG: committed the FIRST snapshot (a fresh root)" || echo "$TAG: committed one snapshot on top of ${PARENT:0:11}"
fi
unset GIT_INDEX_FILE

# 6. what a push would send
PUB=$(git --git-dir="$PC" rev-parse -q --verify refs/published/main 2>/dev/null || true)
RANGE=main; [ -n "$PUB" ] && RANGE="$PUB..main"
echo "$TAG: public clone $PC"
echo "$TAG: origin $(git --git-dir="$PC" remote get-url origin 2>/dev/null || echo '(none set)')"
echo "$TAG: commits a push would send ($RANGE):"
git --git-dir="$PC" log --format='  %h %an <%ae> %ad %s' --date=short "$RANGE"
if [ -n "$PARENT" ] && [ "$NEWC" != "$PARENT" ]; then
  echo "$TAG: this snapshot vs the last: $(git --git-dir="$PC" diff-tree --no-commit-id --shortstat -r "$PARENT" "$NEWC")"
fi
echo "$TAG: tree $NEWTREE, $NIDX files"
if [ "$PUSH" != 1 ]; then
  echo "$TAG: not pushed. To push (a plain fast-forward, never forced): $0 --push   (or git --git-dir=$PC push origin main)"
  exit 0
fi
git --git-dir="$PC" remote get-url origin >/dev/null 2>&1 || RC=6 die "--push: the clone has no origin (set PUBLIC_REMOTE_URL before the first run, or git remote add origin); not pushed"
git --git-dir="$PC" push origin refs/heads/main:refs/heads/main || RC=6 die "push failed (never forced; if the remote moved, fetch and look before anything else); not pushed"
git --git-dir="$PC" update-ref refs/published/main "$NEWC"
echo "$TAG: pushed main ($(git --git-dir="$PC" rev-parse --short=11 main)) to origin"
exit 0
