"""window-stack-layers.py -- the window's passes for stacked waves (hook c634; the Janitor's D906 (a), desk send
2026-11-12T23:45Z, GAVELS 2026-11-12 D906 row: "a parked wave whose elder is READY is checked on top of that elder's delta
as if it had landed ... if it passes it lands in the SAME window as the elder, applied after it").

stdin: the window's WAVES (one wave dir per line, in the window's own order). stdout: "<pass>\t<wave dir>" per line, the
input order kept inside each pass. A wave is in pass 0 unless it is READY, not APPLIED, and carries STACKED-ON (one elder
wave name per line, '#' lines are comments, written by archive mark-ready.sh with STACKED_ON): then its pass is 1 + the
deepest pass of its elders that are in this window's set and READY, not APPLIED. An elder outside the set, or already
APPLIED, adds nothing (window.sh's A2 stop holds the wave if such an elder has not landed). A cycle in STACKED-ON puts its
waves in the last pass + 1 (the A2 stop then holds them). stderr: one summary line. Reads only; writes nothing.
Hook c903 (lane WINFIX1, 2026-11-22): a third column, when not empty, names the wave's in-window SIBS elders (comma-joined
wave dirs) for window.sh's c903 stop; the passes are unchanged. See the c903 block below."""
import os, sys

def elders(w):
    try:
        with open(os.path.join(w, "STACKED-ON"), encoding="utf-8") as f:
            return [x.strip() for x in f if x.strip() and not x.strip().startswith("#")]
    except OSError:
        return []

def stacked(w):
    return os.path.isfile(os.path.join(w, "READY")) and not os.path.isfile(os.path.join(w, "APPLIED")) \
        and os.path.isfile(os.path.join(w, "STACKED-ON"))

waves = [l.rstrip("\n") for l in sys.stdin if l.strip()]
by_name = {os.path.basename(w.rstrip("/")): w for w in waves}
memo, cyc = {}, set()

def layer(w, seen=()):
    if w in memo: return memo[w]
    if not stacked(w): memo[w] = 0; return 0
    if w in seen: cyc.add(w); return 0
    n = 0
    for e in elders(w):
        ew = by_name.get(e)
        if ew is None or not os.path.isfile(os.path.join(ew, "READY")) or os.path.isfile(os.path.join(ew, "APPLIED")): continue
        n = max(n, 1 + layer(ew, seen + (w,)))
    memo[w] = n
    return n

out = [(layer(w), w) for w in waves]
top = max([p for p, _ in out] + [0])
out = [((top + 1) if w in cyc else p, w) for p, w in out]

# ---- c903 (hook c903, lane WINFIX1, 2026-11-22; the coordinator's WINFIX1 brief, JOB 1; GAVELS STANDING 11-17,
# machinery is the coordinator's). A THIRD COLUMN: EACH WAVE'S IN-WINDOW SIBS ELDERS, for window.sh's A2 stop.
# THE FAULT: window 893 (2026-11-22 19:4x) HELD wave-ACC-CPW-TITLES-P11-1120 (land-check, L-WILLLAND) and then applied
# its SIBS junior wave-ACC-CPW-TITLES-P12-1120 and stamped it APPLIED: P12 carries no STACKED-ON (mark-ready.sh stacks
# only on elders a PAGE row depends on; P12's rows are titles/reigns corrections), so the c634 stop never read it. The
# window's own land-check of P12 passed because, in the window, a READY unapplied sibling is "left to window order"
# (land-check.py hook c809, LAND_CHECK_IN_WINDOW=1) -- the check assumes the READY elder lands first; the window then
# held the elder and landed the junior. 10 of P12's 12 epitaph rows were SKIPPED (old no longer the live value) and all
# 14 reign corrections found no row: they correct reigns the unlanded chain P01-P11 appends.
# THE FIX (narrow, never a throttle -- the coordinator's 2026-11-21 13:45 ruling rejected stacking on EVERY unlanded
# SIBS elder): column 3 names only the SIBS elders that are IN THIS WINDOW'S SET, READY and not APPLIED -- exactly the
# elders the window's land-check left to window order. window.sh's c903 stop (A2, after the c634 stop) holds a wave
# whose column-3 elder is held this window or has not applied by the time the wave is reached. An elder outside the
# window, landed or withdrawn adds nothing, so the land-check alone still judges it, as before. The PASSES ARE NOT
# CHANGED (land-check.py c809 models window order on this file's STACKED-ON rule; a SIBS-ordered pass would diverge
# from it): a junior that sorts before its in-window elder is held one window and lands after it in the next.
# SIBS is read through tools/coordinator-2026-09-03/stack_order.py sibs() (the one SIBS parser; a WITHDRAWN elder is
# skipped there), loaded by path from $WORKSHOP_ROOT. If it cannot load, column 3 is empty and the summary line says
# so (the window then runs exactly as before c903). KILL SWITCH: WINDOW_C903=0 -> no column 3, output as before.
def _c903_sibs_fn():
    if os.environ.get("WINDOW_C903", "1") == "0":
        return None, "c903 off (WINDOW_C903=0)"
    try:
        import importlib.util as _iu
        src = os.path.join(os.environ.get("WORKSHOP_ROOT") or os.path.join(os.path.dirname(
                     os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "archive"),
                           "tools", "coordinator-2026-09-03", "stack_order.py")
        spec = _iu.spec_from_file_location("stack_order_c903", src)
        mod = _iu.module_from_spec(spec); spec.loader.exec_module(mod)
        return mod.sibs, ""
    except Exception as e:                                                    # noqa: BLE001
        return None, f"c903 SIBS stop OFF this window: stack_order.py did not load ({type(e).__name__})"

def _c903_col3(w, fn):
    if fn is None or not os.path.isfile(os.path.join(w, "READY")) or os.path.isfile(os.path.join(w, "APPLIED")):
        return ""
    try:
        names = fn(os.path.dirname(w.rstrip("/")), os.path.basename(w.rstrip("/")))
    except Exception:                                                         # noqa: BLE001
        return ""
    got = []
    for e in names:
        ew = by_name.get(e)
        if ew is None or ew == w or not os.path.isfile(os.path.join(ew, "READY")) or os.path.isfile(os.path.join(ew, "APPLIED")):
            continue
        if ew not in got: got.append(ew)
    return ",".join(got)

_c903_fn, _c903_note = _c903_sibs_fn()
col3 = {w: _c903_col3(w, _c903_fn) for _, w in out}
for p, w in out: sys.stdout.write(f"{p}\t{w}\t{col3[w]}\n" if col3[w] else f"{p}\t{w}\n")
_c903_n = sum(1 for w in col3 if col3[w])
# ---- end c903
n_st = sum(1 for p, _ in out if p > 0)
sys.stderr.write(f"stacked passes: {max([p for p, _ in out] + [0]) + 1} pass(es), {n_st} stacked wave(s) after their elders, {len(cyc)} in a STACKED-ON cycle"
                 f"; c903: {_c903_n} wave(s) with an in-window SIBS elder{(' -- ' + _c903_note) if _c903_note else ''}\n")
