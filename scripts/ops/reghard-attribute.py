#!/usr/bin/env python3
"""reghard-attribute.py -- name the wave each surviving registry-validate line belongs to.

    reghard-attribute.py <survived.txt> <wave dir> [<wave dir> ...]

Prints one TAB row per line: "<wave name>\t<validator line>", or "ROSTER\t<line>" when no wave in
the roster supplies anything the line names. It never parses a validator RULE -- only the ids, the
page paths and the shard slugs the line happens to print, matched against what each wave's own
delta actually carries. A rule the validator grows tomorrow attributes the same way.

Attribution is deliberately generous (every wave that supplies a named token claims the line): a
hold costs one window, a wrong pass costs a cycle.
"""
import json
import os
import re
import sys

ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+){1,}")          # slug-shaped tokens
PAGE = re.compile(r"/[a-z0-9][a-z0-9./_-]*\.html")
SHARD = re.compile(r"data/shards/([^/\s]+)/")
# A line can name NO id at all -- "awards[332]: needs \"id\", ... and a \"bestowals\" array" is the
# validator saying a row has no id to name. Measured on the REGHARD2 proof roster: 5 of 6 real lines
# attribute by id, and that one did not. So a second, narrower key: the REGISTRY FILE the line opens
# with, matched against the waves whose delta writes that file. It is coarser than an id (every wave
# touching awards claims an unidentified awards line), which is the right way to be wrong here: a hold
# costs one window, a wrong pass costs a cycle.
KIND = re.compile(r"^\s*✗\s+([a-z-]+)\[[0-9]+\]")


def rows(path):
    try:
        with open(path, encoding="utf-8") as fh:
            v = json.load(fh)
    except Exception:
        return []
    return v if isinstance(v, list) else []


def supplied(wave):
    """every id, page path and shard slug this wave's own delta carries, and (second return)
    every registry file kind its delta writes at all"""
    out = set()
    kinds = set()
    d = os.path.join(wave, "delta")
    data = os.path.join(d, "data")
    try:
        names = os.listdir(data)
    except OSError:
        names = []
    for n in names:
        if not n.endswith(".json"):
            continue
        m = re.match(r"^([a-z]+)-(?:append|corrections|delete|retire)[.-]?(.*)\.json$", n)
        if m:
            kinds.add(m.group(1))
            if m.group(2):
                out.add(m.group(2))
        for r in rows(os.path.join(data, n)):
            if not isinstance(r, dict):
                continue
            for k in ("id", "character_id", "figure", "promotion", "event", "unit_id", "title"):
                v = r.get(k)
                if isinstance(v, str) and v:
                    out.add(v)
    for root, _dirs, files in os.walk(d):
        if os.path.basename(root) == "data" and os.path.dirname(root) == d:
            continue
        for f in files:
            if f.endswith(".html"):
                rel = os.path.relpath(os.path.join(root, f), d)
                out.add("/" + rel)
    return out, kinds


def main():
    if len(sys.argv) < 3:
        sys.stderr.write("usage: reghard-attribute.py <survived.txt> <wave dir>...\n")
        return 2
    lines = [l.rstrip("\n") for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
    waves = {}
    wkinds = {}
    for w in sys.argv[2:]:
        waves[os.path.basename(w)], wkinds[os.path.basename(w)] = supplied(w)
    for line in lines:
        toks = set(PAGE.findall(line)) | set(ID.findall(line)) | set(SHARD.findall(line))
        claimed = [n for n, s in sorted(waves.items()) if toks & s]
        if not claimed:
            k = KIND.match(line)
            if k:
                want = {k.group(1), k.group(1).rstrip("s"), k.group(1) + "s"}
                claimed = [n for n, s in sorted(wkinds.items()) if want & s]
        if claimed:
            for n in claimed:
                sys.stdout.write("%s\t%s\n" % (n, line.strip()))
        else:
            sys.stdout.write("ROSTER\t%s\n" % line.strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
