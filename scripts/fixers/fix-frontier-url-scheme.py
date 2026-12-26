#!/usr/bin/env python3
"""fix-frontier-url-scheme.py — standing preflight step (lane FRONTFIX1, 2026-12-17): give a frontier row's
`url` its http:// scheme where the value is PLAINLY an address and nothing else, and leave every other
scheme-less value alone.

WHY IT IS STANDING, not a one-off fix (the Janitor 2026-09-12: "if we fix something once it needs to
persist"). scripts/registry-validate.mjs's MALFORMED-URL GUARD (QA-REGISTRY-AUDIT, 2026-08-28) HARD-FAILS a
row whose `url` has no http(s):// scheme -- frontier.html renders it through its own `r.url || null`, so a
bare host resolves as a broken RELATIVE href. Landing run 1017 stopped in its opening data check at 12:38
PST on 2026-12-17 with 184 such lines: the newest rows of data/frontier.json, filed that morning from
offered addresses that were bare hosts. The door has been corrected so it cannot file another
(tools/coordinator-2026-09-03/lead-route.py, intake_rows), but a door fix repairs nothing already on file
and no other door is covered; a scheme-less address can reach the frontier from any applier above. This is
the one remedy such a stop always has, run by the same preflight that files the rows, before the data check
reads them.

WHAT IT WILL NOT GUESS. The validator's comment names a SECOND fault class on the same field -- wikitext or
HTML residue, a concatenated second URL, a template tail -- and that class is not an address missing a
scheme: prefixing it would turn a legible broken value into an illegible one and lose the evidence (every
such value is still byte-for-byte in the row's own `notes`). So a value is repaired ONLY when it is exactly
a host, or a host with a path: the host is letters, digits, dots and hyphens with at least one dot and no
empty label, and the whole value carries no whitespace, quote, bracket, brace, pipe, backtick, angle
bracket, and no second "://" anywhere. Anything else is LEFT ALONE and COUNTED by class, for a curator's
read. A value that already has a scheme is never touched, in any case.

THE FORM IT WRITES is the door's own: http://<value>, and for a BARE HOST the trailing slash, which is what
lead-route.py writes when a source offers no address at all ("http://%s/" % host). Nothing else on any row
changes -- not name, not notes, not first_seen_in, not queue_year. frontier.json is rewritten in its own
indent, atomically, only when a value actually changed, so a clean tree is a no-op and a second run changes
0. Refuses while a gate runs. --dry writes nothing and prints the same counts. Counts only: no host, no
address and no name is ever printed.
"""
import os as _os
_ROOT = _os.environ.get('MUSEUM_ROOT') or _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import sys as _gd_sys; _gd_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from gate_detect import live_running as _live_running   # GATE-DETECTOR 2026-10-01: only this museum's processes count
import collections, json, re, sys

TAG = "fix-frontier-url-scheme"
DRY = '--dry' in sys.argv
if _live_running("scripts/gate[.]sh", _ROOT):
    sys.exit("REFUSED: a gate is running")

P = _os.path.join(_ROOT, "data", "frontier.json")
if not _os.path.exists(P):
    print(f"{TAG}: no data/frontier.json here; nothing to do")
    sys.exit(0)

# THE RULE'S OWN SHAPES, written beside the validator's (registry-validate.mjs, the MALFORMED-URL GUARD).
SCHEME_RE = re.compile(r'^https?://', re.I)              # the validator's own test, verbatim
RESIDUE_RE = re.compile(r'[\s{}|<>"\'`\[\]\\^]')         # its second fault class, widened by this rule's
                                                         # own refusal: no space, quote, bracket or pipe
HOST_RE = re.compile(r'^(?![.-])[A-Za-z0-9.-]+$')        # letters, digits, dots, hyphens
PATH_RE = re.compile(r'^[^\s{}|<>"\'`\[\]\\^]*$')


def judge(u):
    """-> (new value, None) to repair, or (None, the class of refusal) to leave alone and count."""
    if RESIDUE_RE.search(u):
        return None, "residue: whitespace, quote, bracket, brace or pipe"
    if "://" in u:
        return None, "a second address or scheme glued on"
    if u.startswith("/"):
        return None, "begins with a slash: a path, not a host"
    host, slash, path = u.partition("/")
    if "." not in host or not HOST_RE.match(host):
        return None, "not plainly a host (no dot, or a character no host carries)"
    if any(lab == "" for lab in host.split(".")):
        return None, "not plainly a host (an empty label)"
    if slash and not PATH_RE.match(path):
        return None, "not plainly a host with a path"
    if slash:
        return "http://" + u, None                 # host with a path: the path stands as it is
    return "http://" + u + "/", None               # bare host: the door's own trailing slash


def indent_of(text):
    """The file's own indent (REGISTRY JSON INDENT: a wrong indent made a 356k-line diff). frontier.json is 1."""
    obj = json.loads(text)
    for i in (1, 2, 4):
        if json.dumps(obj, ensure_ascii=False, indent=i) + ("\n" if text.endswith("\n") else "") == text:
            return i
    for line in text.split("\n")[1:]:
        if line.startswith(" "):
            return len(line) - len(line.lstrip(" "))
    return 1


raw = open(P, encoding="utf-8").read()
F = json.loads(raw)
rows = F.get("rows")
if not isinstance(rows, list):
    sys.exit(f"REFUSED: {P} is not an object with a \"rows\" array")

changed = bare = withpath = 0
left = collections.Counter()
for r in rows:
    if not isinstance(r, dict):
        continue
    u = r.get("url")
    if not isinstance(u, str) or not u or SCHEME_RE.match(u):
        continue
    new, why = judge(u)
    if new is None:
        left[why] += 1
        continue
    if "/" in u:
        withpath += 1
    else:
        bare += 1
    r["url"] = new
    changed += 1

for why, n in sorted(left.items()):
    print(f"{TAG}: {n} scheme-less url(s) LEFT ALONE, never guessed at -- {why}")

if not changed:
    print(f"{TAG}: {len(rows)} frontier rows, 0 to repair "
          f"({sum(left.values())} scheme-less value(s) left alone)")
    sys.exit(0)

if DRY:
    print(f"DRY {TAG}: {changed} of {len(rows)} frontier rows would be given a scheme "
          f"({bare} bare host + trailing slash, {withpath} host with a path); nothing written")
    sys.exit(0)

ind = indent_of(raw)
tmp = P + ".tmp"
with open(tmp, "w", encoding="utf-8") as fh:
    json.dump(F, fh, ensure_ascii=False, indent=ind)
    if raw.endswith("\n"):
        fh.write("\n")
_os.replace(tmp, P)
print(f"{TAG}: {changed} of {len(rows)} frontier rows given the http:// scheme "
      f"({bare} bare host + trailing slash, {withpath} host with a path); written at indent {ind}")
