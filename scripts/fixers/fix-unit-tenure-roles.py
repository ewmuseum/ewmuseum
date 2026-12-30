#!/usr/bin/env python3
"""Standing (the coordinator, lane ROLEFIX1, 2026-12-28): a UNIT's tenure whose `roles` list holds the word for
what the unit is ("tag-team", "stable", "trio" and the like) gets "other" in its place.

THE INCIDENT. Landing run 1062's preflight stopped at 06:00 PST: registry-validate hard-fails a `roles` value outside
wrestler|manager|referee|authority-figure|commentator|mascot|other (ROLE_VALUES), and one batch's corrections had
rewritten two 4CW tag teams' tenures (new-gen-rising-4cw, we-dem-boyz-4cw) with roles ["tag-team"], copied from the
free-text `role` beside it, where the live rows had held ["other"]. Nothing between the batch and the validator read it.

THE RULE. `role` is free words and may say "tag-team"; `roles` is the law's list and says what the entity DOES. The live
units whose role is only their kind carry "other" (134 tenures on that day). So a kind word in a unit's `roles` is
the free word put into the wrong key: it becomes "other", exact duplicates dropped, order kept.

LEFT ALONE, never guessed: every other value outside the list (the validator names it), every characters.json, `role`
itself, a `roles` that is not a list of strings. Shards only: build:data rebuilds the monoliths after this list. The
file's own form is kept byte for byte, or the file is left and named (form_of, from fix-tenure-source-shape.py). A second
run changes nothing. One summary line; exit 0 always.
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
import json, glob, re, sys

TAG = "fix-unit-tenure-roles"
KINDS = {"tag-team", "tag team", "stable", "trio", "team", "duo", "faction", "entourage", "group", "unit"}   # what a unit IS, never what it does

if _live_running("^(sh -c )?node scripts/(privacy-check|cross-reference|validate|registry-validate|build-data)", _ROOT):
    print(TAG + ": gate/render running — skipped"); sys.exit(0)


def indent_of(head):
    """apply-shard-append.py's rule (hook c26): keep the shard's OWN indent (1, 2 or 4)."""
    m = re.match(r"[\[{][ \t]*\n( +)\S", head)
    return len(m.group(1)) if m else 1


def form_of(raw, obj):
    """F1: the dump form that reproduces THIS file's raw bytes exactly, or None. Tried in the
    order the live shards use them, and the first exact match wins, so the common file costs one
    dump. `obj` must still be the file as it was parsed, before any change."""
    ind = indent_of(raw[:256])
    shapes = [{"indent": ind}, {"indent": None, "separators": (",", ":")}, {"indent": None}]
    for kw in shapes:
        for ea in (False, True):
            for nl in ("\n", ""):
                try:
                    if json.dumps(obj, ensure_ascii=ea, **kw) + nl == raw:
                        return (ea, kw, nl)
                except (TypeError, ValueError):
                    return None
    return None


def write_in_form(path, raw, obj, form):
    """Re-dump in the file's OWN form and write only when the bytes move, by an atomic rename
    that keeps the file's mode (hook c276's rule). True when written."""
    ea, kw, nl = form
    out = json.dumps(obj, ensure_ascii=ea, **kw) + nl
    if out == raw:
        return False
    tmp = "%s.unitroles.%d.tmp" % (path, _os.getpid())
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(out)
    _os.chmod(tmp, _os.stat(path).st_mode & 0o7777)
    _os.replace(tmp, path)
    return True


mended = wrote = unreadable = formleft = 0
for p in sorted(glob.glob(_os.path.join(_ROOT, "data", "shards", "*", "units.json"))):
    shard = "%s/%s" % (_os.path.basename(_os.path.dirname(p)), _os.path.basename(p))
    try:
        with open(p, encoding="utf-8") as fh:
            raw = fh.read()
        recs = json.loads(raw)
    except (OSError, ValueError) as e:
        print("%s: %s could not be read (%s) — counted, nothing written" % (TAG, shard, type(e).__name__))
        unreadable += 1
        continue
    if not isinstance(recs, list):
        continue
    todo = []
    for r in recs:
        tens = r.get("tenures") if isinstance(r, dict) else None
        for i, t in enumerate(tens if isinstance(tens, list) else []):
            v = t.get("roles") if isinstance(t, dict) else None
            if isinstance(v, list) and v and all(isinstance(x, str) for x in v) and any(x in KINDS for x in v):
                todo.append((r.get("id"), i, t))
    if not todo:
        continue
    form = form_of(raw, recs)
    if form is None:
        print("%s: %s holds %d such tenure(s) but no dump form reproduces its own bytes — LEFT FOR ITS FORM, "
              "nothing written" % (TAG, shard, len(todo)))
        formleft += 1
        continue
    for rid, i, t in todo:
        out = []
        for x in t["roles"]:
            y = "other" if x in KINDS else x
            if y not in out:
                out.append(y)
        print("%s: %s tenure %d: roles %s -> %s" % (TAG, rid, i, t["roles"], out))
        t["roles"] = out
        mended += 1
    if write_in_form(p, raw, recs, form):
        wrote += 1
print("%s: unit tenures mended %d | files left for their form %d | unreadable shards %d | shard files written %d"
      % (TAG, mended, formleft, unreadable, wrote))
