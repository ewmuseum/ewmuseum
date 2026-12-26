#!/usr/bin/env python3
"""Move an UNTRACKED, UNALLOWLISTED top-level path out of the museum tree, so the deploy-allowlist check cannot stop
a cycle on drift a fixer can clear itself (hook c738, lane CYCLEROOT1, 2026-11-17; standing, scripts/fixers/ORDER.txt).

WHY. Cycle 868's preflight went red at 2026-11-17T15:12:58Z on
    (preflight868) ✗ deploy allowlist: top-level path "--noop" (e.g. --noop/FbGDoZFMcycJ.own.txt) is not in
    scripts/deploy-allowlist.mjs; the gate (validate.mjs) would red on it
A lane had run its pull script with "--noop" as the output root from inside the museum tree at 01:13 and the flag
became a directory name (WORKSHOP_ROOT/desk/JOURNAL.md, 2026-11-17 07:47 PST: 13 files, untracked, never committed, no R2
log mentions it). The cycle stopped and waited 1 h 23 m for someone to move the directory by hand. The check was
right and the stop was right; what was missing was the other half of the pair -- a standing fixer for the one
remedy the stop always has. There was none: `ls scripts/fixers | grep -E 'allowlist|stray|toplevel|deploy'` was
empty. This is that half.

WHAT IT REMOVES. The hand step (someone noticing, deciding, and typing a move), and with it the cycle stop it
caused: a stray top-level path is now moved aside by the preflight that would otherwise red on it, in the same pass,
and named in a GAP line so the drift is still reported. It adds no new check: scripts/deploy-allowlist.mjs stays the
one list, read here, never copied; validate.mjs and r2-sync.mjs still judge independently, unchanged.

WHAT IT WILL NOT DO, ever:
  * it never touches a TRACKED path. If any path under the offending segment is in git's index, nothing is moved and
    the GAP line says so: a tracked file at the top level is a commit someone made, which is a decision, not drift.
  * it never touches an ALLOWLISTED segment, and it never edits the allowlist.
  * it never deletes anything. os.rename only -- one move, no copy, no unlink, no shutil fallback. If the rename
    cannot be done (a different filesystem, a permission), nothing is moved and the GAP line says why.
  * it never moves .claude/ (invariant 13; git's own listing already excludes it here, as validate.mjs and
    privacy-check.mjs do), and it refuses outright if the destination would be inside the museum tree.
  * it moves nothing at all if more than STRAY_MAX (8) segments offend: that many at once is a wrong cwd or a bad
    unpack, not drift, and a fixer must not sweep a tree it does not understand. Every one is still named in a GAP.

Usage: fix-stray-toplevel.py [--dry]   (no arguments in the standing pass; stdout goes to the preflight log)
Idempotent: with nothing stray it prints nothing and exits 0.
"""
import os
import re
import subprocess
import sys
import time

DRY = "--dry" in sys.argv
STRAY_MAX = 8
M = os.environ.get("MUSEUM_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
M = os.path.realpath(M)
W = os.environ.get("WORKSHOP_ROOT") or os.path.join(os.path.dirname(M), "archive")
SCRATCH = os.environ.get("SCRATCH_ROOT") or os.path.join(W, "ops-scratch")


def gap(msg):
    print("GAP: stray top-level path: %s" % msg)


def allowlist():
    """The ONE list, read out of scripts/deploy-allowlist.mjs itself: the two Set literals' quoted members. No second
    copy of the list lives here, and an unparseable module means this fixer does nothing at all."""
    p = os.path.join(M, "scripts", "deploy-allowlist.mjs")
    try:
        t = open(p, encoding="utf-8").read()
    except OSError as e:
        return None, None, "scripts/deploy-allowlist.mjs is unreadable (%s)" % e.__class__.__name__
    out = {}
    for name in ("ALLOWED_DIRS", "ALLOWED_ROOT_FILES"):
        m = re.search(r"\b%s\s*=\s*new Set\(\s*\[(.*?)\]\s*\)" % name, t, re.S)
        if not m:
            return None, None, "scripts/deploy-allowlist.mjs no longer declares %s as `new Set([...])`" % name
        members = set(re.findall(r"""["']([^"'\n]+)["']""", m.group(1)))
        if not members:
            return None, None, "scripts/deploy-allowlist.mjs declares %s with no members" % name
        out[name] = members
    return out["ALLOWED_DIRS"], out["ALLOWED_ROOT_FILES"], None


def git(args):
    r = subprocess.run(["git", "-C", M] + args, capture_output=True)
    if r.returncode != 0:
        return None
    return [x for x in r.stdout.decode("utf-8", "replace").split("\0") if x]


def main():
    dirs, files, why = allowlist()
    if why:
        gap("%s, so nothing was examined and nothing moved" % why)
        return 0
    listed = git(["ls-files", "-co", "--exclude-standard", "-z"])
    tracked = git(["ls-files", "-c", "-z"])
    if listed is None or tracked is None:
        gap("git could not list the museum tree, so nothing was examined and nothing moved")
        return 0
    tracked_segs = set(p.split("/")[0] for p in tracked)
    offending = {}
    for rel in listed:
        if rel.startswith(".claude/") or rel == ".claude":
            continue
        parts = rel.split("/")
        seg, is_dir = parts[0], len(parts) > 1
        if seg in (dirs if is_dir else files):
            continue
        offending.setdefault(seg, {"example": rel, "n": 0, "dir": is_dir})
        offending[seg]["n"] += 1
    if not offending:
        return 0
    dest_root = os.path.realpath(os.path.join(SCRATCH, "stray-toplevel"))
    if dest_root == M or dest_root.startswith(M + os.sep):
        for seg in sorted(offending):
            gap('"%s" (e.g. %s) is untracked drift, but the destination %s is inside the museum tree, so nothing moved'
                % (seg, offending[seg]["example"], dest_root))
        return 0
    if len(offending) > STRAY_MAX:
        for seg in sorted(offending):
            gap('"%s" (e.g. %s)' % (seg, offending[seg]["example"]))
        gap("%d segments at once is more than STRAY_MAX (%d) -- a wrong working directory or a bad unpack, not drift; "
            "NOTHING was moved, by hand from here" % (len(offending), STRAY_MAX))
        return 0
    stamp = time.strftime("%Y%m%d-%H%M%S")
    moved = 0
    for seg in sorted(offending):
        o = offending[seg]
        if seg in tracked_segs:
            gap('"%s" (e.g. %s) is TRACKED in git, so it was not moved: a tracked top-level path is a commit someone '
                "made, not drift -- add a reviewed entry to scripts/deploy-allowlist.mjs or remove it in a wave"
                % (seg, o["example"]))
            continue
        src = os.path.join(M, seg)
        if not os.path.lexists(src):
            continue
        box = os.path.join(dest_root, stamp)
        dst = os.path.join(box, seg)
        if DRY:
            gap('"%s" (%d untracked file(s), e.g. %s) WOULD move to %s (--dry)' % (seg, o["n"], o["example"], dst))
            continue
        try:
            os.makedirs(box, exist_ok=True)
            k = 1
            while os.path.lexists(dst):
                dst = os.path.join(box, "%s.%d" % (seg, k)); k += 1
            os.rename(src, dst)
        except OSError as e:
            gap('"%s" (e.g. %s) could not be moved aside (%s: %s); nothing was removed'
                % (seg, o["example"], e.__class__.__name__, getattr(e, "strerror", "")))
            continue
        moved += 1
        gap('"%s" (%d untracked file(s), e.g. %s) was not in scripts/deploy-allowlist.mjs and is MOVED OUT of the '
            "museum tree to %s -- the cycle no longer stops on it; read it there and either add a reviewed allowlist "
            "entry or leave it in the workshop" % (seg, o["n"], o["example"], dst))
    return 0


if __name__ == "__main__":
    sys.exit(main())
