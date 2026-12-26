#!/usr/bin/env python3
"""Standing (lane SRCLIST1, 2026-12-20): a tenure whose `source` is a LIST of strings becomes ONE
source string -- the items in order, exact duplicates dropped, joined by "; ".

THE INCIDENT. Landing run 1033's gate went red at 14:32 PST in its links step: the page generator's
tenure box calls a string method on the value (cross-reference.mjs renderTenuresSection line 9418
`t.source ? servedSourceText(t.source, ...)` -> servedSourceText -> stripProcessSentencesSource line
10036 `s.replace(...)`) and a list has no .replace: "TypeError: s.replace is not a function". Two
tenures of one wing carried the shape, both written by one morning batch, and nothing between the
batch and the page generator refused it: registry-validate's TENURE_ALLOWED (line 2168) is a KEY
allowlist with no type test for `source`. An empty list is no safer than a full one -- [] is TRUTHY
in JS, so it reaches the same line.

THE RULE AND WHY. The museum's own string sources already join one citation to the next with "; ":
measured over the 87,741 live STRING tenure sources, "; " occurs 268,256 times, and of the 76,588
served document paths cited inside one, 66,253 are joined to the prose before them by exactly "; "
(and 414 more by ".; ": the join is appended whether or not the prose closed with a full stop).
Every other candidate is an order of magnitude rarer (" | " 184, " / " 261, " -- " 106). So a list of
citations is one citation string with "; " between its parts, and that is a shape repair, not a new
claim.

WHAT IS LEFT ALONE, never guessed:
  - a list holding anything that is not a string: COUNTED as unfixable on the summary line and left
    exactly as written, because merging a number or an object into a citation would mint words;
  - `note`: the generator is equally exposed there (line 9409, servedText(t.note, e)), but two notes
    are PROSE, not two citations, and "; " between them would be the museum writing a sentence it was
    never given. No live tenure carries a list note (0 of 50,269). The remedy for one is a refusal at
    build time (end-checks tenure-value-shape), not a merge here.
  - `record_declared.source`: the generator sends it through the SAME function (line 9495), so a list
    there would red the gate the same way, but there is no such value live (0 of 186 record_declared
    objects) and the scope of a landing-blocker fix is the fault that happened. A new one is refused
    at build time by the same end-checks check, which reads the whole tenure.
  - `roles`, `catchphrases`, `declared_moves`, `observed_moves`, `signature_moves`,
    `entrance_music_later`, `relationships`, `sources`: lists BY DESIGN. This fixer reads `source`
    and nothing else.

WHERE IT WRITES. The shard files only (data/shards/*/characters.json, units.json): both preflights
rebuild the monoliths FROM the shards AFTER the standing fixers run -- scripts/ops/preflight.sh runs
the ORDER.txt loop to line 108 and only then `gate-step:build:data` at line 135. Writing
data/characters.json here would be overwritten seconds later and is not done.

THE FILE'S OWN FORM IS KEPT, BYTE FOR BYTE (verifier SRCLISTV1's F1). A whole-file re-dump in one
fixed form re-FORMS a shard that is not already in it: of the 5,934 live characters/units shard
files, 62 non-empty ones are not (about 46 carry no final newline, 3 carry \\u escapes, about 13 are
compact or mixed-indent), and on the verifier's own copies one escaped-unicode shard changed 20
lines instead of 1, one compact shard went from 13 lines to 273. So BEFORE anything is changed this
finds the dump form that reproduces the file's RAW BYTES exactly -- ensure_ascii off or on, at the
indent the file shows or compact, with a final newline or none -- and writes the fixed file in THAT
form. If no candidate reproduces the raw bytes, the file is NOT WRITTEN: its shard path is printed
and it is counted on the summary line as left for its form, because a citation repair is never worth
re-forming a file nobody asked to re-form.

A file with nothing to fix is not read for its form and not rewritten; a second run changes nothing;
a shard that does not parse is counted, not silently skipped. One summary line; exit 0 always
(fixers are advisory, preflight.sh line 101).
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'fixers')); from gate_detect import live_running as _live_running  # GATE-DETECTOR 2026-10-01: only the live museum's processes count
_WORKSHOP = _os.environ.get('WORKSHOP_ROOT') or _os.path.join(_os.path.dirname(_ROOT), 'archive')
_SCRATCH = _os.environ.get('SCRATCH_ROOT') or _os.path.join(_WORKSHOP, 'ops-scratch')
import json, glob, re, sys

TAG = "fix-tenure-source-shape"
SEP = "; "   # measured over the live string sources; see the docstring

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
    tmp = "%s.srcshape.%d.tmp" % (path, _os.getpid())
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(out)
    _os.chmod(tmp, _os.stat(path).st_mode & 0o7777)
    _os.replace(tmp, path)
    return True


joined = emptied = unfixable = wrote = unreadable = formleft = 0
for p in sorted(glob.glob(_os.path.join(_ROOT, "data", "shards", "*", "characters.json"))
                + glob.glob(_os.path.join(_ROOT, "data", "shards", "*", "units.json"))):
    shard = "%s/%s" % (_os.path.basename(_os.path.dirname(p)), _os.path.basename(p))
    try:
        with open(p, encoding="utf-8") as fh:
            raw = fh.read()
        recs = json.loads(raw)
    except OSError as e:
        print("%s: %s could not be read (%s) — counted, nothing written"
              % (TAG, shard, type(e).__name__))
        unreadable += 1
        continue
    except ValueError:
        print("%s: %s does not parse as JSON — counted, nothing written; a shard this fixer "
              "cannot read is the data check's to report" % (TAG, shard))
        unreadable += 1
        continue
    if not isinstance(recs, list):
        continue
    # 1. WHAT WOULD CHANGE, before anything is changed: the unfixable are named here too, so a
    #    file left for its form still reports the lists it carries.
    todo = []
    for r in recs:
        if not isinstance(r, dict):
            continue
        tens = r.get("tenures")
        if not isinstance(tens, list):
            continue
        for i, t in enumerate(tens):
            if not isinstance(t, dict) or not isinstance(t.get("source"), list):
                continue
            s = t["source"]
            if not all(isinstance(x, str) for x in s):
                print("%s: %s tenure %d carries a `source` list holding %s — left exactly as "
                      "written, a citation is never guessed at" % (TAG, r.get("id"), i,
                      ",".join(sorted({type(x).__name__ for x in s})) or "nothing"))
                unfixable += 1
                continue
            todo.append(t)
    if not todo:
        continue
    # 2. THE FILE'S OWN FORM (F1), read from the file as it still is.
    form = form_of(raw, recs)
    if form is None:
        print("%s: %s carries %d list source(s) but no dump form reproduces its own bytes — "
              "LEFT FOR ITS FORM, nothing written; re-form the file on purpose or fix the row by "
              "hand" % (TAG, shard, len(todo)))
        formleft += 1
        continue
    # 3. the change itself
    for t in todo:
        seen, parts = set(), []
        for x in t["source"]:
            if x in seen:
                continue
            seen.add(x)
            parts.append(x)
        if not parts:
            # an empty list cites nothing: the KEY goes, which is what a tenure with no source
            # already looks like. An empty string would be a falsy value the schema never uses.
            del t["source"]
            emptied += 1
        else:
            t["source"] = SEP.join(parts)
            joined += 1
    if write_in_form(p, raw, recs, form):
        wrote += 1
print("%s: list sources joined %d | empty list sources dropped %d | unfixable left %d | files left "
      "for their form %d | unreadable shards %d | shard files written %d"
      % (TAG, joined, emptied, unfixable, formleft, unreadable, wrote))
