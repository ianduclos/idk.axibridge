"""mechanism2 (f), probes 2: the rectangle of the plate was the dead part of probes 1. Here it is trimmed, a strip, a wall, or not drawn."""
import sys, traceback
import numpy as np
sys.path.insert(0, "tools/matter")
from mechanism2_f_lib import *
P = {}
def probe(f): P[f.__name__] = f; return f
def walls(j, w=5.):
    """Keep only a wall round every room."""
    j.blank = unary_union([punch(j.St, rm.buffer(w, join_style=2)) for rm in j.rooms]).intersection(box(0, 0, j.W, j.H)).difference(box(0, 0, j.W, j.H).difference(j.blank)); return j
def rooms_only(j, near=1., tilt=0.): V = view(box(0, 0, j.W, j.H), near, tilt); return outline(j.r, box(0, 0, j.W, j.H).difference(j.blank), V), SIZE
@probe
def b01_rooms_only_two_foldings(): j = Job(21).folded(0, 2, lean=0).cut(kind="cam", motion="latch"); j.folded(1, 1, lean=np.pi / 2).cut(kind="key", motion="gate"); return rooms_only(j), 21
@probe
def b02_trimmed_two_foldings_part():
    j = Job(22).folded(1, 1); j.trim(j.hull().buffer(-12).buffer(8)).cut(kind="hook", motion="bayonet"); j.folded(0, 1, lean=.8).cut(kind="ball", motion="turn"); return flat(j, crease="none", parts="all"), 22
@probe
def b03_strip_rack(): j = Job(23, 270, 34).folded(5, 0, wide=(8, 20), lean=0).cut(kind="tooth", motion="turn", least=4, s=7, L=12); return flat(j, crease="none", tilt=-8), 23
@probe
def b04_strip_stops(): j = Job(24, 270, 46).folded(4, 1, wide=(8, 20), lean=0).cut(kind="key", motion="twoturn", least=4, s=6, stops=4, L=14); return flat(j, tilt=12), 24
@probe
def b05_wall_only(): j = Job(25).folded(1, 2).cut(kind="tee", motion="gate"); walls(j, 5); return flat(j, crease="none"), 25
@probe
def b06_wall_two_foldings_part(): j = Job(26).folded(0, 2).cut(kind="fork", motion="bayonet"); j.folded(2, 0, lean=.4).cut(kind="cam", motion="turn"); walls(j, 4); return flat(j, crease="none", parts="one"), 26
@probe
def b07_part_in_every_leaf():
    j = Job(27).folded(1, 2).cut(kind="key", motion="slide", L=50); g = j.parts[0][0]; j.parts = [(g, l) for l in j.St if Polygon(l[0]).intersects(g)]; return flat(j, crease="none", parts="all"), 27
@probe
def b08_fan(): j = Job(28).folded(0, 4, lean=0, spread=np.pi).cut(kind="square", motion="turn", least=5); return flat(j, crease="full"), 28
@probe
def b09_fan_rooms_only(): j = Job(29).folded(0, 5, lean=0, spread=np.pi).cut(kind="dovetail", motion="latch", least=6, s=10); return rooms_only(j, 1.), 29
@probe
def b10_disc_plate(): j = Job(30, 180, 180).folded(0, 3, lean=0, spread=np.pi).cut(kind="hook", motion="turn", least=4); j.blank = j.blank.intersection(Point(90, 90).buffer(88, 64)); return flat(j, crease="chain"), 30
@probe
def b11_wrong_creases(): j = Job(31).folded(1, 1).cut(kind="ball", motion="bayonet", stops=3); k = Job(77).folded(1, 1); j.St = k.St; return flat(j, crease="chain"), 31
@probe
def b12_near_wall(): j = Job(32).folded(2, 1, wide=(6, 14)).cut(kind="tooth", motion="turn", stops=9, s=8, least=4); walls(j, 3.5); V = view(j.blank, 1., 20); return (outline(j.r, j.blank, V), SIZE), 32
@probe
def b13_stack_big(): j = Job(33, 150, 150).folded(0, 3, lean=0, spread=np.pi).cut(kind="key", motion="bayonet", least=4); return stacked(j, near=1.2, parts="all"), 33
@probe
def b14_trim_is_the_room():
    j = Job(34).folded(1, 2); p = a_part(j.r, kind="cam", motion="turn", s=30, L=90); rm, Ms = room(p, T(*deep_place(j.r, j.St, 3)) @ R(j.r.uniform(0, 360))); j.trim(rm); return flat(j, crease="chain"), 34
@probe
def b15_trim_room_and_cut():
    j = Job(35).folded(0, 2, lean=.3, spread=1.5); at = deep_place(j.r, j.St, 3); p = a_part(j.r, kind="tee", motion="latch", s=26, L=80); rm, Ms = room(p, T(*at) @ R(40)); j.trim(rm); j.cut(at=at, kind="ball", motion="turn", s=6, stops=5); return flat(j, crease="none", parts="one"), 35
@probe
def b16_strip_wall_fan(): j = Job(36, 260, 60).folded(3, 2, wide=(8, 18), lean=0, spread=.9).cut(kind="hook", motion="gate", least=4, s=6, L=20); walls(j, 4); V = view(j.blank, 1., -5); return (outline(j.r, j.blank, V), SIZE), 36
if __name__ == "__main__":
    for n, f in P.items():
        if len(sys.argv) > 1 and not any(n.startswith(a) for a in sys.argv[1:]): continue
        try: ss, seed = f(); save(n, ss, seed)
        except Exception: print("FAIL", n); traceback.print_exc(limit=3)
