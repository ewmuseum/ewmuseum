"""gate_detect: is a process matching a `pgrep -f` pattern working on THE LIVE MUSEUM?

Every fixer and applier refuses or skips while a gate or build runs. Until 2026-10-01 each did that with a bare
`pgrep -f <pattern>`, which also matched a lane rebuilding a SCRATCH copy (`cd <scratch-museum>; node
scripts/cross-reference.mjs`). During window 230 one such scratch run made the live window skip apply-shard-paths 551
times and refuse apply-corrections twice and fix-content-notice once.

Here a matching process counts only when it works on the caller's museum root (the live tree for the window's fixers):
  * its cwd (/proc/<pid>/cwd) resolves to the root or a directory inside it, OR
  * any argv element names the root or a path inside it.
If /proc can't be read for a matching pid (it exited mid-check, or belongs to another user), it COUNTS: fail safe.
The calling process itself never counts, AND NEITHER DOES ANY ANCESTOR OF IT (2026-11-17, lane
GATESELF1). A busy check is asking "is anyone ELSE working on this tree?", and the process that RAN the caller is not
someone else: it is waiting on the caller to finish. after-window-job.sh runs every between-cycles hook, so the job
itself matched each hook's own `after-window-job[.]sh` busy pattern and ten pending hooks refused rc 4 at every window,
for ever (lane HOOKCHAIN1, 2026-11-17: the mechanism behind "roughly half refuse every window"); the same shape hits
any fixer or applier a cycle script, a land-check projection or a queue runner executes. So live_pids() skips this
process and every pid up its /proc parent chain to 1. Only the PARENT CHAIN is skipped: a sibling started by the same
session, shell or job -- a lane's land-check, another window's gate -- is not an ancestor and counts exactly as before,
which is what a busy check exists to catch. A pid whose /proc the walk cannot read ends the walk, so an unreadable
parent is COUNTED, fail safe. Pass skip_ancestors=False (Python), --count-ancestors (shell) or
GATE_DETECT_ANCESTORS=count (env) for the pre-2026-11-17 behaviour.

A process that does not share our FILESYSTEM VIEW never counts, whatever its cwd or argv say (hook c347, 2026-10-14;
gate 481 red twice). A lane's scratch museum (the workshop's tools/scratch-museum.sh) runs the whole tree as an overlay in
its own mount namespace, where the live museum is re-mounted read-only: nothing it runs can write the live tree, and
the paths its /proc entries print (the sandbox's own museum, or the live path it reads read-only) are not the paths we
mean. So a pid whose /proc/<pid>/ns/mnt or /proc/<pid>/root we can READ and that differs from our own is skipped
before its cwd and argv are looked at. Only a difference we can prove excludes a pid: an unreadable ns/mnt or root
falls through to the rules above, so a process in OUR namespace that /proc will not talk about still counts, fail safe.

A SHELL RUNNING A `-c` STRING counts by its cwd only, never by the words of that string (hook c380, 2026-10-16; window
525's fix-content-notice refused). pgrep -f matches the string as text, and a string is not work: a lane's foreground
wait (`until ! pgrep -f '[h]eavy-run.sh R017 '; do sleep 20; done; grep 'refresh:links\|registry-validate' <its log>;
git -C <the live museum> rev-parse HEAD`) both matched the busy pattern and named the live root, so for five minutes it
read as a gate on the live museum while it only waited on a sandbox and read a log. Anything such a shell really runs
on the museum is either its own process (node, bash scripts/gate.sh, a fixer: judged by its own cwd and argv above) or a
builtin `cd` into the museum, which shows in the shell's own cwd -- so npm's `sh -c "node scripts/validate.mjs && node
scripts/registry-validate.mjs"` (cwd = the museum) and a hand `bash -c "cd <museum> && ..."` still count. A shell is
recognised only by argv[0]'s basename (bash, sh, dash, zsh, ksh, mksh) with `-c` among its LEADING option words; any
other shape (an option taking a value before -c, exec -a renames, a script file) keeps the cwd-or-argv rule.

AND A `-c` SHELL COUNTS ONLY BY ITS DESCENDANTS, never by its cwd either (2026-11-17, lane GATEARGV1; hook c664
refused 23 times at window 868 on "something matching queue-hook[.]sh (pid 15684)"). Pid 15684 was an IDLE
`/bin/bash -c` wrapper -- a Claude Code Bash tool shell -- whose -c string merely NAMED queue-hook.sh in a comment:
its only child was a different, waiting script and no queue-hook.sh was running anywhere. c380 stopped such a string
being read as work by its words, but the wrapper still counted whenever its cwd sat inside the root, which a wrapper
started in the museum or the workshop always does. So a `-c` shell now counts only when one of its DESCENDANTS matches
the pattern on its OWN argv -- the program it runs (argv[0]) or the script an interpreter was handed (the first
non-option word after python3/node/bash/perl/ruby/php) -- and then the DESCENDANT's pid is what is reported, because
the descendant is the work. An idle wrapper whose text names a pattern is therefore not busy, while cron's
`/bin/sh -c '... cc-year-leg.sh DAY'`, npm's `sh -c "node scripts/validate.mjs"` and a hand
`bash -c "cd <museum> && node scripts/cross-reference.mjs"` still are, by their child. A descendant is judged by every
rule above in turn (the c347 view rule, the cwd-or-argv rule, an unreadable /proc counts, fail safe), and a `-c` string
inside a descendant is again only text. A pattern Python's `re` cannot compile falls back to c380's cwd rule, fail
safe. Every match that is not a `-c` shell is unchanged.

Python:  from gate_detect import live_running;  live_running(PATTERN, ROOT) -> bool
Shell:   python3 -I scripts/fixers/gate_detect.py [--root ROOT] [--list] [--count-ancestors] PATTERN
         exit 0 = a live match, 1 = none, 2 = usage or pgrep error (callers treat anything but 1 as "running").
ROOT defaults to $MUSEUM_ROOT, else the museum this file sits in (scripts/fixers -> two levels up).
"""
import os
import re
import subprocess
import sys


def default_root():
    return os.environ.get("MUSEUM_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _roots(root):
    root = (root or default_root()).rstrip("/") or "/"
    return {os.path.abspath(root), os.path.realpath(root)}


def _inside(path, roots):
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


def _names_root(arg, roots):
    # the root as a whole path component: ".../museum" or ".../museum/..." but never ".../museum-scratch"
    return any(re.search(re.escape(r.rstrip("/")) + r"(?![A-Za-z0-9._~+-])", arg) for r in roots)


def _view(pid):
    """(mount namespace, filesystem root) of `pid` as this process can read them; None where it cannot."""
    view = []
    for name in ("ns/mnt", "root"):
        try:
            view.append(os.readlink("/proc/%s/%s" % (pid, name)))
        except OSError:
            view.append(None)
    return tuple(view)


def _other_view(mine, theirs):
    # True only when /proc PROVED a different filesystem view (another mount namespace, or another root): an
    # unreadable value on either side proves nothing and falls through to the cwd/argv rules, fail safe.
    return any(m and t and m != t for m, t in zip(mine, theirs))


_ANC_MAX = 256   # a /proc parent chain is a few links deep; the cap only bounds a cycle or a /proc oddity


def _ppid(pid):
    """The parent pid of `pid` from /proc/<pid>/stat, or None where /proc will not say.

    comm (field 2) is parenthesised and may itself hold spaces and ')', so the fields are read after the LAST ')':
    state, then ppid. None (an exited pid, another user's process, a /proc shape we do not recognise) ends the walk.
    """
    try:
        with open("/proc/%s/stat" % pid, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    cut = data.rfind(b")")
    if cut < 0:
        return None
    rest = data[cut + 1:].split()
    if len(rest) < 2 or not rest[1].isdigit():
        return None
    return int(rest[1])


def own_ancestors(pid=None):
    """This process (or `pid`) and every ancestor of it up to 1: the chain that RAN us, never other work."""
    out = set()
    p = os.getpid() if pid is None else int(pid)
    for _ in range(_ANC_MAX):
        if p < 1 or p in out:
            break
        out.add(p)
        if p == 1:
            break
        q = _ppid(p)
        if q is None:
            break   # /proc will not say: the walk stops here, so anything above this pid still COUNTS
        p = q
    return out


def _skip_ancestors_default():
    return os.environ.get("GATE_DETECT_ANCESTORS", "").strip().lower() not in ("count", "1", "yes", "on")


_SHELLS = frozenset(("bash", "sh", "dash", "zsh", "ksh", "mksh"))


def _shell_c(argv):
    """True when argv is a shell running a -c string (hook c380): `bash -c STR`, `/bin/sh -ec STR`, `-bash -lc STR`.
    Only leading single-dash option words are read; the first other word ends the scan, so an unrecognised shape is
    never a shell here and keeps the stricter cwd-or-argv rule (fail safe)."""
    if not argv or os.path.basename(argv[0]).lstrip("-") not in _SHELLS:
        return False
    for a in argv[1:]:
        if len(a) < 2 or a[0] != "-" or a.startswith("--"):
            return False
        if "c" in a[1:]:
            return True
    return False


# an interpreter is given its script as its first non-option word: `bash x.sh`, `python3 -B -I x.py`, `node x.mjs`
_INTERPRETERS = frozenset(("bash", "sh", "dash", "zsh", "ksh", "mksh", "python", "python2", "python3",
                           "node", "nodejs", "perl", "ruby", "php"))
_DESC_MAX = 4096   # a wrapper's process subtree is tiny; the cap only bounds a /proc oddity


def _children():
    """{ppid: [pid, ...]} over every /proc entry this process can read; a pid /proc will not talk about is absent."""
    kids = {}
    try:
        names = os.listdir("/proc")
    except OSError:
        return kids
    for name in names:
        if not name.isdigit():
            continue
        q = _ppid(name)
        if q is None:
            continue
        kids.setdefault(q, []).append(int(name))
    return kids


def _descendants(pid, kids):
    """Every descendant of `pid`, breadth first. Bounded, and a /proc cycle cannot loop it."""
    seen, out, queue = {pid}, [], list(kids.get(pid, ()))
    while queue and len(out) < _DESC_MAX:
        p = queue.pop(0)
        if p in seen:
            continue
        seen.add(p)
        out.append(p)
        queue.extend(kids.get(p, ()))
    return out


def _own_argv_match(argv, rx):
    """True when `rx` matches the work this process ITSELF runs: argv[0], or the script an interpreter was handed
    (its first non-option word). A `-c` shell never matches here -- its string is text, not work (hook c380) -- and
    nor does an inline-code option's argument (`perl -e ...`, `node -e ...`), for the same reason."""
    if not argv or _shell_c(argv):
        return False
    if rx.search(argv[0]):
        return True
    if os.path.basename(argv[0]).lstrip("-") not in _INTERPRETERS:
        return False
    for a in argv[1:]:
        if a.startswith("--"):
            continue
        if a.startswith("-") and len(a) > 1:
            if "e" in a[1:] or "c" in a[1:]:
                return False   # what follows is code to run, not a path: never read it as work
            continue
        return bool(rx.search(a))
    return False


def _proc(pid, roots):
    """(is this pid's cwd inside `roots`, its argv) -- or None where /proc will not say (the caller counts it)."""
    try:
        cwd = os.readlink("/proc/%d/cwd" % pid)
        with open("/proc/%d/cmdline" % pid, "rb") as fh:
            argv = [a.decode("utf-8", "replace") for a in fh.read().split(b"\0") if a]
    except OSError:
        return None
    if cwd.endswith(" (deleted)"):
        cwd = cwd[: -len(" (deleted)")]
    return (_inside(cwd, roots) or _inside(os.path.realpath(cwd), roots), argv)


def live_pids(pattern, root=None, skip_ancestors=None):
    """The pids matching `pattern` (pgrep -f) that work on `root`. Raises FileNotFoundError if pgrep is missing.

    skip_ancestors: None reads GATE_DETECT_ANCESTORS (default: skip this process's whole parent chain; the 2026-11-17 ancestor rule);
    False counts every pid but this one, as before 2026-11-17.
    """
    roots = _roots(root)
    out = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True)
    if out.returncode not in (0, 1):
        raise RuntimeError("pgrep failed (rc %d): %s" % (out.returncode, out.stderr.strip()))
    if skip_ancestors is None:
        skip_ancestors = _skip_ancestors_default()
    mine = own_ancestors() if skip_ancestors else {os.getpid()}
    my_view = _view("self")
    try:
        rx = re.compile(pattern)
    except re.error:
        rx = None   # a pgrep pattern Python cannot compile: a -c shell keeps c380's cwd rule, fail safe
    kids = None
    live = []

    def add(pid):
        if pid not in live:
            live.append(pid)

    for tok in out.stdout.split():
        if not tok.isdigit() or int(tok) in mine:
            continue   # ourselves, or the job that runs us (the 2026-11-17 ancestor rule): never other work
        pid = int(tok)
        if _other_view(my_view, _view(pid)):
            continue  # a scratch-museum sandbox (or any other mount namespace / root): its paths are not ours
        info = _proc(pid, roots)
        if info is None:
            add(pid)  # unreadable (a race, or another user's process): count it, fail safe
            continue
        in_root, argv = info
        if _shell_c(argv):
            # hook c380: never by the words of the -c string. Lane GATEARGV1: never by the wrapper's cwd either --
            # only a DESCENDANT doing the matching work counts, and it is the descendant that is reported.
            if rx is None:
                if in_root:
                    add(pid)
                continue
            if kids is None:
                kids = _children()
            for kid in _descendants(pid, kids):
                if kid in mine or _other_view(my_view, _view(kid)):
                    continue
                kinfo = _proc(kid, roots)
                if kinfo is None:
                    add(kid)   # a descendant /proc will not talk about: count it, fail safe
                    continue
                k_in_root, kargv = kinfo
                if _own_argv_match(kargv, rx) and (k_in_root or any(_names_root(a, roots) for a in kargv)):
                    add(kid)
        elif in_root or any(_names_root(a, roots) for a in argv):
            add(pid)
    return live


def live_running(pattern, root=None, skip_ancestors=None):
    return bool(live_pids(pattern, root, skip_ancestors))


def _main(argv):
    root, show, skip_anc, pats = None, False, None, []
    it = iter(argv)
    for a in it:
        if a == "--root":
            root = next(it, None)
            if not root:
                print("gate_detect: --root needs a path", file=sys.stderr)
                return 2
        elif a == "--list":
            show = True
        elif a == "--count-ancestors":
            skip_anc = False
        else:
            pats.append(a)
    if len(pats) != 1:
        print("usage: gate_detect.py [--root ROOT] [--list] [--count-ancestors] PATTERN", file=sys.stderr)
        return 2
    try:
        pids = live_pids(pats[0], root, skip_anc)
    except Exception as e:  # pgrep missing or failing: the caller treats rc 2 as "running"
        print("gate_detect: %s" % e, file=sys.stderr)
        return 2
    if show and pids:
        print(" ".join(str(p) for p in pids))
    return 0 if pids else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
