#!/usr/bin/env bash
# RED HANDLER — the loop that turns a red gate green, or gives up honestly.
#
#     scripts/ops/red-handler.sh <label> [max-attempts]      (default 4)
#
# On a red gate: redact the privacy hits the gate itself named, run the fix set,
# re-run preflight, re-run the gate. Up to max-attempts times, then STOP and say
# so — the v1 handler exited after a single relaunch and standing fixes stopped
# persisting, which is why this loops (the Janitor 2026-09-12: fixes must persist).
#
# Never silently widens an allow and never edits a served artifact's own words:
# the two redactors act only on terms the ledger already carries and only on the
# pages the gate log named.
#
# c68 (D338, 2026-10-05): RETRIES THAT LOOK FIRST. Gate 256 re-ran the full 75–95 min gate three more times on the
# same single hit in a generated file the redactors cannot touch (CYCLE-TIME-AUDIT target 1: 3.8 h of 10.4 h lost).
#   * FINGERPRINT. Every red (gate run, privacy-only run, not-clean preflight) is reduced to a term-free fingerprint:
#     the failing step plus, for privacy, each hit's ledger source + row number + class + file (never the term, never
#     the quoted context, never a line number); for any other step, its failure lines (✗ / Traceback / TypeError /
#     Error / "N problem(s)"). The sha1 of the sorted items is the fingerprint. Kept per label in
#     $SCRATCH_ROOT/red-handler/<label>.state (the last decision), <label>.history.tsv (one row per red) and
#     <label>-<n>.fp (the term-free items of red n).
#   * INPUT SIGNATURE: md5s of what could fix a red without a person in the loop — the redaction ledger,
#     ledger-pending/, every file under scripts/ (generators, fixers, ORDER.txt, the checks themselves),
#     ops/config.env, package.json, data/memorials.json and data/documents.json — plus this round's redactor count.
#   * STOP RULE: when a red's fingerprint equals the last red's AND the input signature equals the one recorded then
#     AND the redactors changed 0 occurrences this round, the retry would start from the same inputs that already
#     produced this exact red: STOP at once with "identical red ... hand fix required" (exit 1, as GAVE UP).
#     A not-clean preflight is fingerprinted the same way, so an identical not-clean preflight is never retried.
#   * CHEAP RETRY: when the failing step is privacy, `npm run privacy` alone is re-run on the tree on disk (the gate
#     reached privacy, so the tree already carries this run's build:data/refresh:links/chrome/stats output) before
#     anything else; a red there is a new red for the loop above (15–18 min, not 75–95); only a pass goes on to
#     preflight and the full gate. The stamp still comes only from scripts/gate.sh.
#   * LABELS: run n is the first n free across gate<label>-run<n>.log, preflight<label>-r<n>.log and
#     privacy<label>-r<n>.log, so a not-clean preflight (which leaves no gate log to move) can no longer make the
#     next attempt reuse its label (248-r2 ran twice).
#   * OVERRIDE: RED_HANDLER_FORCE=1 skips the stop rule for this invocation's FIRST decision only — for a hand fix
#     the signature cannot see (a registry shard edited by hand, a wave pulled). A relaunched handler on the same
#     label reads the state, so it stops again at once unless something changed.
#
# c226 (hook c226-red-handler-targeted, 2026-10-09; the Janitor: "Let's do the targeted retry lane"): A PRIVACY RED IS
# RE-CHECKED WHERE IT IS, AND WAITS RATHER THAN GRINDS. Cycle 370 spent four whole-tree privacy scans (~55 min) on one ledger
# row on one file while its fix waited on a desk ruling.
#   * TARGETED: a privacy red whose term-free items all name a file (global, scoped, header-detail) writes those paths to
#     $SCRATCH_ROOT/red-handler/<label>-<n>.targets and re-checks them alone with the gate's own matcher
#     (`npm run privacy -- --only-files <list>`, privacy-check.mjs's file-list mode): seconds. Any item naming no file (over 40
#     hits, a disclosure line, no FAIL line) keeps the whole-tree re-check. A targeted red counts an attempt; a targeted pass
#     goes on to preflight and the FULL gate, which scans the whole tree and alone stamps green.
#   * PATIENT: where the stop rule fires on a privacy red (same fingerprint, same signature, redactors changed 0), the handler
#     WAITS instead, spending no attempt: every $RED_HANDLER_POLL s (60) it hashes what the re-check reads (the ledger, this
#     branch's fragment as privacy-check.mjs picks it, scripts/ + config + package.json, memorials + documents, the listed
#     files), and re-checks when one changes (that re-check is the attempt). Other lanes' ledger-pending/ fragments do not
#     wake it: privacy-check on main never reads them. HARD STOP: $RED_HANDLER_WAIT_MAX s (21600 = 6 h) of waiting in all,
#     then the identical-red stop below, unchanged. Non-privacy reds take exactly the path they always took.
# hook c779 (lane REDTARGET1, 2026-11-18; card queue-first-machinery-1117; GAVELS 2026-11-17: CYCLE LENGTH IS THE
# CORE PROBLEM, THE MACHINERY IS THE COORDINATOR'S, PRIVACY IS THE BAR): A CHEAP PASS THE GATE WILL CONTRADICT IS NOT
# A PASS. c226's targeted re-check and the gate's privacy step are the SAME matcher (privacy-check.mjs --only-files
# intersects git's file list and runs every check as the whole-tree run does); what differs is the tree each reads.
# refresh:links (cross-reference.mjs) GENERATES characters/<id>.html and characters/a-z/*.html, and the gate runs it
# immediately before its privacy step, so a redaction the redactors write into such a page is gone before the gate
# reads it: the cheap check passes on the tree on disk and the full gate goes red on the identical fingerprint.
#   * NOT A VERDICT: where every file a privacy red names is a page the gate regenerates, every item comes from the
#     main ledger, the named row(s) are still plain deny rows carrying no filed allow, and nothing else was repaired
#     this round (no c729 count fix, no c747 set-aside), a targeted PASS stops the handler instead of buying a
#     preflight and a full gate. Cycles 866 (4 h 02 m) and 867 (3 h 46 m) each paid that four times and ended in a
#     hand fix regardless. RED_HANDLER_FORCE=1 on attempt 1 overrides it, for a ruling that landed mid-gate.
#   * BACKSTOP: every targeted pass is recorded, term-free, in $SCRATCH_ROOT/red-handler/<label>.targeted-passed
#     (fingerprint, file count, when). When a FULL gate red repeats a fingerprint that file carries, the cheap check
#     and the gate have disagreed on it: the handler logs the disagreement and stops, rather than re-running.
#   Both only ever turn a pass into a stop: nothing here can make the gate, or the cheap check, pass more.
# hook c785 (lane REDFAST1, 2026-11-18; the Janitor the same evening: "Most steps cost the size of the museum, not
# the size of the change ... I want you to be aggressive and fix this"; GAVELS 2026-11-17: CYCLE LENGTH IS THE CORE
# PROBLEM, EVERY CYCLE CHECKS WHAT CHANGED, THE MACHINERY IS THE COORDINATOR'S, PRIVACY IS THE BAR): A RED THAT IS
# FIXED COSTS MINUTES, NOT A RE-RUN. The gate that opens an attempt runs build:data -> refresh:links -> chrome ->
# stats -> find-record:index -> privacy -> check; when privacy is the step that failed, everything before it PASSED
# and its output IS the tree on disk, and check never ran. Today the handler cannot stamp (only scripts/gate.sh may),
# so a fix pays a fresh preflight and a whole second gate to re-establish what the first one already proved: cycle
# 871 did it twice -- targeted re-check 34 s, then 26 min of preflight and 17 min of gate; targeted re-check 37 s,
# then 23 min and 22 min -- and the fix in both rounds was a one-row ledger allow that touched no page at all.
#   * RESUME: after the privacy re-check PASSES, where this round repaired nothing on the tree (no redactor
#     occurrence, no c729 count fix, no c747 set-aside), the tree's own stat fingerprint is unchanged since the
#     attempt began, and scripts/ and the registries have not moved, the handler re-runs the GATE with
#     GATE_RESUME_FROM=privacy: scripts/gate.sh skips the five generator steps it has already run on these exact
#     bytes, runs privacy and check for real, and writes its own stamp over the whole tree. No preflight, no regen.
#   * THE RE-CHECK SCOPE IS THE PRIVACY BAR: the red's own pages against every ledger term, AND every page under the
#     scope of any ledger row ADDED since the attempt began -- so a red fixed by an allow is re-checked over the
#     allow's own scope. Any added deny-like row, an unresolvable or unbounded scope, or a moved ledger-pending
#     fragment makes the resumed gate read the WHOLE tree instead: a new deny always reaches every page.
#   * It DECLINES in every other case, and the handler then takes exactly the path it takes today. A resumed gate
#     that comes back red falls through to that same path, so a red that persists still stops the cycle.
# hook c982 (lane RHINPUT1, 2026-12-23): A CHANGED INPUT IS WEIGHED ONLY WHERE THE RED'S OWN STEP CAN READ IT. The
# privacy ledger and ledger-pending/ are weighed for a red whose items name the privacy step or a privacy-check line;
# for a red of validate / check:cycle:scoped that names no privacy item they are not, because privacy-check.mjs is
# their only reader. scripts/ and the registries are weighed for every red. An unknown step, a preflight, a privacy
# red and a red of both kinds compare the whole signature, as today. See the stop rule itself for run 1048's numbers.
# hook c984 (lane RHINPUT1, 2026-12-24): THE SAME TEST, A WIDER DOOR. The generator steps chrome and stats are named
# beside validate and check:cycle:scoped (read for this hook: they stamp the served tree from the registry alone),
# and a red of ANY gate step that died of memory -- rc 134/137 or V8's heap message in THAT STEP'S OWN section of
# the gate log, and never a `timeout -k` kill -- is weighed the same way: run 1049 paid a third 40-minute
# refresh:links for a heap death a ledger row could never have mended. refresh:links, find-record:index and
# build:data are not named (they read the ledger, or the workshop). A privacy item still weighs the whole.
# Exit 0 = green (a stamp exists, the chain may run). Exit 1 = still red (identical red, or max-attempts reached);
# that is a hand-fix, and it is correct for it to stop here rather than keep grinding.
set -u
. "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

LABEL="${1:?usage: red-handler.sh <label> [max-attempts]}"
MAX="${2:-4}"
GATELOG="$SCRATCH_ROOT/gate$LABEL.log"
RH_DIR="$SCRATCH_ROOT/red-handler"; RH_STATE="$RH_DIR/$LABEL.state"; RH_HIST="$RH_DIR/$LABEL.history.tsv"
RH_PASSED="$RH_DIR/$LABEL.targeted-passed"   # hook c779: every targeted re-check that PASSED (fingerprint, file count, when)
RS_TREE0=; RS_SIG0=; RS_ROWS0=                # hook c785: this attempt's own snapshots (tree, inputs, ledger row keys)
RS_GATESIG=; RS_SIG_NOW=                      # hook c785 FIXED (RESUMEFIX1): the privacy inputs the RED GATE read, and now
# hook c785: one component of an rh_py signature line ("ledger=.. ledger-pending=.. scripts=.. registries=..").
rs_field() { printf '%s\n' "$2" | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
FORCE="${RED_HANDLER_FORCE:-0}"
POLL="${RED_HANDLER_POLL:-60}"; WAIT_MAX="${RED_HANDLER_WAIT_MAX:-21600}"; WAITED=0   # hook c226: the privacy wait
mkdir -p "$RH_DIR"

# ---- THE CYCLE LOCK (hook c805, lane CYCLELOCK2, 2026-11-19) -------------
# This driver writes the museum tree, so it holds SCRATCH_ROOT/cycle.lock for its whole life: the one
# take, in scripts/ops/_common.sh. The red handler redacts, re-runs preflight and re-runs the gate, for hours;
# relaunched by hand on a label it held nothing until c805.
# Inside a cycle the lock is already held above this run and the helper runs straight on, so nothing
# about a cycle changes. By hand, while a cycle or another driver holds it, this run REFUSES at once
# (rc 75) instead of writing under it -- a held lock, which is what busy-lock.sh's `cycle` scope asks
# for. Its /proc sweep for driver names stays live all the same: cycle.lock.ARMED is deliberately NOT
# written while a bare `npm run gate` (museum/scripts/gate.sh) still holds no lock of its own.
ops_cycle_lock_take "red-handler $LABEL" || exit $?

[ -f "$GATELOG" ] || { ops_say "red-handler $LABEL: no gate log at $GATELOG"; exit 2; }
if grep -q 'GATE_RC=0' "$GATELOG"; then
  ops_say "red-handler $LABEL: gate is already green — nothing to do"
  exit 0
fi

# rh_py <fingerprint LOG OUT [STEP] | signature>  — term-free helpers; nothing they print carries a term or a quoted line.
rh_py() {
python3 -I - "$@" <<'PY'
import hashlib, os, re, sys
cmd = sys.argv[1]
if cmd == "fingerprint":
    log, out = sys.argv[2], sys.argv[3]
    L = open(log, encoding="utf-8", errors="replace").read().split("\n")
    step, lo, hi = None, 0, len(L)
    starts = {}
    for i, l in enumerate(L):
        m = re.search(r"gate-step (\S+) start$", l)
        if m: starts[m.group(1)] = i
        m = re.search(r"gate-step (\S+) done rc=(\d+)", l)
        if m and m.group(2) != "0": step, lo, hi = m.group(1), starts.get(m.group(1), 0), i
    if step is None and starts:            # a step that started and never reported (crash, kill)
        last = max(starts, key=starts.get)
        if not any(re.search(r"gate-step %s done" % re.escape(last), l) for l in L): step, lo = last, starts[last]
    if step is None and len(sys.argv) > 4: step = sys.argv[4]      # the caller knows the kind (a privacy-only log)
    if step is None:
        if any(l.startswith("PREFLIGHT_RC=") for l in L): step = "preflight"
        elif any("PRIVACY-FAIL" in l for l in L) and not any("✗" in l for l in L): step = "privacy"   # pre-c55 log: no step lines
        else: step = "unknown"
    sec = L[lo:hi + 1]
    items = []
    if step == "privacy":
        for l in sec:
            if "PRIVACY-FAIL" not in l: continue
            m = re.search(r"ledger term in tree \{(.*?)\}(\s*\[out-of-character structure\])?: ([^:]+):", l)
            if m:
                tags = re.findall(r"\[([\w-]+)\] ledger-row (\d+)(?: class=([\w-]+))?", m.group(1))
                ooc = "ooc" if m.group(2) else "-"
                for src, row, cls in (tags or [("unresolved", "-", "-")]):
                    items.append("privacy\tglobal\t%s:row%s\t%s\t%s\t%s" % (src, row, cls or "-", m.group(3), ooc))
                continue
            m = re.search(r"scoped ledger term ledger-row (\d+)(?: class=([\w-]+))?[^\[]*\[([^\]]*)\].*? in (\S+?):\d+\s*$", l)
            if m:
                items.append("privacy\tscoped\t%s:row%s\t%s\t%s" % (m.group(3), m.group(1), m.group(2) or "-", m.group(4))); continue
            m = re.search(r"unredacted header detail in ([^:]+):", l)
            if m: items.append("privacy\theader-detail\t%s" % m.group(1)); continue
            m = re.search(r"\.\.\.and (\d+) more ledger hits", l)
            if m: items.append("privacy\tmore-hits\t%s" % m.group(1)); continue
            # hook c729 (lane RHCOUNT1, 2026-11-17): THE DISCLOSURE-COUNT CLASS, its own item naming the file,
            # so such a red is targetable and the handler can re-set the declaration from the page's own markers
            # instead of waiting. Term-free as every item is: the served path and the two numbers privacy-check.mjs
            # printed, never a term, never a quoted line, never a line number.
            m = re.search(r"(\S+\.html): (\d+) redaction marker\(s\) but provenance (?:declares (\d+)|discloses (none))", l)
            if m:
                items.append("privacy\tdeclared-count\t%s\t%s\t%s" % (m.group(1), m.group(2), m.group(3) or m.group(4)))
                continue
            if "ledger not found" in l: items.append("privacy\tledger-missing"); continue
            m = re.search(r"publish-shape ([HJK]) .*?unwithheld in (\S+):\d+ shape=.*? len=\d+ fp=(\S+)", l)
            if m:
                items.append("privacy\tpublish-shape\t%s:fp%s\t-\t%s" % (m.group(1), m.group(3), m.group(2))); continue
            # JSET2 (2026-12-04): AN UNPARSED FAIL LINE KEEPS THE FILE IT FAILED ON. The hash alone
            # threw the one thing a withdrawal (or any other where-based repair) needs away: 13,550 of
            # the 13,572 unmappable items over cycles 934-963 were this class, every one of them a
            # check whose own message DOES name its file (contact-shape, hook c463, is the measured
            # case). The path tokens of the line are appended as further tab fields -- tree-relative,
            # no climb, a served or registry extension, sorted and de-duplicated. NOTHING ELSE OF THE
            # LINE IS KEPT: no term, no quoted context, no line number, and the item's own identity is
            # still the hash, so no fingerprint changes shape for a line that names no file. Every
            # existing reader splits on tabs and reads the fields it knows (rh_py targets/counts/
            # voidable all require f[1] to be their own class), so the extra fields are inert to them.
            _pf = sorted({_t for _t in re.findall(r"(?<![\w./-])((?:[A-Za-z0-9._-]+/)+[A-Za-z0-9._-]+\.(?:html|json))(?![\w])", l)
                          if not _t.startswith("/") and ".." not in _t.split("/")})
            items.append("\t".join(["privacy", "other",
                                    hashlib.sha1(l.split("PRIVACY-FAIL", 1)[1].encode()).hexdigest()[:12]] + _pf))
        if not items:   # privacy died without a FAIL line: hash its error lines, never print them
            err = [l.strip() for l in sec if re.search(r"Error|Traceback|RED", l)]
            items.append("privacy\tno-fail-line\t%s" % hashlib.sha1("\n".join(err).encode()).hexdigest()[:12])
    else:
        rx = re.compile(r"✗|Traceback|TypeError|Error:|[1-9][0-9]* problem\(s\)")
        for l in sec:
            if not rx.search(l) or re.search(r"stamped|recently-added", l): continue
            l = re.sub(r"^\d{4}-\d\d-\d\dT[\d:]+Z ", "", l).strip()
            l = re.sub(r"\s+", " ", l)
            items.append("%s\terr\t%s" % (step, l))
        if not items:
            rc = next((l for l in L if re.match(r"(PREFLIGHT|GATE)_RC=", l)), "rc=?")
            items.append("%s\tno-fail-line\t%s" % (step, rc.strip()))
    items = sorted(set(items))
    open(out, "w", encoding="utf-8").write("\n".join(items) + "\n")
    print("%s\t%s\t%d" % (hashlib.sha1("\n".join(items).encode()).hexdigest(), step, len(items)))
elif cmd == "signature":
    M, W = os.environ["MUSEUM_ROOT"], os.environ["WORKSHOP_ROOT"]
    def tree(*roots):
        fs = []
        for r in roots:
            if os.path.isfile(r): fs.append(r)
            elif os.path.isdir(r):
                for d, dn, fn in os.walk(r):
                    dn[:] = sorted(x for x in dn if x != "__pycache__")
                    fs += [os.path.join(d, f) for f in sorted(fn) if not f.endswith(".pyc")]
        h = hashlib.md5()
        for f in sorted(fs):
            h.update(f.encode() + b"\0")
            try: h.update(hashlib.md5(open(f, "rb").read()).digest())
            except OSError: h.update(b"unreadable")
        return h.hexdigest()[:16]
    comps = [("ledger", tree(W + "/privacy/redaction-ledger.tsv")),
             ("ledger-pending", tree(W + "/privacy/ledger-pending")),
             ("scripts", tree(M + "/scripts", M + "/ops/config.env", M + "/package.json")),
             ("registries", tree(M + "/data/memorials.json", M + "/data/documents.json"))]
    print(" ".join("%s=%s" % c for c in comps))
elif cmd == "targets":   # hook c226-red-handler-targeted: the files a privacy red's term-free items name, one per line
    items, out = sys.argv[2], sys.argv[3]
    files = []
    for l in open(items, encoding="utf-8").read().split("\n"):
        if not l.strip(): continue
        f = l.split("\t")
        if len(f) >= 5 and f[0] == "privacy" and f[1] in ("global", "scoped"): p = f[4]
        elif len(f) >= 3 and f[0] == "privacy" and f[1] == "header-detail": p = f[2]
        elif len(f) >= 3 and f[0] == "privacy" and f[1] == "declared-count": p = f[2]   # hook c729
        else: sys.exit(3)   # an item naming no file (more-hits, other, no-fail-line, ledger-missing): not targetable
        p = p.strip()
        if not p or p.startswith("/") or ".." in p.split("/"): sys.exit(3)
        files.append(p)
    if not files: sys.exit(3)
    files = sorted(set(files))
    open(out, "w", encoding="utf-8").write("\n".join(files) + "\n")
    print(len(files))
elif cmd == "counts":   # hook c729: the served pages a privacy red's items name as declared-count mismatches
    items, out = sys.argv[2], sys.argv[3]
    files = []
    for l in open(items, encoding="utf-8").read().split("\n"):
        f = l.split("\t")
        if len(f) < 3 or f[0] != "privacy" or f[1] != "declared-count": continue
        p = f[2].strip()
        if not p or p.startswith("/") or ".." in p.split("/"): sys.exit(3)
        files.append(p)
    if not files: sys.exit(3)   # no count item in this red: nothing for the count fixer
    files = sorted(set(files))
    open(out, "w", encoding="utf-8").write("\n".join(files) + "\n")
    print(len(files))
elif cmd == "voidable":   # hook c779: is a targeted PASS on these files the gate's verdict, or only the redactors' own edit?
    # Exit 0 (and print a term-free count line) only when ALL of these hold, so the handler may stop on the cheap
    # pass alone; exit 3 for anything else, and the handler then takes exactly the path it takes today:
    #   * every term-free item is a global/scoped ledger hit naming a FILE (a more-hits, other, header-detail,
    #     declared-count, ledger-missing or no-fail-line item is not this hook's call);
    #   * every item comes from the MAIN ledger, not a ledger-pending fragment (a lane's fragment can move under us);
    #   * every named path is a page the gate's own build:data/refresh:links/chrome steps GENERATE, by the same
    #     shapes scripts/ops/set-aside.py uses for a generated page (characters|units|titles|shows|rps)/<id>.html,
    #     (characters|units|titles)/a-z/<x>.html and promotions/<p>/(index|roster|titles|shows|storylines).html;
    #   * every named ledger row is STILL a plain deny row (deny / already-denied / applied, as privacy-check.mjs
    #     reads a status base) and its term carries no row with the filed status "allow" -- so a ruling filed while
    #     the gate ran (the one way such a pass could be real) refuses here and the full gate decides as usual.
    # The ledger is read as scripts/ops/gate-fail-redact.py reads it and NOTHING from it is printed: this arm prints
    # two counts and nothing else -- no term, no row content, no line number.
    items, targets = sys.argv[2], sys.argv[3]
    W = os.environ["WORKSHOP_ROOT"]
    GEN = re.compile(r"^(?:characters|units|titles|shows|rps)/[^/]+\.html$"
                     r"|^(?:characters|units|titles)/a-z/[^/]+\.html$"
                     r"|^promotions/[^/]+/(?:index|roster|titles|shows|storylines)\.html$")
    rows, paths = [], []
    for l in open(items, encoding="utf-8").read().split("\n"):
        if not l.strip(): continue
        f = l.split("\t")
        if len(f) < 5 or f[0] != "privacy" or f[1] not in ("global", "scoped"): sys.exit(3)
        m = re.match(r"^([\w-]+):row(\d+)$", f[2].strip())
        if not m or m.group(1) != "ledger": sys.exit(3)
        p = f[4].strip()
        if not GEN.match(p): sys.exit(3)
        rows.append(int(m.group(2))); paths.append(p)
    if not rows: sys.exit(3)
    want = [x for x in open(targets, encoding="utf-8").read().split("\n") if x.strip()]
    if sorted(set(want)) != sorted(set(paths)): sys.exit(3)   # the list the re-check ran on IS the red's own files
    try:
        L = [x.split("\t") for x in open(W + "/privacy/redaction-ledger.tsv", encoding="utf-8").read().split("\n")]
    except OSError:
        sys.exit(3)
    def sbase(s):
        s = (s or "").strip().lower()
        cuts = [i for i in (s.find(" ("), s.find(",")) if i > 0]
        return (s[:min(cuts)] if cuts else s).strip()
    DENY = {"deny", "already-denied", "applied"}
    allowed = set(r[0].strip().lower() for r in L
                  if len(r) >= 3 and r[0].strip() and not r[0].startswith("#") and (r[2] or "").strip() == "allow")
    for n in sorted(set(rows)):
        cands = [L[c] for c in (n - 1, n, n + 1)
                 if 0 <= c < len(L) and L[c] and L[c][0].strip() and not L[c][0].startswith("#")]
        if not [r for r in cands if len(r) >= 3 and sbase(r[2]) in DENY and r[0].strip().lower() not in allowed]:
            sys.exit(3)
    print("generated-pages=%d ledger-rows=%d" % (len(set(paths)), len(set(rows))))
elif cmd == "treesig":   # hook c785: has ANYTHING written to the museum tree? A stat fingerprint, nothing read
    # git's own view of what is modified, staged or untracked, plus each of those paths' size and mtime. It answers
    # one question only -- did the tree move since the attempt began -- and prints one 16-hex digest. No file content
    # is read, nothing is written, and no path is printed.
    import subprocess
    M = os.environ["MUSEUM_ROOT"]
    r = subprocess.run(["git", "-C", M, "status", "--porcelain", "-uall", "-z"], capture_output=True)
    if r.returncode != 0: sys.exit(3)
    h = hashlib.md5()
    h.update(("%d" % len(r.stdout)).encode())
    for rec in r.stdout.split(b"\0"):
        if len(rec) < 4: continue
        p = rec[3:].decode("utf-8", "replace")
        h.update(rec[:3] + p.encode() + b"\0")
        try:
            st = os.stat(os.path.join(M, p))
            h.update(("%d:%d" % (st.st_size, st.st_mtime_ns)).encode())
        except OSError:
            h.update(b"absent")
    print(h.hexdigest()[:16])
elif cmd == "genpages":   # hook c785: which of the pages this red names does the gate GENERATE?
    # The same shapes scripts/ops/set-aside.py and hook c779 use. A redaction written into one of these is undone by
    # the gate's own refresh:links/chrome (hooks c80, c736, c779), so the resume may put such a page back exactly as
    # the red gate built it; a NON-generated page's redaction is real and is never touched here. Paths only.
    targets, out = sys.argv[2], sys.argv[3]
    GEN = re.compile(r"^(?:characters|units|titles|shows|rps)/[^/]+\.html$"
                     r"|^(?:characters|units|titles)/a-z/[^/]+\.html$"
                     r"|^promotions/[^/]+/(?:index|roster|titles|shows|storylines)\.html$")
    keep = []
    for l in open(targets, encoding="utf-8").read().split("\n"):
        p = l.strip()
        if not p: continue
        if p.startswith("/") or ".." in p.split("/"): sys.exit(3)
        if GEN.match(p): keep.append(p)
    open(out, "w", encoding="utf-8").write("\n".join(sorted(set(keep))) + "\n")
    print(len(set(keep)))
elif cmd == "rowkeys":   # hook c785: the ledger as OPAQUE ROW KEYS, c752's shape -- never a term, never a row's text
    # Per row: a sha1 of its own first three columns (term, class, status) cut to 16 hex, whether the status base is
    # "allow" or anything else, and its scope column, which holds page paths and nothing else. That is enough to say
    # which rows the ledger GAINED while the handler worked, and what pages a gained allow covers; it resolves no
    # term and discloses none.
    out = sys.argv[2]
    W = os.environ["WORKSHOP_ROOT"]
    try:
        fh = open(W + "/privacy/redaction-ledger.tsv", encoding="utf-8", errors="replace")
    except OSError:
        sys.exit(3)
    rows = []
    with fh:
        for line in fh:
            if not line.strip() or line.startswith("#"): continue
            c = line.rstrip("\n").split("\t")
            st = (c[2] if len(c) > 2 else "").strip().lower()
            base = st.split(" (")[0].split(",")[0].strip()
            scope = (c[3] if len(c) > 3 else "").strip()
            rows.append("%s\t%s\t%s" % (hashlib.sha1("\t".join(c[:3]).encode()).hexdigest()[:16],
                                        "allow" if base == "allow" else "deny", scope))
    open(out, "w", encoding="utf-8").write("\n".join(rows) + "\n")
    print(len(rows))
elif cmd == "rowdelta":   # hook c785: which rows the ledger GAINED since the snapshot, by key alone
    # Prints two counts and writes the gained ALLOW rows' scope parts (page paths) to <out>. A gained deny-like row
    # is counted and nothing of it is written: the caller's answer to one is the whole tree.
    old, new, out = sys.argv[2], sys.argv[3], sys.argv[4]
    def load(p):
        d = {}
        for l in open(p, encoding="utf-8").read().split("\n"):
            if not l.strip(): continue
            f = l.split("\t")
            d.setdefault(f[0], []).append(f[1:])
        return d
    try:
        O, N = load(old), load(new)
    except OSError:
        sys.exit(3)
    deny = allow = 0
    scopes = []
    for k, vs in N.items():
        extra = len(vs) - len(O.get(k, []))
        if extra <= 0: continue
        for v in vs[:extra]:
            if not v or v[0] != "allow": deny += 1; continue
            allow += 1
            scopes.append(v[1].strip() if len(v) > 1 and v[1].strip() else "*")
    open(out, "w", encoding="utf-8").write("\n".join(sorted(set(scopes))) + "\n")
    print("added-deny=%d added-allow=%d" % (deny, allow))
elif cmd == "resumescope":   # hook c785: the file list the RESUMED gate's privacy step reads
    # The red's own pages, plus every file under the scope parts handed in (a gained allow's own scope: a path, a
    # path prefix, or hook c751's page-name pattern). Exit 3 -- and the caller then resumes over the WHOLE tree --
    # for an unscoped "*", a scope that resolves to more than <cap> files, an absolute or climbing path, or a git
    # failure. The file list is git's own, exactly the one privacy-check.mjs intersects --only-files against.
    targets, scopes, out, cap = sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
    import fnmatch, subprocess
    M = os.environ["MUSEUM_ROOT"]
    want = set(x.strip() for x in open(targets, encoding="utf-8").read().split("\n") if x.strip())
    parts = []
    try: raw = open(scopes, encoding="utf-8").read().split("\n")
    except OSError: raw = []
    for l in raw:
        for x in l.split(","):
            x = x.strip().lstrip("/")
            if not x: continue
            if x == "*": sys.exit(3)
            parts.append(x)
    if parts:
        r = subprocess.run(["git", "-C", M, "ls-files", "-co", "--exclude-standard", "-z"], capture_output=True)
        if r.returncode != 0: sys.exit(3)
        files = [p.decode("utf-8", "replace") for p in r.stdout.split(b"\0") if p]
        for x in parts:
            if "*" in x or "?" in x: want.update(f for f in files if fnmatch.fnmatch(f, x))
            elif x.endswith("/"): want.update(f for f in files if f.startswith(x))
            else: want.update(f for f in files if f == x or f.startswith(x + "/"))
            if len(want) > cap: sys.exit(3)
    for p in want:
        if not p or p.startswith("/") or ".." in p.split("/"): sys.exit(3)
    if not want: sys.exit(3)
    open(out, "w", encoding="utf-8").write("\n".join(sorted(want)) + "\n")
    print(len(want))
elif cmd == "waitsig":   # hook c226: what the (targeted) privacy re-check reads; [list] adds the listed files' contents
    import subprocess
    M, W = os.environ["MUSEUM_ROOT"], os.environ["WORKSHOP_ROOT"]
    def tree(*roots):
        fs = []
        for r in roots:
            if os.path.isfile(r): fs.append(r)
            elif os.path.isdir(r):
                for d, dn, fn in os.walk(r):
                    dn[:] = sorted(x for x in dn if x != "__pycache__")
                    fs += [os.path.join(d, f) for f in sorted(fn) if not f.endswith(".pyc")]
        h = hashlib.md5()
        for f in sorted(fs):
            h.update(f.encode() + b"\0")
            try: h.update(hashlib.md5(open(f, "rb").read()).digest())
            except OSError: h.update(b"unreadable")
        return h.hexdigest()[:16]
    try: br = subprocess.run(["git", "-C", M, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip()
    except OSError: br = ""
    frag = W + "/privacy/ledger-pending/" + br.replace("/", "-") + ".tsv" if br and br not in ("main", "HEAD") else ""
    comps = [("ledger", tree(W + "/privacy/redaction-ledger.tsv")), ("fragment", tree(frag) if frag else "none"),
             ("scripts", tree(M + "/scripts", M + "/ops/config.env", M + "/package.json")),
             ("registries", tree(M + "/data/memorials.json", M + "/data/documents.json"))]
    if len(sys.argv) > 2 and sys.argv[2]:
        names = [x for x in open(sys.argv[2], encoding="utf-8").read().split("\n") if x.strip()]
        h = hashlib.md5()
        for x in sorted(names):
            h.update(x.encode() + b"\0")
            try: h.update(hashlib.md5(open(os.path.join(M, x), "rb").read()).digest())
            except OSError: h.update(b"absent")
        comps.append(("files", h.hexdigest()[:16]))
    print(" ".join("%s=%s" % c for c in comps))
PY
}
rh_get() { [ -f "$RH_STATE" ] && sed -n "s/^$1=//p" "$RH_STATE" | tail -1; }
rh_next_n() {
  local n=1
  while [ -e "$SCRATCH_ROOT/gate$LABEL-run$n.log" ] || [ -e "$SCRATCH_ROOT/preflight$LABEL-r$n.log" ] \
     || [ -e "$SCRATCH_ROOT/privacy$LABEL-r$n.log" ]; do n=$((n + 1)); done
  echo "$n"
}
# hook c80: the redactors never write into markup or a stamped chrome region; such a hit is printed as "<file>:<line>: in markup|in
# chrome: not redacted — the generator must change" (no term) and surfaced here, so a red the redactors refuse is visible in the
# cycle log; the identical-red stop rule below then stops the loop (nothing changed, same fingerprint).
rh_kept() { printf '%s\n' "$1" | grep -F ': not redacted — the generator must change' | head -20 | sed 's/^/red-handler: /' >&2; }
rh_redact() {   # $1 = a log carrying PRIVACY-FAIL lines; prints the total occurrences the two redactors changed
  local out a b
  out=$(python3 -I "$OPS_DIR/redact-gate-hits.py" "$1" 2>&1); printf '%s\n' "$out" | tail -3 >&2; rh_kept "$out"
  a=$(printf '%s\n' "$out" | sed -n 's/^redacted \([0-9][0-9]*\) occurrence.*/\1/p' | tail -1)
  out=$(python3 -I "$OPS_DIR/gate-fail-redact.py" "$1" 2>&1); printf '%s\n' "$out" | tail -3 >&2; rh_kept "$out"
  b=$(printf '%s\n' "$out" | sed -n 's/^gate-flagged occurrences redacted: \([0-9][0-9]*\).*/\1/p' | tail -1)
  # an unparseable count is treated as a change: never stop on a guess
  [ -n "$a" ] && [ -n "$b" ] || { echo "unknown"; return; }
  echo $((a + b))
}

# hook c226-red-handler-targeted: rh_wait. An identical privacy red waits, spending no attempt, for an input its re-check reads
# to change (rh_py waitsig: the ledger, this branch's fragment, scripts, registries, the listed files), polling every $POLL s.
# 0 = one changed ($sig refreshed; the caller re-checks, and that is the attempt); 1 = $WAIT_MAX s of waiting in all have
# passed in this invocation (the caller stops exactly as the identical-red stop always has). Logs one line each way; no term.
rh_wsig() { if [ "$tg" = 1 ]; then rh_py waitsig "$TGT"; else rh_py waitsig; fi; }
rh_wait() {
  local w0 w t0 now moved left
  # ---- lane KSTAND1 (2026-12-29): DO NOT WAIT SIX HOURS FOR A ROW NOBODY CAN FILE ----------------
  # THE FAULT, measured on the two landings that waited. This driver holds the cycle lock for its
  # whole life -- or runs under a cycle that holds it -- and then waits up to $WAIT_MAX s (21,600:
  # six hours) for the privacy LEDGER, among other inputs, to change. But
  # tools/coordinator-2026-09-03/ledger-allow.py takes that same lock before it writes a row, waits
  # 30 s and refuses with exit 8, having written nothing. So while the lock is held NO ledger row can
  # be filed, by anybody, for the whole six hours: the one input this wait is for is locked out by
  # the very run that started it. cycle1063.out and cycle1066.out each show the wait beginning on
  # attempt 2, and neither log ever carries an "input changed after ...s of waiting" line.
  # THE RULE: a run that does not itself hold the cycle lock does not wait. It logs one line and
  # takes the identical-stop road at once -- the run ends, the receipt goes in at lock 0, and the
  # next landing carries it. Returning 1 is exactly that road: the caller writes
  # verdict=identical-stop and exits 1, which is what it already does when a wait times out.
  # WHERE THE WAIT STILL WORKS, UNCHANGED: a run that took the lock ITSELF (ops_cycle_lock_take's own
  # fd 203 -- a hand run on a label, with no cycle above it) can let go of nothing, but a row CAN be
  # filed the moment it finishes, and other weighed inputs -- this branch's fragment, scripts, the
  # registries, the named files -- move whether the lock is held or not. Such a run waits as today.
  if [ -z "$(readlink "/proc/$$/fd/203" 2>/dev/null)" ]; then
    ops_say "red-handler $LABEL: NOT WAITING (lane KSTAND1) — $OPS_CYCLE_LOCK is held above this run, so ledger-allow.py refuses every row for as long as this wait would last: no receipt can reach the ledger and the wait could only ever end at its ${WAIT_MAX}s ceiling. Stopping now instead; file the receipt at lock 0 and the next landing carries it"
    return 1
  fi
  left=$((WAIT_MAX - WAITED)); [ "$left" -gt 0 ] || return 1
  w0=$(rh_wsig); [ -n "$w0" ] || return 1
  { echo "kind=$KIND"; echo "step=$step"; echo "fp=$fp"; echo "sig=$sig"; echo "verdict=waiting"; echo "at=$(date -u +%FT%TZ)"; } > "$RH_STATE"
  ops_say "red-handler $LABEL: identical privacy red (fingerprint ${fp:0:12}; no input changed; the redactors changed nothing) — WAITING for the ledger, this branch's fragment, scripts, registries$([ "$tg" = 1 ] && echo " or the $ntg named file(s)") to change; checking every ${POLL}s for up to ${left}s; no attempt spent"
  t0=$(date +%s)
  while :; do
    sleep "$POLL"
    now=$(date +%s); w=$(rh_wsig)
    if [ -n "$w" ] && [ "$w" != "$w0" ]; then
      WAITED=$((WAITED + now - t0))
      moved=$(for kv in $w; do case " $w0 " in *" $kv "*) ;; *) printf '%s ' "${kv%%=*}";; esac; done)
      sig=$(rh_py signature)
      ops_say "red-handler $LABEL: input changed after $((now - t0))s of waiting (changed: ${moved:-?}) — re-checking; this re-check is attempt $attempt of $MAX"
      return 0
    fi
    if [ $((WAITED + now - t0)) -ge "$WAIT_MAX" ]; then
      WAITED=$((WAITED + now - t0))
      ops_say "red-handler $LABEL: waited $((now - t0))s (${WAITED}s in all; the ceiling is ${WAIT_MAX}s) and no input changed"
      return 1
    fi
  done
}

# hook c982 (lane RHINPUT1, 2026-12-23; the coordinator: "the red-handler repeats a hopeless test for an hour because
# of a change that cannot matter"): A CHANGED INPUT BUYS A RETRY ONLY WHERE THE RED'S OWN STEP CAN READ IT. Run 1048
# went red twice at step check:cycle:scoped -- nine served pages no internal link chain reaches, a matter of links and
# nothing of privacy -- on the identical fingerprint ab992e5f4810 (04:34Z and 05:50Z, 1048.history.tsv), and retried
# both times, because "ledger" and "ledger-pending" had moved between them while scripts and registries were
# byte-identical. Builders write their fragments into privacy/ledger-pending all day, so on a link red the stop rule
# can never fire while anybody builds, and each round costs about 75 minutes.
#   * THE SCOPE: the privacy ledger and ledger-pending are weighed for a red whose items name the privacy step or a
#     privacy-check line -- the only reds whose own re-run reads them. For a red of validate or check:cycle:scoped
#     that names no privacy item they are NOT weighed: privacy-check.mjs is the only reader of either, and the
#     redactors act only on a privacy red's own named hits, so neither can change what a link check reads.
#     scripts/ (the checks themselves, the fixers, ORDER.txt, config.env, package.json) and the registries are
#     weighed for EVERY red, exactly as today: every step reads them.
#   * EVERYTHING ELSE IS AS TODAY: an unknown step, a preflight, a privacy red, and a red carrying items of BOTH
#     kinds all compare the whole signature as they always have, and so does any signature of an unexpected shape.
#     The state file and the history row still record the WHOLE signature, so no later reader changes shape.
#   * IT ONLY EVER TURNS A RETRY INTO A STOP. The red stays red, no stamp is written, the landing stays blocked and
#     the hand fix is still owed; what is saved is the repeat of a test nothing could have changed the result of.
# hook c984 (lane RHINPUT1, 2026-12-24; the coordinator: "a generator step out of memory ... on its hopeless third
# try"): A STEP DEAD OF MEMORY READS NO LEDGER EITHER, AND NEITHER DO THE GENERATORS. Run 1049 went red three times
# at step refresh:links -- exit 134, "FATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of
# memory", fingerprint 034350317745, one item (GATE_RC=134) -- and c982 did not reach it, because refresh:links was
# not in its list: the ledger moved between reds 1 and 2 and bought a third 40-minute run (10:48, 11:34, 12:14;
# 1049.history.tsv). Two mends, both of them c982's own test with a wider door:
#   * DEAD OF MEMORY: a red where the GATE's own step reports rc 134 or 137, or V8's heap message, IN THAT STEP'S
#     OWN SECTION of the gate log (its "gate-step <step> start" line to its "done" line, never the whole log, so no
#     earlier step's death is read as this one's), weighs only scripts (scripts/, the fixers, ORDER.txt,
#     ops/config.env, package.json) and the registries -- what decides how much the step allocates. Whatever the
#     step, the same step dead twice the same way is a STOP: no ledger row ever gave a node process more heap.
#     NOT a heap death, and so untouched: an rc 137 carrying ops_timed's own STEP-TIMEOUT line (`timeout -k` killed
#     it at its step limit), a preflight, a privacy-only run, a cheap re-check, and a step with no section of its own.
#   * THE GENERATOR STEPS: chrome and stats are named beside validate and check:cycle:scoped. Read for this hook,
#     each reads only the museum tree: stamp-chrome.mjs (data/site-config.json, data/promotions.json, the chrome
#     template, a --only-files list resolved under ROOT), stamp-pager.mjs, stamp-promotion-headers.mjs,
#     stamp-translations.mjs, stamp-stats.mjs, stamp-community-ask.mjs, stamp-public.mjs (git, for lastmod) and
#     build-accessions-feed.mjs. refresh:links and find-record:index are NOT named: lane RHINPUTV2 found that
#     cross-reference.mjs (352-375) and find-record-privacy-filter.py (60-61) DO read the ledger and ledger-pending.
#     build:data is not named either: build-data.mjs:66-74 reads a set-aside list in the workshop, which no
#     signature component covers. A red of those three is weighed whole unless its own step died of memory.
#   A red carrying even one privacy item, or a privacy-check line, is still weighed WHOLE, dead of memory or not, so
#   a privacy step that dies of heap keeps its ledger exactly as today. Nothing here makes any check pass.
rh_sec() {   # the FAILED STEP'S OWN section of the gate log, start line to done line, and nothing else
  awk -v s="gate-step $step " 'index($0, s "start") { sec = 1 }
                               sec { print }
                               sec && index($0, s "done") { exit }' "$CUR"
}
rh_oom() {   # hook c984: 0 = the GATE's own step died of memory (the one failure a ledger row cannot mend)
  local sec
  [ "${KIND:-}" = gate ] || return 1            # a preflight, a privacy-only run, a cheap re-check: as today
  case "$step" in ''|unknown|preflight) return 1;; esac
  [ -n "${CUR:-}" ] && [ -f "$CUR" ] || return 1
  sec=$(rh_sec); [ -n "$sec" ] || return 1      # no section of its own: no evidence, so no narrowing
  printf '%s\n' "$sec" | grep -qF 'STEP-TIMEOUT' && return 1   # `timeout -k` killed it (137), not the heap
  printf '%s\n' "$sec" | grep -qE "gate-step $step done rc=(134|137)([^0-9]|$)" && return 0
  printf '%s\n' "$sec" | grep -qE 'Reached heap limit|JavaScript heap out of memory' && return 0
  return 1
}
rh_narrow() {   # 0 = this red's own step cannot read the privacy ledger, so a ledger move is not weighed
  case "$step" in
    validate|check:cycle:scoped|chrome|stats) ;;
    *) rh_oom || return 1;;                         # hook c984: any step, where it died of memory
  esac
  [ -s "$FPOUT" ] || return 1
  cut -f1 "$FPOUT" | grep -qx privacy && return 1
  grep -qF 'privacy-check' "$FPOUT" && return 1
  return 0
}
rh_sigcut() {   # the components every step reads; an unexpected signature shape is weighed whole (fail-closed)
  local c
  c=$(printf '%s\n' "$1" | tr ' ' '\n' | grep -cE '^(scripts|registries)=')
  [ "$c" = 2 ] || { printf '%s' "$1"; return; }
  printf '%s\n' "$1" | tr ' ' '\n' | grep -E '^(scripts|registries)=' | tr '\n' ' '
}

attempt=1
CUR="$GATELOG"; KIND=gate
first=1
wd_done=0   # JSET2: a batch is withdrawn from at most ONCE per invocation; after that, today's path.
while [ "$attempt" -le "$MAX" ]; do
  ops_say "red-handler $LABEL: attempt $attempt of $MAX"
  n=$(rh_next_n)

  # keep each red gate's log under its own run number; the handler reads the newest one
  if [ "$KIND" = gate ]; then RUN="$SCRATCH_ROOT/gate$LABEL-run$n.log"; mv "$CUR" "$RUN"; CUR="$RUN"; fi

  # hook c785 (lane REDFAST1, 2026-11-18): THE ATTEMPT'S OWN SNAPSHOT, taken here -- before the redactors, the count
  # fixer, the set-aside or anything else in this round can write. It is what the resume below is allowed to trust:
  # the tree as the gate that opened this attempt left it (a stat fingerprint), the inputs rh_py signature names, and
  # the ledger's rows as opaque keys. A snapshot that cannot be taken simply leaves the resume declining.
  RS_TREE0=$(rh_py treesig 2>/dev/null) || RS_TREE0=
  RS_SIG0=$(rh_py signature)
  RS_ROWS0="$RH_DIR/$LABEL-$n.rowkeys"
  rh_py rowkeys "$RS_ROWS0" > /dev/null 2>&1 || RS_ROWS0=
  # hook c785, FIXED (lane RESUMEFIX1, 2026-12-02): WHAT THE RED GATE'S PRIVACY STEP ITSELF READ. The snapshots above
  # are taken HERE, which is after the red gate exited, and the ledger one is a set of row keys that leaves the scope
  # column out -- so two ledger changes used to pass the scoped resume while the full check failed (RHPARSEV1: a scope
  # column edited in place, which gains no row key; rows appended between the gate's privacy read and this snapshot,
  # which this snapshot already carries). The gate now prints a content digest of every privacy input into its own log
  # immediately before its privacy step (scripts/gate.sh, scripts/ops/privacy-inputs-sig.py), and that line -- not a
  # snapshot taken here -- is what the resume below must match, whole. No line, an UNREAD line, or no digest at the
  # resume means no resume: this is fail-closed, and the handler then takes exactly the path it takes today.
  RS_GATESIG=
  if [ "$KIND" = gate ]; then RS_GATESIG=$(sed -n 's/^[^ ]* gate-privacy-inputs //p' "$CUR" | tail -1); fi
  case "$RS_GATESIG" in ''|UNREAD*) RS_GATESIG=;; esac

  # 0. fingerprint this red (term-free)
  FPOUT="$RH_DIR/$LABEL-$n.fp"
  # hook c771: a cheap re-check's log carries no gate-step line, so the loop hands its step name to the
  # fingerprint helper as the hint, exactly as a privacy-only log already does.
  hint=; case "$KIND" in privacy) hint=privacy;; gate|preflight) ;; *) hint="$KIND";; esac
  IFS=$'\t' read -r fp step nitems < <(rh_py fingerprint "$CUR" "$FPOUT" $hint)
  [ -n "$fp" ] || { fp="unfingerprinted-$n-$$"; step=${step:-unknown}; }   # a helper failure never matches: no stop on a guess
  ops_say "red-handler $LABEL: red $n ($KIND) step=$step fingerprint=${fp:0:12} items=$nitems (term-free items: $FPOUT)"
  # hook c226: a privacy red whose items all name a file is TARGETABLE; its re-check reads only those files
  TGT="$RH_DIR/$LABEL-$n.targets"; tg=0; ntg=0
  if [ "$step" = privacy ]; then
    if ntg=$(rh_py targets "$FPOUT" "$TGT" 2>/dev/null) && [ -n "$ntg" ]; then tg=1; else tg=0; ntg=0; fi
  fi

  # hook c785 (lane REDFAST1, 2026-11-18): the GENERATED pages this red names, copied aside exactly as the gate that
  # opened this attempt built them, before the redactors touch them. A redaction written into a generated page is
  # undone by the next refresh:links/chrome anyway -- that is hooks c80, c736 and c779 in one sentence -- so where the
  # resume below runs, it puts these bytes back first and the resumed gate's privacy step reads what the red gate
  # read and what the next regen would rebuild, never the redactors' edit. A page the gate does NOT generate is never
  # copied and never put back: a redaction there is real, it persists, and the resume declines on it instead.
  RS_PAGES="$RH_DIR/$LABEL-$n.pages"; RS_GEN="$RH_DIR/$LABEL-$n.genpages"; rs_saved=0; rs_ngen=0
  if [ "$step" = privacy ] && [ "$tg" = 1 ]; then
    if rs_ngen=$(rh_py genpages "$TGT" "$RS_GEN" 2>/dev/null) && [ "${rs_ngen:-0}" -gt 0 ] 2>/dev/null; then
      mkdir -p "$RS_PAGES" && rs_saved=1
      while IFS= read -r rsp; do
        [ -n "$rsp" ] || continue
        cp -p "$MUSEUM_ROOT/$rsp" "$RS_PAGES/$(printf '%s' "$rsp" | tr '/' '%')" 2>/dev/null || rs_saved=0
      done < "$RS_GEN"
      [ "$rs_saved" = 1 ] || ops_say "red-handler $LABEL: could not copy every generated page this red names aside (hook c785) — the resume will decline and this attempt takes today's path"
    else
      rs_ngen=0
    fi
  fi

  # 1. the privacy hits the red named, on the pages it named (a preflight red names none)
  changed=0
  if [ "$KIND" != preflight ]; then changed=$(rh_redact "$CUR"); fi
  sig=$(rh_py signature)

  # hook c729 (lane RHCOUNT1, 2026-11-17): A COUNT RED IS FIXED WHERE IT IS. Cycle 868 went red at 17:41 on one page
  # declaring 3 redactions while carrying 4 markers, and sat there: no redactor touches a disclosure count, so the
  # redactors changed nothing, the fingerprint repeated and rh_wait waited on the ledger, scripts and registries --
  # none of which was ever going to change. The page's markers are the truth (scripts/fixers/fix-disclosure-counts.py,
  # standing in ORDER.txt), so the declaration on exactly the pages THIS red named is re-set here, before the re-check
  # below proves it. It is a real change, so the identical-red stop rule does not fire on it; the pages come from the
  # red's own term-free items and nothing else on the tree is read or written.
  CNT="$RH_DIR/$LABEL-$n.counts"; cf=0; ncnt=0
  if [ "$step" = privacy ] && ncnt=$(rh_py counts "$FPOUT" "$CNT" 2>/dev/null) && [ -n "$ncnt" ]; then
    cout=$(python3 -I "$MUSEUM_ROOT/scripts/fixers/fix-disclosure-counts.py" --only "$CNT" 2>&1)
    printf '%s\n' "$cout" | tail -3 >&2
    cf=$(printf '%s\n' "$cout" | sed -n 's/^pages fixed: \([0-9][0-9]*\).*/\1/p' | tail -1); cf=${cf:-0}
    ops_say "red-handler $LABEL: $ncnt page(s) in this red declare a redaction count their own markers contradict — the standing count fixer re-set $cf of them (list: $CNT)"
    case "$changed" in ''|*[!0-9]*) ;; *) changed=$((changed + cf));; esac
  else
    ncnt=0
  fi

  # JSET2 (2026-12-04; the Janitor the same evening: "I am honestly exhausted by the nonstop whack a mole you play
  # with these issues without ever proactively fixing them at their root" ... "like we have to go through this
  # process for every possible error one at a time"): THE BATCH IS WITHDRAWN FROM, NOT STOPPED. Window 963 landed
  # 0 of 11 because two pages, delivered by two waves of a twelve-wave batch, failed one rule; cycles 959, 960, 961
  # and 963 all stopped red on the same rule and the site published once all day.
  #   RULE-AGNOSTIC, BY CONSTRUCTION: this block tests NO rule, step, check or item class. It runs on EVERY red of
  #   every step -- privacy, preflight, check, chrome, stats, anything added next month -- and hands the red's own
  #   term-free items to scripts/ops/withdraw-wave.py, which asks one question of them: WHERE is the failure, and
  #   which wave of this batch delivered that path. There is no allowlist of rule names anywhere on this road.
  #   IT REFUSES, AND TODAY'S PATH FOLLOWS UNCHANGED, whenever an item names no path at all, an item names a path
  #   no batch wave delivered (a standing page: nothing of this window put it there, so nothing can be withdrawn),
  #   the red maps to more waves than the bound, two waves wrote the same page or row key, or a wave's delta
  #   carries anything it cannot invert. Measured over cycles 934-963: 9 stopped cycles, of which exactly ONE
  #   (963) was the batch's own doing -- it would have withdrawn 2 of 12 waves and landed the other 10; the other
  #   eight were standing pages and take today's path, which is the goal state stated plainly.
  #   ONCE PER INVOCATION: a withdrawal is a real repair, so the regen and ONE full gate follow it (step 4 and 5
  #   below, exactly as a set-aside); if that gate is red again the next attempt takes today's path and the cycle
  #   stops as it does today. There is no loop.
  WD="$RH_DIR/$LABEL-$n.withdraw"; wd=0
  if [ "${RH_WITHDRAW:-1}" = 1 ] && [ "${wd_done:-0}" = 0 ] && [ -s "$FPOUT" ]; then
    wdout=$(python3 -I "$OPS_DIR/withdraw-wave.py" plan --fp "$FPOUT" --label "$LABEL" \
            --max "${RED_HANDLER_WITHDRAW_MAX:-3}" < /dev/null 2>&1); wdrc=$?
    printf '%s\n' "$wdout" > "$WD"; printf '%s\n' "$wdout" | tail -4 >&2
    if [ "$wdrc" = 0 ]; then
      wd=$(printf '%s\n' "$wdout" | sed -n 's/^withdraw-wave: withdrew \([0-9][0-9]*\) of.*/\1/p' | tail -1); wd=${wd:-0}
      wd_done=1
      ops_say "red-handler $LABEL: WITHDREW $wd wave(s) from this batch (JSET2) — every item of this red names a page or row a wave of this batch delivered, so those waves come out WHOLE (pages back to their committed bytes or held aside, rows back to their committed rows or removed, commit-stub lines removed) and the rest of the batch gates and lands. Each withdrawn wave keeps its delta, has its READY and APPLIED markers aside, carries the reason in its own dir and is listed for the drain. Detail: $WD; journal: the wave-withdrawals file. The regen and ONE full gate follow and alone decide."
      case "$changed" in ''|*[!0-9]*) ;; *) changed=$((changed + wd));; esac
    else
      wd=0
      ops_say "red-handler $LABEL: no wave withdrawn (rc $wdrc) — this red is not this batch's doing, or it is wider than the bound; the red takes exactly the path it takes today (detail: $WD)"
    fi
  fi

  # hook c747 (lane GATESET2, 2026-11-17; GAVELS 2026-11-17, the Janitor: cycles are an absurd length, "preserve
  # privacy but not at this absurd cost"): A PRIVACY RED THAT NAMES ONLY PAGES COSTS ONLY THOSE PAGES. Of the 32 reds
  # over cycles 855-869, 17 were privacy reds whose every term-free item named a page, and 13 of the 14 pages named
  # were GENERATED (characters/*.html, characters/a-z/*.html): the gate rebuilds those pages before it runs privacy, so
  # the redactors' work is undone inside the gate, nothing changes, the fingerprint repeats, and the loop below waits
  # or gives up. Not one of the 32 was ever resolved by a retry -- every one took a ledger/allow ruling or a hand fix.
  # scripts/ops/set-aside.py now sets aside exactly what the red named (a generated row masked per D693 or held out of
  # build:data; a non-generated page restored to its committed text or held out), the regen and ONE full gate follow,
  # and the cycle goes on. It REFUSES with exit 3 and changes nothing for an item naming no file, a page it cannot
  # resolve to a row, a term in neither the row nor the page, a declared-count/header-detail item, a served artifact
  # whose committed text carries the term too, and a pair already set aside -- so every other red takes exactly the
  # path it takes today, and a red nothing can set aside still stops here for a hand fix. It redacts nothing, allows
  # nothing and publishes nothing: a set-aside only ever serves LESS of the tree than the tree holds.
  SA="$RH_DIR/$LABEL-$n.set-aside"; sa=0
  # JSET2: and only where the withdrawal above took nothing. The two never fight, by scope: a withdrawal answers a
  # red the BATCH caused (a wave of this window delivered the page or the row), a set-aside answers a red on a page
  # of NON-batch origin (a standing page, or a row the gate generates). Where the withdrawal acted, the pages this
  # red named are already off the tree or back at their committed bytes, so there is nothing left for c747 to set
  # aside and a second repair in one round would make the regen's verdict unreadable.
  if [ "$step" = privacy ] && [ "$tg" = 1 ] && [ "$ncnt" = 0 ] && [ "${wd:-0}" = 0 ] && ! grep -qv '\.html$' "$TGT"; then
    saout=$(python3 -I "$OPS_DIR/set-aside.py" plan --fp "$FPOUT" --targets "$TGT" < /dev/null 2>&1); src=$?
    printf '%s\n' "$saout" > "$SA"; printf '%s\n' "$saout" | tail -4 >&2
    if [ "$src" = 0 ]; then
      sa=$(printf '%s\n' "$saout" | sed -n 's/^set-aside: set aside \([0-9][0-9]*\);.*/\1/p' | tail -1); sa=${sa:-0}
      ops_say "red-handler $LABEL: SET ASIDE $sa of the $ntg page(s) this red named (mask or hold, by what the row carries; what each page cost is in $SA) — the regen and one full gate follow; standing-check and wave-state now carry a GAP line for each until its cause clears"
      case "$changed" in ''|*[!0-9]*) ;; *) changed=$((changed + sa));; esac
    else
      ops_say "red-handler $LABEL: the set-aside REFUSED this red (rc $src) — it stops exactly as it does today (detail: $SA)"
      sa=0
    fi
  fi

  # 2. the stop rule: identical red, identical inputs => the retry is futile, whatever the redactors changed (c736)
  last_fp=$(rh_get fp); last_sig=$(rh_get sig)
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date -u +%FT%TZ)" "$n" "$KIND" "$step" "${fp:0:12}" "$nitems" "$changed" "$sig" >> "$RH_HIST"
  # (2026-11-17, HOOK c736, lane CYCLEROOT1) ONE REPEATED FINGERPRINT IS THE STOP: THE REDACTORS' OWN COUNT NO LONGER
  # BUYS A RETRY. Cycle 867's second attempt spent 19:17-23:04Z on ONE red -- fingerprint d6f039ea871b, three items,
  # all ledger row 1988, on characters/a-z/ffe-ffr.html, characters/a-z/rra-rre.html and
  # characters/adrian-trust-glcw.html. Every round the redactors rewrote 4 occurrences, so "$changed" was 4, so this
  # rule did not fire; the targeted re-check then passed in 43-54 s on the tree the redactors had just left; and the
  # full gate went red again on the same three files, because the gate's own refresh:links and chrome steps REGENERATE
  # those pages from the registry immediately before its privacy step reads them (gate867-run5..8.log: refresh:links
  # rc=0, chrome rc=0, privacy rc=1, every run). A hit in a generated page can be cleared only where the page is
  # generated FROM -- hook c80 says this already for markup and chrome regions -- so redacting the page is not
  # progress, and three further attempts at a 29-44 min preflight and an 18-25 min gate bought nothing.
  # The rule is the fingerprint and the named inputs alone now: same red, same inputs => stop (for a privacy red,
  # c226's wait still comes first, unchanged; RED_HANDLER_FORCE=1 still overrides the first decision). An unparseable
  # redactor count no longer buys a retry either: the fingerprint is the evidence that needs no guess.
  # The ONE exception is c729's standing count fixer, which repairs the served page itself -- a change no input
  # signature can see: its first round still retries, and a second identical red stops.
  # hook c982: weigh only the components this red's own step can read (all four unless rh_narrow)
  if rh_narrow; then
    sigw=$(rh_sigcut "$sig"); last_sigw=$(rh_sigcut "$last_sig"); SIGNAMED="scripts, registries"
    ops_say "red-handler $LABEL: step $step names no privacy item, so the privacy ledger and ledger-pending are not weighed for this red (hook c982; c984 for a generator step, or any step dead of memory) — the inputs weighed are scripts and the registries"
  else
    sigw="$sig"; last_sigw="$last_sig"; SIGNAMED="ledger, ledger-pending, scripts, registries"
  fi
  RHSTOP=0
  if [ "$fp" = "$last_fp" ] && [ "$sigw" = "$last_sigw" ]; then
    RHSTOP=1
    case "${cf:-0}" in
      ''|0|*[!0-9]*) ;;
      *) RHSTOP=0
         ops_say "red-handler $LABEL: identical red (fingerprint ${fp:0:12}) and no named input changed, but this round's standing count fixer re-set $cf page(s) on the served tree -- the one repair the input signature cannot see; retrying once" ;;
    esac
  fi
  if [ "$RHSTOP" = 1 ]; then
    if [ "$FORCE" = 1 ] && [ "$first" = 1 ]; then
      ops_say "red-handler $LABEL: identical red, but RED_HANDLER_FORCE=1 — retrying once"
    elif [ "$step" = privacy ] && rh_wait; then
      :   # hook c226: an input the re-check reads changed while it waited; re-check below (this attempt)
    else
      { echo "kind=$KIND"; echo "step=$step"; echo "fp=$fp"; echo "sig=$sig"; echo "verdict=identical-stop"; echo "at=$(date -u +%FT%TZ)"; } > "$RH_STATE"
      ops_say "red-handler $LABEL: IDENTICAL RED — step $step, fingerprint ${fp:0:12} as last time and no weighed input changed ($SIGNAMED — hook c982 weighs the privacy ledger and ledger-pending only for a red whose own items name privacy); the redactors changed $changed occurrence(s) this round, which on a page the gate's own refresh:links regenerates is not a change the gate will read (hook c736). A retry would reproduce it. STOPPED: hand fix required — where the items name generated pages, the fix is in what they are generated FROM. Logs: $SCRATCH_ROOT/gate$LABEL-run*.log; items: $FPOUT"
      exit 1
    fi
  elif [ "$fp" = "$last_fp" ]; then
    moved=$(for kv in $sigw; do case " $last_sigw " in *" $kv "*) ;; *) printf '%s ' "${kv%%=*}";; esac; done)
    ops_say "red-handler $LABEL: same fingerprint as last time, but not the same inputs (changed inputs: ${moved:-none}; the standing count fixer re-set ${cf:-0} page(s); the redactors changed $changed occurrence(s)) — retrying"
  fi
  # hook c779 (lane REDTARGET1, 2026-11-18): THE BACKSTOP. A FULL gate red that repeats the fingerprint of a red
  # whose CHEAP targeted re-check passed is the cheap check and the gate disagreeing about the same red -- the gate
  # rebuilt the pages the cheap check had read. No round of this loop can close that gap, so the loop stops here and
  # logs it, instead of paying another preflight and gate: on cycle 866's own timestamps that is the 2 h 56 m after
  # its second red, and on 867's the 2 h 41 m after its sixth. It fires only on a GATE red at the privacy step (a
  # cheap red is the two agreeing, which is the design working), only where this round repaired nothing itself
  # (c729's count fixer, c747's set-aside), and only on a fingerprint THIS label's own cheap check passed.
  if [ "$KIND" = gate ] && [ "$step" = privacy ] && [ "${cf:-0}" = 0 ] && [ "${sa:-0}" = 0 ] && [ "${wd:-0}" = 0 ] \
     && [ -f "$RH_PASSED" ] && grep -qF "fp=${fp:0:12}" "$RH_PASSED"; then
    { echo "kind=$KIND"; echo "step=$step"; echo "fp=$fp"; echo "sig=$sig"; echo "verdict=cheap-pass-gate-red"; echo "at=$(date -u +%FT%TZ)"; } > "$RH_STATE"
    ops_say "red-handler $LABEL: DISAGREEMENT (hook c779) — the targeted re-check PASSED on fingerprint ${fp:0:12} earlier in this run (recorded in $RH_PASSED) and the FULL gate is red on that same fingerprint again. The gate rebuilds the pages the cheap check read (build:data, refresh:links, chrome) before its privacy step, so another round would reproduce this red exactly, at a preflight and a gate. STOPPED instead of re-running: hand fix required, where the pages the items name are generated FROM. Items: $FPOUT"
    exit 1
  fi
  first=0
  { echo "kind=$KIND"; echo "step=$step"; echo "fp=$fp"; echo "sig=$sig"; echo "verdict=retry"; echo "at=$(date -u +%FT%TZ)"; } > "$RH_STATE"

  # 3. a privacy red: re-check privacy alone on the tree on disk before paying for a full gate.
  # hook c747: SKIPPED after a set-aside -- the pages on disk are this run's build, so they still carry what the
  # red named until build:data/refresh:links run again; the preflight regen below and the full gate are the check.
  # JSET2: skipped after a withdrawal too, for c747's own reason -- the pages on disk are still this run's build
  # until build:data/refresh:links run again, so the preflight regen below and the full gate are the check.
  if [ "$step" = privacy ] && [ "$sa" = 0 ] && [ "${wd:-0}" = 0 ]; then
    PLOG="$SCRATCH_ROOT/privacy$LABEL-r$n.log"
    t0=$(date +%s)
    if [ "$tg" = 1 ]; then   # hook c226: only the file(s) this red named, by the gate's own matcher
      ops_say "red-handler $LABEL: TARGETED privacy re-check $LABEL-r$n on the $ntg file(s) this red named (list: $TGT; the gate's own matcher; no preflight, no gate)"
      ( cd "$MUSEUM_ROOT" && LC_ALL=C npm run privacy -- --only-files "$TGT" ) > "$PLOG" 2>&1
      prc=$?
    else
      ops_say "red-handler $LABEL: privacy-only re-check $LABEL-r$n on the tree on disk (no preflight, no gate)"
      ( cd "$MUSEUM_ROOT" && LC_ALL=C npm run privacy ) > "$PLOG" 2>&1
      prc=$?
    fi
    ops_rc_line PRIVACY "$prc" "$PLOG"
    if [ "$prc" -ne 0 ]; then
      ops_say "red-handler $LABEL: privacy-only $LABEL-r$n still red (rc=$prc, $(( $(date +%s) - t0 ))s$([ "$tg" = 1 ] && echo ", targeted")) — not gating"
      CUR="$PLOG"; KIND=privacy; attempt=$((attempt + 1)); continue
    fi
    # hook c779 (lane REDTARGET1, 2026-11-18): THE CHEAP PASS IS RECORDED, AND A PASS THE GATE WILL CONTRADICT IS NOT
    # ONE. The redactors have just rewritten the pages this red named; this re-check read them from disk. Where every
    # one of those pages is a page the gate's own build:data/refresh:links/chrome steps regenerate from the registry
    # before its privacy step reads them, the pass is the redactors' edit and nothing else: the full gate will read
    # the regenerated pages and repeat this fingerprint, at a preflight (29-44 min) and a gate (18-25 min). Cycle 866
    # paid that four times (cheap pass 21:51:21Z, gave up 01:53:28Z) and cycle 867 four times (19:18:29Z to
    # 23:04:06Z), and neither red was ever cleared by a retry. So the handler stops here and says where the fix is.
    # rh_py voidable refuses (and nothing below changes) for an item naming no file, a ledger-pending fragment row, a
    # page outside the generated classes, a declared-count red (c729 repairs those), or a named ledger row that is no
    # longer a plain deny row -- the case where a ruling landed while the gate ran and the pass may be real.
    if [ "$tg" = 1 ]; then
      printf 'at=%s\tfp=%s\tfiles=%s\tseconds=%s\n' "$(date -u +%FT%TZ)" "${fp:0:12}" "$ntg" "$(( $(date +%s) - t0 ))" >> "$RH_PASSED"
    fi
    vd=
    if [ "$tg" = 1 ] && [ "$ncnt" = 0 ] && [ "$sa" = 0 ]; then vd=$(rh_py voidable "$FPOUT" "$TGT" 2>/dev/null) || vd=; fi
    # hook c785 (lane REDFAST1, 2026-11-18): c779's void rule rests on its own stated premise -- "the only change
    # this round was the redactors' edit to those pages" -- but it reads that premise off the NAMED row's status
    # alone, and a fix filed anywhere else in the ledger never touches it. Where an input the privacy matcher READS
    # has moved since this attempt's snapshot (the ledger, this branch's ledger-pending fragments, scripts/ or the
    # registries), the premise does not hold and the pass may be the fix working. CYCLE 871's SECOND RED IS THAT
    # CASE: the ledger moved at 22:38:03Z (c226's wait woke on it), the targeted re-check passed in 37 s on the
    # bytes the gate had just failed, and the full gate then went GREEN at 23:23:33Z -- replayed on an overlay with
    # c779 alone, the handler STOPS that red for a hand fix instead. So the void stop abstains when an input moved,
    # which is the case c779's own text excludes ("a ruling filed while the gate ran ... the full gate decides as
    # usual"); and what follows the abstention is now the resume below -- privacy and check, minutes -- not the
    # preflight and full gate c779 was cutting. Where nothing moved, c779 stops exactly as it does today.
    RS_SIG1=$(rh_py signature); vdmoved=
    for rsk in ledger ledger-pending scripts registries; do
      [ "$(rs_field "$rsk" "$RS_SIG1")" = "$(rs_field "$rsk" "$RS_SIG0")" ] || vdmoved="$vdmoved $rsk"
    done
    [ -z "$vd" ] || [ -z "$vdmoved" ] || ops_say "red-handler $LABEL: the targeted pass is NOT voided (hook c785) — an input the privacy matcher reads moved since this attempt began (changed:$vdmoved), so this pass is not the redactors' own edit and nothing else; the gate decides, and it is resumed rather than re-run"
    if [ -n "$vd" ] && [ -z "$vdmoved" ] && { [ "$FORCE" != 1 ] || [ "$attempt" != 1 ]; }; then
      { echo "kind=$KIND"; echo "step=$step"; echo "fp=$fp"; echo "sig=$sig"; echo "verdict=cheap-pass-not-a-verdict"; echo "at=$(date -u +%FT%TZ)"; } > "$RH_STATE"
      ops_say "red-handler $LABEL: the targeted re-check PASSED, and that pass is NOT the gate's verdict (hook c779) — $vd: every file this red named is a page the gate REGENERATES (build:data, refresh:links, chrome) before its own privacy step reads it, every item is a main-ledger row that is still a plain deny, and the only change this round was the redactors' edit to those pages. The full gate would rebuild them and repeat fingerprint ${fp:0:12}, at a preflight and a gate (about 1 h); cycles 866 and 867 each paid that four times and still needed a hand fix. STOPPED: the fix is where these pages are generated FROM (the row itself, an exact allow, or a set-aside). Items: $FPOUT; files: $TGT; cheap passes: $RH_PASSED. RED_HANDLER_FORCE=1 re-runs it if a ruling landed while the gate ran."
      exit 1
    fi
    [ -z "$vd" ] || ops_say "red-handler $LABEL: the targeted pass is not the gate's verdict (hook c779; $vd), but RED_HANDLER_FORCE=1 — preflight and the full gate once"
    # hook c785 (lane REDFAST1, 2026-11-18): THE RESUME. The gate that opened this attempt ran build:data,
    # refresh:links, chrome, stats and find-record:index, all five passed, and their output is the tree on disk;
    # only privacy failed, and check never ran. Where nothing has written to that tree since, re-running those five
    # can only reproduce the same bytes, so the gate is resumed at its privacy step instead
    # (GATE_RESUME_FROM=privacy, scripts/gate.sh): privacy and check run there for real and scripts/gate.sh alone
    # writes the stamp, over the whole tree the commit will carry. Cycle 871 paid 26+17 min and then 23+22 min for
    # exactly this, on a red whose fix was one ledger allow row.
    # THE SCOPE IS THE PRIVACY BAR: the red's own pages against every ledger term, plus every page under the scope
    # of any ledger row ADDED since the snapshot above (an allow's own scope is the re-check scope). An added
    # deny-like row, an unbounded or unresolvable scope, or a moved ledger-pending fragment all make the resumed
    # gate read the WHOLE tree. Every other file was read by the red gate's own privacy step on these same bytes
    # against this same ledger, minutes earlier.
    # IT DECLINES (and the handler takes exactly the path it takes today) when the red was not a full gate's, when
    # this round repaired anything at all, when the tree's stat fingerprint moved, when scripts/ or the registries
    # moved, or when a snapshot is missing. A resumed gate that comes back red falls through to that same path.
    rs_why=; rs_n=0; rs_whole=1; rs_scopewhy=; [ -n "${RS_SIG1:-}" ] || RS_SIG1=$(rh_py signature)
    # hook c785, FIXED (lane RESUMEFIX1, 2026-12-02): the privacy inputs NOW, by the SAME helper whose line the red
    # gate printed before its own privacy step. Helper against helper: one implementation, so the two sides of the
    # comparison cannot drift. rs_inmoved names which component differs (ledger, ledger-pending, scripts, registries)
    # and nothing of its content -- the helper prints md5 digests only.
    RS_SIG_NOW=$(python3 -I "$OPS_DIR/privacy-inputs-sig.py" 2>/dev/null) || RS_SIG_NOW=
    rs_inmoved=
    if [ -n "$RS_SIG_NOW" ] && [ -n "$RS_GATESIG" ]; then
      for kv in $RS_SIG_NOW; do
        case " $RS_GATESIG " in *" $kv "*) ;; *) rs_inmoved="$rs_inmoved ${kv%%=*}";; esac
      done
    fi
    # First put the generated pages back as the red gate built them (see the copy above). cp -p carries the original
    # timestamps back with the bytes, so a tree whose only edit was the redactors' is bit-for-bit what it was, and
    # the stat fingerprint below says so for the whole tree rather than for these pages alone. Nothing is put back
    # unless every one of them can be: a half-restored tree declines.
    rs_put=0
    if [ "$rs_saved" = 1 ]; then
      rs_put=1
      while IFS= read -r rsp; do
        [ -n "$rsp" ] || continue
        rsb="$RS_PAGES/$(printf '%s' "$rsp" | tr '/' '%')"
        if [ -f "$rsb" ] && [ -f "$MUSEUM_ROOT/$rsp" ]; then
          cmp -s "$rsb" "$MUSEUM_ROOT/$rsp" || cp -p "$rsb" "$MUSEUM_ROOT/$rsp" || rs_put=0
        else
          rs_put=0
        fi
      done < "$RS_GEN"
      [ "$rs_put" = 1 ] && ops_say "red-handler $LABEL: the $rs_ngen generated page(s) this red names are back as the gate built them (hook c785) — the redactors' edit to a generated page is undone by the next regen in any case, and the gate must decide on the bytes it will rebuild"
    fi
    if [ "$KIND" != gate ]; then rs_why="the red was a $KIND re-check, not a full gate's"
    elif [ "$changed" != 0 ] && [ "$rs_put" != 1 ]; then rs_why="this round changed $changed occurrence(s) on the tree and they are not the gate's own to rebuild"
    elif [ "${cf:-0}" != 0 ]; then rs_why="the standing count fixer re-set ${cf:-0} page(s)"
    elif [ "${sa:-0}" != 0 ]; then rs_why="the set-aside changed ${sa:-0} page(s)"
    elif [ "${wd:-0}" != 0 ]; then rs_why="the withdrawal took ${wd:-0} wave(s) out of the batch (JSET2)"
    elif [ -z "$RS_TREE0" ] || [ -z "$RS_SIG0" ]; then rs_why="this attempt's snapshot is missing"
    elif [ "$(rh_py treesig 2>/dev/null)" != "$RS_TREE0" ]; then rs_why="the museum tree moved since this attempt began"
    elif [ "$(rs_field scripts "$RS_SIG1")" != "$(rs_field scripts "$RS_SIG0")" ]; then rs_why="scripts/ moved under this attempt"
    elif [ "$(rs_field registries "$RS_SIG1")" != "$(rs_field registries "$RS_SIG0")" ]; then rs_why="the registries moved under this attempt"
    # hook c785, FIXED (lane RESUMEFIX1, 2026-12-02): THE RESUME RESTS ON THE RED GATE'S OWN PRIVACY READ, NOT ON A
    # SNAPSHOT TAKEN AFTER IT. The resumed gate's privacy step may read a scoped file list; that is the gate's verdict
    # only if every input the matcher reads is byte-for-byte what the red gate's privacy step read. So: the digest the
    # red gate printed must exist, a digest must be takeable now, and the two must be EQUAL WHOLE -- every input, every
    # byte, the ledger's scope column included. Any difference, and the resume is refused and the handler takes exactly
    # the path it takes today (the standing fix set, a fresh preflight, a full gate over the whole tree).
    elif [ -z "$RS_GATESIG" ]; then rs_why="the red gate's log carries no privacy-input digest to resume against (fail closed)"
    elif [ -z "$RS_SIG_NOW" ]; then rs_why="the privacy inputs' digest could not be taken now (fail closed)"
    elif [ "$RS_SIG_NOW" != "$RS_GATESIG" ]; then rs_why="a privacy input the matcher reads differs from what the red gate's privacy step read (changed:${rs_inmoved:- ?})"
    fi
    if [ -z "$rs_why" ]; then
      RS_LIST="$RH_DIR/$LABEL-$n.resume-files"; RS_SCOPES="$RH_DIR/$LABEL-$n.resume-scopes"
      if [ "$(rs_field ledger-pending "$RS_SIG1")" != "$(rs_field ledger-pending "$RS_SIG0")" ]; then
        rs_scopewhy="the ledger-pending fragments moved under this attempt"
      elif [ "$(rs_field ledger "$RS_SIG1")" = "$(rs_field ledger "$RS_SIG0")" ]; then
        rs_whole=0; rs_scopewhy="the ledger has not moved since the red"
      elif [ -z "$RS_ROWS0" ] || ! rh_py rowkeys "$RH_DIR/$LABEL-$n.rowkeys-now" > /dev/null 2>&1; then
        rs_scopewhy="the ledger moved and its rows could not be read"
      else
        rs_delta=$(rh_py rowdelta "$RS_ROWS0" "$RH_DIR/$LABEL-$n.rowkeys-now" "$RS_SCOPES" 2>/dev/null) || rs_delta=
        case "${rs_delta:-?}" in
          *added-deny=0*) rs_whole=0; rs_scopewhy="the ledger moved by allow row(s) alone ($rs_delta), so the re-check also reads every page under their scope" ;;
          "?") rs_scopewhy="the ledger moved and the delta could not be read" ;;
          *) rs_scopewhy="the ledger gained deny row(s) since the red ($rs_delta)" ;;
        esac
      fi
      if [ "$rs_whole" = 0 ] && [ "$tg" = 1 ]; then
        if rs_n=$(rh_py resumescope "$TGT" "$RS_SCOPES" "$RS_LIST" "${RED_HANDLER_RESUME_CAP:-20000}" 2>/dev/null) && [ -n "$rs_n" ]; then
          :
        else
          rs_whole=1; rs_n=0; rs_scopewhy="$rs_scopewhy; the scope could not be expanded to a bounded file list"
        fi
      else
        rs_whole=1
        [ "$tg" = 1 ] || rs_scopewhy="${rs_scopewhy:-the re-check that passed already read the whole tree}"
      fi
      if [ "$rs_whole" = 1 ]; then GATE_RESUME_PRIVACY_FILES=; else GATE_RESUME_PRIVACY_FILES="$RS_LIST"; fi
      GATE_RESUME_FROM=privacy
      # lane RESUMEFIX1, 2026-12-02: the digest this resume was decided on travels with it, and scripts/gate.sh
      # re-takes it at the privacy read itself: if a privacy input moved in the seconds between, that step reads
      # the whole tree instead of the list. Fail closed on both sides of the hand-over.
      GATE_RESUME_PRIVACY_SIG="$RS_SIG_NOW"
      export GATE_RESUME_FROM GATE_RESUME_PRIVACY_FILES GATE_RESUME_PRIVACY_SIG
      ops_say "red-handler $LABEL: RESUMING the gate at its privacy step (hook c785) — nothing has written to the tree since the gate that opened this attempt built it, so its build:data, refresh:links, chrome, stats and find-record:index results stand; the resumed gate re-runs privacy over $([ "$rs_whole" = 1 ] && echo "the WHOLE tree" || echo "$rs_n file(s): this red's own page(s) and every page a ledger row added since covers") and then check, and scripts/gate.sh alone stamps. Scope: $rs_scopewhy. Every input the privacy matcher reads is byte-identical to what that gate's own privacy step read (hook c785 fixed, lane RESUMEFIX1). No preflight, no regen."
      t1=$(date +%s)
      bash "$OPS_DIR/gate.sh" "$LABEL"; rgrc=$?
      unset GATE_RESUME_FROM GATE_RESUME_PRIVACY_FILES GATE_RESUME_PRIVACY_SIG
      if [ "$rgrc" = 0 ]; then
        { echo "kind=$KIND"; echo "step=$step"; echo "fp=$fp"; echo "sig=$sig"; echo "verdict=green-resumed"; echo "at=$(date -u +%FT%TZ)"; } > "$RH_STATE"
        ops_say "red-handler $LABEL: GREEN on attempt $attempt by RESUMING the gate at privacy ($(( $(date +%s) - t1 ))s, no preflight and no regen) — the stamp is scripts/gate.sh's own, written over the whole tree a commit will carry"
        exit 0
      fi
      ops_say "red-handler $LABEL: the RESUMED gate came back red (rc=$rgrc, $(( $(date +%s) - t1 ))s) — this attempt now takes exactly the path it takes today: the standing fix set, a fresh preflight and a full gate"
    else
      ops_say "red-handler $LABEL: NOT resuming the gate (hook c785: $rs_why) — the standing fix set, a fresh preflight and a full gate, as today"
    fi
    ops_say "red-handler $LABEL: privacy-only $LABEL-r$n passed ($(( $(date +%s) - t0 ))s$([ "$tg" = 1 ] && echo ", targeted")) — preflight and the full gate"
  fi

  # 4. the standing fix set, then a fresh preflight (which runs ORDER.txt again)
  bash "$OPS_DIR/preflight.sh" "$LABEL-r$n"
  prc=$?
  if [ "$prc" -ne 0 ]; then
    ops_say "red-handler $LABEL: preflight $LABEL-r$n did not come back clean (rc=$prc) — not gating"
    CUR="$SCRATCH_ROOT/preflight$LABEL-r$n.log"; KIND=preflight
    [ -f "$CUR" ] || { CUR="$RH_DIR/$LABEL-r$n.nolog"; echo "PREFLIGHT_RC=$prc" > "$CUR"; }
    attempt=$((attempt + 1)); continue
  fi

  # 5a. hook c771 (lane REDGATE1, 2026-11-18; card queue-first-machinery-1117, GAVELS: CYCLE LENGTH IS THE
  # CORE PROBLEM): A NON-PRIVACY RED GETS A CHEAP RE-CHECK TOO — but only where the last FULL gate has
  # already proved that the gate's own earlier steps do not clear it.
  #   THE COST. Over cycles 849-869 (seven days) the handler's loop ran 19 red gate runs, 29,411 s in all,
  #   and 16 retry preflights, 29,878 s of standing fixers: 16.5 h of the box a week. In 19,964 s of those
  #   red gate runs the gate was re-running steps that had already passed, to reach the step that failed.
  #   For the 15 privacy reds those earlier steps are load-bearing and must not be cut: hook c736 proved
  #   that refresh:links and chrome REGENERATE the very pages a privacy red names, so a privacy verdict
  #   read off a tree those steps did not just rebuild is not the gate's verdict. The 4 non-privacy reds
  #   (step `check`, cycles 858 and 860) are the gap: `check` is four READ-ONLY validators, and the handler
  #   pays a whole gate (1,287-2,314 s, of which `check` itself was 154-207 s) to learn their answer.
  #   THE CUT. After the fix set and a CLEAN preflight, re-run that one step alone on the tree the preflight
  #   left (the gate's own npm script, LC_ALL=C, from $MUSEUM_ROOT — exactly what the gate's step runs):
  #     * it PASSES  -> the full gate runs, unchanged. Only scripts/gate.sh ever stamps, so a commit is still
  #       guarded by a whole gate, privacy step included.
  #     * it FAILS with the SAME term-free fingerprint as the red that opened this attempt -> the previous
  #       FULL gate ran build:data, refresh:links, chrome, stats and find-record:index and then reported
  #       these same items, so its own earlier steps demonstrably do not clear this red: the gate is skipped
  #       for THIS attempt and the cheap log becomes the loop's red, exactly as c226's targeted privacy
  #       re-check already does. The attempt is spent and the stop rule above judges it next time round.
  #     * it FAILS with ANY other fingerprint (or cannot be fingerprinted) -> the full gate runs. A `check`
  #       red the gate's own regen WOULD clear (a stale chrome or stats the preflight does not re-stamp)
  #       falls here by construction, so no such red is ever answered off the cheap run.
  #   PRIVACY IS UNTOUCHED. The cheap re-check is never run for step=privacy (that step keeps c226's
  #   targeted path and its wait), the probed step list holds only read-only validator steps, the run writes
  #   nothing to the tree, and no privacy check is skipped, weakened or scoped down: every green still comes
  #   from a full gate that ran privacy over the whole tree.
  RH_CHEAP=
  case "$step" in check) RH_CHEAP=check;; esac
  if [ -n "$RH_CHEAP" ]; then
    QLOG="$SCRATCH_ROOT/$RH_CHEAP$LABEL-q$n.log"
    t0=$(date +%s)
    ops_say "red-handler $LABEL: CHEAP RE-CHECK $RH_CHEAP$LABEL-q$n — the read-only $RH_CHEAP step alone on the tree the clean preflight left (no gate; the gate alone stamps)"
    ( cd "$MUSEUM_ROOT" && LC_ALL=C npm run "$RH_CHEAP" ) > "$QLOG" 2>&1
    qrc=$?
    ops_rc_line CHEAP "$qrc" "$QLOG"
    if [ "$qrc" -ne 0 ]; then
      QFP="$RH_DIR/$LABEL-$n.cheap.fp"
      IFS=$'\t' read -r qfp qstep qitems < <(rh_py fingerprint "$QLOG" "$QFP" "$RH_CHEAP")
      if [ -n "$qfp" ] && [ "$qfp" = "$fp" ]; then
        ops_say "red-handler $LABEL: cheap $RH_CHEAP re-check still red after $(( $(date +%s) - t0 ))s with the SAME fingerprint (${fp:0:12}, $qitems item(s)) as the full gate that opened this attempt — that gate ran build:data, refresh:links, chrome, stats and find-record:index before it reported these items, so its own earlier steps do not clear them: NOT gating this attempt (items: $QFP)"
        CUR="$QLOG"; KIND="$RH_CHEAP"; attempt=$((attempt + 1)); continue
      fi
      ops_say "red-handler $LABEL: cheap $RH_CHEAP re-check red after $(( $(date +%s) - t0 ))s but with a DIFFERENT fingerprint (${qfp:0:12} vs ${fp:0:12}) — the gate's own earlier steps may clear it, so the FULL gate runs"
    else
      ops_say "red-handler $LABEL: cheap $RH_CHEAP re-check passed ($(( $(date +%s) - t0 ))s) — the full gate now, as always"
    fi
  fi

  # 5. gate again
  bash "$OPS_DIR/gate.sh" "$LABEL" && { echo "verdict=green" >> "$RH_STATE"; ops_say "red-handler $LABEL: GREEN on attempt $attempt"; exit 0; }
  CUR="$GATELOG"; KIND=gate
  attempt=$((attempt + 1))
done

ops_say "red-handler $LABEL: GAVE UP after $MAX attempt(s) — hand fix required. Logs: $SCRATCH_ROOT/gate$LABEL-run*.log"
exit 1
