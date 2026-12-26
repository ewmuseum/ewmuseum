#!/usr/bin/env python3
# PRIVACY-INPUT DIGEST -- hook c785's resume, fixed (lane RESUMEFIX1, re-staged by RESUMEFIX2 2026-12-02
# against the LIVE scripts/privacy-check.mjs 9a04923c16b9841ed9529de9c7b69708).
#
#     python3 -I scripts/ops/privacy-inputs-sig.py
#     -> one line:
#        "ledger=<16hex> ledger-pending=<16hex> scripts=<16hex> registries=<16hex> git=<16hex> env=<16hex>"
#
# WHY IT EXISTS. scripts/gate.sh prints this line into its own log immediately before its privacy step
# runs, and scripts/ops/red-handler.sh re-takes it before it may resume that gate at privacy: the
# resumed gate's privacy step reads a SCOPED file list, so it is only the gate's own verdict if every
# input the privacy matcher reads is byte-for-byte what THAT gate's privacy step read. Before this file
# the handler compared the ledger against a snapshot taken at the ATTEMPT's start -- after the red gate
# had already exited -- by row keys that did not include the scope column, so two changes passed the
# resume and failed the full check (RHPARSEV1, 2026-12-02: D1 a scope column edited in place; D2 rows
# appended between the gate's privacy read and that snapshot).
#
# WHAT IT DIGESTS. Every input scripts/privacy-check.mjs 9a04923c reads, read out of that file itself
# (lane RESUMEFIX2; RESUMEFIX1's list was read on 42624055 and missed the last three components):
#   ledger          the redaction ledger, whole, every column, the scope column included (findLedger,
#                   loadRows: PRIVACY_LEDGER, else WORKSHOP_ROOT/privacy/redaction-ledger.tsv)
#   ledger-pending  the whole directory: this branch's fragment (findFragment) and, for hook c534,
#                   every *.tsv in it
#   scripts         MUSEUM/scripts whole (privacy-check.mjs and ooc-structures.mjs themselves, so every
#                   allow list, PF_EXCLUDE, C463_EXCLUDE, C534_* pin and every regex moves the digest),
#                   plus ops/config.env and package.json (the paths and the npm script it runs under)
#   registries      data/memorials.json and data/documents.json (the memorial exemption and the
#                   doc_class register) AND data/venues.json and data/places.json (hook c479's
#                   public-venue address exemption, privacy-check.mjs lines 4430-4437) -- the two
#                   RESUMEV1 named as missing -- AND data/characters.json, units.json, titles.json,
#                   promotions.json, external-figures.json and aliases.json (lane PUBNAME3, reader
#                   PUBNAMEV2's S1): the publish-shape rules K and M read all nine of those files
#                   plus the alias table in pfLoadNames, and a name that enters or leaves the
#                   register turns a rule-K fire on and off, so the register must move this line
#   git             HEAD (its bytes AND the commit it resolves to) and the INDEX BY CONTENT -- the mode,
#                   blob sha, stage and path of every entry (git ls-files -s) and every index tag
#                   (git ls-files -v) -- plus .git/info/exclude and the root .gitignore. privacy-check
#                   reads git for its whole file list (ls-files -co --exclude-standard), the
#                   publish-shape change set (diff --name-only HEAD, ls-files -o), the F1/F3 index
#                   tests (ls-files -v, ls-files -s), the branch that names the pending fragment
#                   (rev-parse --abbrev-ref HEAD) and rule J's standing test (git show HEAD:<file>).
#                   THE INDEX IS DIGESTED BY CONTENT, NOT BY ITS FILE BYTES, on purpose: git refreshes
#                   the index's stat cache as a side effect of its own read-only commands, so the raw
#                   .git/index bytes can move while nothing an input means has changed -- that would
#                   refuse every clean resume. Mode, sha, stage, path and tag are everything
#                   privacy-check reads out of it.
#   env            every environment variable privacy-check.mjs reads (PRIVACY_WORKERS,
#                   PRIVACY_BIG_SLOTS, PRIVACY_WORKER_HEAP_MB, PRIVACY_LEDGER, PRIVACY_DECODED,
#                   PRIVACY_CONTACT_SHAPE, PRIVACY_CONTACT_CENSUS, PRIVACY_MODE, WORKSHOP_ROOT,
#                   SCRATCH_ROOT) and MUSEUM_ROOT, plus ANY other PRIVACY_* variable in the
#                   environment, so a kill switch nobody has thought of yet still moves the digest.
#                   NAMES AND HASHED VALUES ONLY: a name is printed nowhere and a value never.
# NOT DIGESTED, with its reason: the hook c752 scan manifest ($SCRATCH_ROOT/privacy-scan-manifest.json).
#   It is not read at all on a targeted re-check (--only-files), and on a whole-tree run it can only
#   carry a file forward when that file's own sha1 matches the manifest's, and a changed ledger form,
#   allow row, script or registry forces ONE FULL RUN -- so it cannot hide any input this line covers.
#   The pages themselves are not digested either: they are the red-handler's own treesig (and the
#   residual that treesig is taken at the attempt's start, not at the gate's privacy read, is RESUMEV1's
#   (c), untouched here).
#
# FAIL CLOSED -- prints nothing and exits 3 on ANY of:
#   the ledger is missing; a file or directory exists but cannot be read or listed (an unreadable
#   directory is NEVER digested as empty: that was RESUMEV1's residual (e), F5/F6b); a git read fails or
#   there is no git dir. The gate logs that as UNREAD and the handler then does not resume.
# It prints md5 digests and nothing else -- no path, no row, no term, no variable name, no value
# (PRINT-GUARD revision C).
import hashlib
import os
import subprocess
import sys

ENV_READ = (
    # scripts/privacy-check.mjs 9a04923c, by line: 108, 121, 130, 391, 395, 1492, 1594, 1595, 5371, 5379
    "PRIVACY_WORKERS", "PRIVACY_BIG_SLOTS", "PRIVACY_WORKER_HEAP_MB", "PRIVACY_LEDGER",
    "PRIVACY_DECODED", "PRIVACY_CONTACT_SHAPE", "PRIVACY_CONTACT_CENSUS", "PRIVACY_MODE",
    "WORKSHOP_ROOT", "SCRATCH_ROOT",
    # not read by privacy-check.mjs, but it decides WHICH tree the two sides of the comparison digest
    "MUSEUM_ROOT",
)


class Unreadable(Exception):
    pass


def museum_root():
    env = os.environ.get("MUSEUM_ROOT")
    if env:
        return env
    # this file is MUSEUM/scripts/ops/privacy-inputs-sig.py
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def workshop_root(museum):
    env = os.environ.get("WORKSHOP_ROOT")
    if env:
        return env
    return os.path.join(os.path.dirname(os.path.abspath(museum)), "archive")


def _walk_err(err):
    # os.walk's default is to SWALLOW an unreadable directory and yield nothing for it, which digests
    # as empty with rc 0 (RESUMEV1's residual e). Here it is a hard failure instead.
    raise Unreadable(getattr(err, "filename", "") and "")


def tree(*roots):
    fs = []
    for r in roots:
        if os.path.islink(r) or os.path.isfile(r):
            fs.append(r)
        elif os.path.isdir(r):
            for d, dn, fn in os.walk(r, onerror=_walk_err):
                if not os.access(d, os.R_OK | os.X_OK):
                    raise Unreadable()
                dn[:] = sorted(x for x in dn if x != "__pycache__")
                fs += [os.path.join(d, f) for f in sorted(fn) if not f.endswith(".pyc")]
        elif os.path.exists(r):
            # it is there but is neither a file nor a listable directory
            raise Unreadable()
        # a root that simply does not exist contributes nothing, exactly as the matcher reads nothing
    h = hashlib.md5()
    for f in sorted(fs):
        h.update(f.encode() + b"\0")
        with open(f, "rb") as fh:
            h.update(hashlib.md5(fh.read()).digest())
    return h.hexdigest()[:16]


def git_dir(museum):
    p = os.path.join(museum, ".git")
    if os.path.isdir(p):
        return p
    if os.path.isfile(p):                      # a worktree: "gitdir: <path>"
        with open(p, "rb") as fh:
            line = fh.read().decode("utf-8", "replace").strip()
        if not line.startswith("gitdir:"):
            raise Unreadable()
        d = line.split(":", 1)[1].strip()
        if not os.path.isabs(d):
            d = os.path.join(museum, d)
        if not os.path.isdir(d):
            raise Unreadable()
        return d
    raise Unreadable()


def git_out(museum, args):
    try:
        r = subprocess.run(["git", "-C", museum] + args, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        raise Unreadable()
    if r.returncode != 0:
        raise Unreadable()
    return r.stdout


def git_sig(museum):
    gd = git_dir(museum)
    h = hashlib.md5()
    # HEAD's own bytes (the branch name findFragment reads, or a detached sha) and the commit it names
    h.update(b"HEAD\0" + tree(os.path.join(gd, "HEAD")).encode() + b"\0")
    h.update(b"commit\0" + hashlib.md5(git_out(museum, ["rev-parse", "HEAD"])).hexdigest().encode() + b"\0")
    # the INDEX by content: every entry's mode, blob sha, stage and path, and every index tag
    h.update(b"index-s\0" + hashlib.md5(git_out(museum, ["ls-files", "-s", "-z"])).hexdigest().encode() + b"\0")
    h.update(b"index-v\0" + hashlib.md5(git_out(museum, ["ls-files", "-v", "-z"])).hexdigest().encode() + b"\0")
    # the ignore rules --exclude-standard applies to the file list
    h.update(b"excl\0" + tree(os.path.join(gd, "info", "exclude"),
                              os.path.join(museum, ".gitignore")).encode() + b"\0")
    return h.hexdigest()[:16]


def env_sig():
    names = sorted(set(ENV_READ) | set(k for k in os.environ if k.startswith("PRIVACY_")))
    h = hashlib.md5()
    for n in names:
        v = os.environ.get(n)
        h.update(hashlib.md5(n.encode()).digest())
        h.update(b"\0unset\0" if v is None
                 else b"\0set\0" + hashlib.md5(v.encode("utf-8", "replace")).digest())
    return h.hexdigest()[:16]


def main():
    M = museum_root()
    W = workshop_root(M)
    ledger = os.environ.get("PRIVACY_LEDGER") or os.path.join(W, "privacy", "redaction-ledger.tsv")
    if not os.path.isfile(ledger):
        return 3
    comps = [("ledger", tree(ledger)),
             ("ledger-pending", tree(os.path.join(os.path.dirname(ledger), "ledger-pending"))),
             ("scripts", tree(os.path.join(M, "scripts"),
                              os.path.join(M, "ops", "config.env"),
                              os.path.join(M, "package.json"))),
             ("registries", tree(os.path.join(M, "data", "memorials.json"),
                                 os.path.join(M, "data", "documents.json"),
                                 os.path.join(M, "data", "venues.json"),
                                 os.path.join(M, "data", "places.json"),
                                 # lane PUBNAME3 (reader PUBNAMEV2's S1): the five registers and the
                                 # alias table rules K and M join on (pfLoadNames)
                                 os.path.join(M, "data", "characters.json"),
                                 os.path.join(M, "data", "units.json"),
                                 os.path.join(M, "data", "titles.json"),
                                 os.path.join(M, "data", "promotions.json"),
                                 os.path.join(M, "data", "external-figures.json"),
                                 os.path.join(M, "data", "aliases.json"))),
             ("git", git_sig(M)),
             ("env", env_sig())]
    sys.stdout.write(" ".join("%s=%s" % c for c in comps) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, Unreadable, ValueError):
        sys.exit(3)
