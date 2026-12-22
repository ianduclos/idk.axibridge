"""mechanism2 (f), bare probes 1: one plate, folded, one room through the stack, opened. One decision each."""
import sys, traceback
import numpy as np
sys.path.insert(0, "tools/matter")
from mechanism2_f_lib import *
P = {}
def probe(f): P[f.__name__] = f; return f
@probe
def a01_one_fold(): j = Job(1).folded(0, 1).cut(kind="ball", motion="turn"); return flat(j), 1
@probe
def a02_one_fold_no_crease(): j = Job(1).folded(0, 1).cut(kind="ball", motion="turn"); return flat(j, crease="none"), 1
@probe
def a03_key_two_folds(): j = Job(3).folded(0, 2).cut(kind="key", motion="bayonet"); return flat(j), 3
@probe
def a04_key_stops(): j = Job(4).folded(1, 1).cut(kind="key", motion="twoturn", stops=5); return flat(j), 4
@probe
def a05_pleats_only(): j = Job(5).folded(3, 0, wide=(8, 22)).cut(kind="hook", motion="latch", least=3); return flat(j), 5
@probe
def a06_part_in_one_room(): j = Job(6).folded(1, 1).cut(kind="tee", motion="gate"); return flat(j, parts="one"), 6
@probe
def a07_stack(): j = Job(6).folded(1, 1).cut(kind="tee", motion="gate"); return stacked(j, parts="all"), 6
@probe
def a08_creases_and_rooms_no_plate(): j = Job(8).folded(2, 1).cut(kind="cam", motion="turn"); st, z = flat(j, plate=False); V = view(box(0, 0, j.W, j.H), 1, 0); return (st + outline(j.r, box(0, 0, j.W, j.H).difference(j.blank), view(box(0, 0, j.W, j.H), 1., 0.)), z), 8
@probe
def a09_slanted_folds(): j = Job(9).folded(1, 2, lean=.5, spread=1.2).cut(kind="dovetail", motion="slide"); return flat(j), 9
@probe
def a10_many_folds(): j = Job(10).folded(4, 2, wide=(6, 16)).cut(kind="fork", motion="turn", least=4, s=7); return flat(j, crease="none"), 10
@probe
def a11_many_folds_stack(): j = Job(10).folded(4, 2, wide=(6, 16)).cut(kind="fork", motion="turn", least=4, s=7); return stacked(j), 10
@probe
def a12_near(): j = Job(12).folded(2, 1).cut(kind="tooth", motion="turn", stops=7, s=9); return flat(j, near=2.6, at=(.2, .7)), 12
@probe
def a13_trimmed_stack():
    j = Job(13).folded(1, 2); h = j.hull(); j.trim(h.buffer(-9).buffer(5)).cut(kind="square", motion="bayonet"); return flat(j), 13
@probe
def a14_two_foldings():
    j = Job(14).folded(0, 1, lean=0).cut(kind="ball", motion="latch"); j.folded(1, 0, lean=np.pi / 2).cut(kind="key", motion="slide"); return flat(j, crease="none"), 14
@probe
def a15_long_bar_opens_edge(): j = Job(15).folded(1, 1).cut(kind="hook", motion="bayonet", L=160); return flat(j, parts="one"), 15
@probe
def a16_three_parts(): j = Job(16).folded(1, 1); [j.cut(s=6) for _ in range(3)]; return flat(j, parts="one"), 16
if __name__ == "__main__":
    for n, f in P.items():
        if len(sys.argv) > 1 and not any(n.startswith(a) for a in sys.argv[1:]): continue
        try: ss, seed = f(); save(n, ss, seed)
        except Exception: print("FAIL", n); traceback.print_exc(limit=3)
