"""mechanism, Fable, probes 2: the room a part needs.
A key moves by stages (slide, turn, shift). Its housing is whatever it passes through.
"""
import math
import sys

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, "tools/matter")
import ink  # noqa: E402
from mechanism_f_lib import *  # noqa: E402,F403

T = "mechanism"


def fillet(g, r=0.5):
    return g.buffer(-r, RES).buffer(2 * r, RES).buffer(-r, RES)


def make_key(rng, lugs=None, boss=None, fork=None, hand=34.0):
    """Head on x>=0, handle on x<0. Straights and arcs only."""
    L = rng.uniform(26, 60)
    h = rng.uniform(3.5, 7.5)
    parts = [box(0, -h, L, h)]
    lugs = int(rng.integers(1, 4)) if lugs is None else lugs
    for _ in range(lugs):
        w = rng.uniform(4, 13)
        x = rng.uniform(4, L - w)
        side = rng.choice([-1, 1])
        d = rng.uniform(4, 15)
        parts.append(box(x, min(0, side * (h + d)), x + w, max(0, side * (h + d))))
    boss = (rng.random() < 0.4) if boss is None else boss
    hole = None
    if boss:
        r = h * rng.uniform(1.3, 2.0)
        parts.append(circle((L, 0), r))
        hole = circle((L, 0), r * 0.42)
    head = unary_union(parts)
    fork = (rng.random() < 0.3 and not boss) if fork is None else fork
    if fork:
        head = head.difference(box(L - rng.uniform(8, 18), -h * 0.4, L + 30, h * 0.4))
    head = fillet(head, 0.6)
    if hole is not None:
        head = head.difference(hole)
    hh = h * rng.uniform(1.0, 1.6)
    handle = box(-hand, -hh, 0.5, hh)
    return head, handle, L, h


class Motion:
    """Stages of withdrawal, from locked to out. Each: ('turn', deg, pivot) | ('slide', dist) | ('shift', dist)."""

    def __init__(self, stages, stops=None):
        self.stages = stages
        self.stops = stops or {}

    def pose(self, g, t):
        """t in [0, len(stages)]"""
        ang = 0.0
        for i, s in enumerate(self.stages):
            f = min(1.0, max(0.0, t - i))
            if f <= 0:
                break
            if s[0] == "turn":
                g = affinity.rotate(g, s[1] * f, origin=s[2])
                ang += s[1] * f
            else:
                a = math.radians(ang) + (math.pi if s[0] == "slide" else -math.pi / 2)
                g = affinity.translate(g, s[1] * f * math.cos(a), s[1] * f * math.sin(a))
        return g

    def ts(self):
        out = [0.0]
        for i, s in enumerate(self.stages):
            n = self.stops.get(i)
            if n is None:
                n = max(8, int(abs(s[1]) / (0.6 if s[0] == "turn" else 0.8)))
            out += list(i + np.linspace(0, 1, n + 1)[1:])
        return out

    def sweep(self, g, clr=0.6):
        return unary_union([self.pose(g, t) for t in self.ts()]).buffer(clr, RES)


def rand_motion(rng, L, kind=None, stops=None):
    kind = kind or rng.choice(["bayonet", "gate", "twoturn", "latch"])
    piv = (L * rng.uniform(0.2, 0.9), rng.uniform(-4, 4))
    s = rng.choice([-1, 1])
    if kind == "bayonet":
        st = [("turn", s * rng.uniform(20, 70), piv), ("slide", L + 10)]
    elif kind == "gate":
        st = [("slide", L * rng.uniform(0.25, 0.5)), ("shift", s * rng.uniform(8, 22)), ("slide", L * 0.8 + 10)]
    elif kind == "twoturn":
        st = [("turn", s * rng.uniform(15, 40), piv), ("slide", L * rng.uniform(0.3, 0.5)),
              ("turn", -s * rng.uniform(20, 60), (rng.uniform(-10, 10), rng.uniform(-6, 6))), ("slide", L * 0.7 + 10)]
    else:  # latch: turn only, about the handle root
        st = [("turn", s * rng.uniform(30, 95), (rng.uniform(-6, 4), rng.uniform(-3, 3)))]
    return Motion(st, stops), kind


def assemble(seed, kind=None, housing="block", pose=0.0, stops=None, show_key=True, phantom=False,
             wall=5.0, clr=0.6, marks=True, hatch=False, **kw):
    rng = np.random.default_rng(seed)
    head, handle, L, h = make_key(rng, **kw)
    key = unary_union([head, handle])
    mo, kind = rand_motion(rng, L, kind, stops)
    N = len(mo.stages)
    room = mo.sweep(key, clr)
    if housing == "block":
        bx = mo.sweep(head, clr).bounds
        body = box(bx[0] - wall, bx[1] - wall * 1.6, bx[2] + wall * 1.4, bx[3] + wall * 1.6)
        body = fillet(body, 2.5) if rng.random() < 0.5 else body
    else:  # shell: a wall of even thickness round the room
        body = mo.sweep(head, clr).buffer(wall, RES)
    house = body.difference(room)
    if house.geom_type == "MultiPolygon":
        house = unary_union([g for g in house.geoms if g.area > 12])
    sc = Scene()
    sc.add(house, z=0, w=0.5)
    if show_key:
        sc.add(mo.pose(key, pose * N), z=1, w=0.4)
    out = sc.render()
    if hatch:
        hs = []
        b = house.bounds
        for c in np.arange(b[0] - (b[3] - b[1]), b[2], 1.6):
            l = LineString([(c, b[1]), (c + (b[3] - b[1]), b[3])]).intersection(house.buffer(-0.25))
            hs += [{"p": q, "w": 0.15} for q in lines(l)]
        out += hs
    if phantom:
        k2 = mo.pose(key, N if pose < 0.5 else 0)
        for l in lines(k2):
            out += [{"p": d, "w": 0.2} for d in dash(l, (7, 1, 1, 1, 1, 1))]
    if marks:
        for s in mo.stages:
            if s[0] == "turn":
                out += cross(s[2], 3.0)
    return fit(out, margin=20), (300, 218)


# two keys in one block: their rooms run into each other.
def two(seed, pose=(0.0, 0.0)):
    rng = np.random.default_rng(seed)
    sc = Scene()
    rooms, keys, heads = [], [], []
    for i in range(2):
        head, handle, L, h = make_key(rng)
        key = unary_union([head, handle])
        mo, _ = rand_motion(rng, L, rng.choice(["bayonet", "latch", "gate"]))
        a = 0 if i == 0 else rng.choice([90, 180, 270, 120, 240])
        off = (0, 0) if i == 0 else (rng.uniform(15, 40), rng.uniform(-25, 25))

        def place(g, a=a, off=off):
            return affinity.translate(affinity.rotate(g, a, origin=(20, 0)), *off)
        rooms.append(place(mo.sweep(key, 0.6)))
        heads.append(place(mo.sweep(head, 0.6)))
        keys.append(place(mo.pose(key, pose[i] * len(mo.stages))))
    bx = unary_union(heads).bounds
    body = box(bx[0] - 6, bx[1] - 6, bx[2] + 6, bx[3] + 6)
    house = body.difference(unary_union(rooms))
    if house.geom_type == "MultiPolygon":
        house = unary_union([g for g in house.geoms if g.area > 12])
    sc.add(house, z=0, w=0.5)
    sc.add(keys[0], z=1)
    sc.add(keys[1], z=2)
    return fit(sc.render(), margin=20), (300, 218)


# a key in a carriage in a housing: the housing of a housing.
def carriage(seed, pose=(0.0, 0.0)):
    rng = np.random.default_rng(seed)
    head, handle, L, h = make_key(rng, hand=20)
    key = unary_union([head, handle])
    mo, _ = rand_motion(rng, L, rng.choice(["bayonet", "latch"]))
    room = mo.sweep(key, 0.6)
    inner = mo.sweep(head, 0.6).buffer(4.5, RES).difference(room)
    if inner.geom_type == "MultiPolygon":
        inner = max(inner.geoms, key=lambda g: g.area)
    # the carriage (with the key in it, locked) is now itself a key
    c = inner.centroid
    mo2 = Motion([("turn", rng.choice([-1, 1]) * rng.uniform(25, 60), (c.x + rng.uniform(-20, 20), c.y + rng.uniform(15, 30))),
                  ("shift", rng.uniform(15, 40))])
    solid = unary_union([inner, mo.pose(key, 0)]).buffer(0.7).buffer(-0.7)
    room2 = mo2.sweep(solid, 0.6)
    outer = mo2.sweep(inner.convex_hull, 0.6).buffer(5, RES).difference(room2)
    if outer.geom_type == "MultiPolygon":
        outer = unary_union([g for g in outer.geoms if g.area > 12])
    sc = Scene()
    sc.add(outer, z=0, w=0.5)
    t2 = pose[1] * 2
    sc.add(mo2.pose(inner, t2), z=1, w=0.4)
    sc.add(mo2.pose(mo.pose(key, pose[0] * len(mo.stages)), t2), z=2, w=0.4)
    out = sc.render()
    out += cross(mo2.stages[0][2], 3)
    return fit(out, margin=20), (300, 218)


PROBES = {
    "f-15-index-turn": lambda: assemble(5, "latch", stops={0: 7}),
    "f-16-twoturn": lambda: assemble(6, "twoturn"),
    "f-17-room-only": lambda: assemble(7, "bayonet", show_key=False, marks=False),
    "f-18-gate": lambda: assemble(8, "gate"),
    "f-19-gate-indexed": lambda: assemble(9, "gate", stops={0: 4, 1: 3, 2: 6}),
    "f-20-shell-bayonet": lambda: assemble(10, "bayonet", housing="shell"),
    "f-21-shell-twoturn": lambda: assemble(11, "twoturn", housing="shell", wall=3.5),
    "f-22-shell-latch-phantom": lambda: assemble(12, "latch", housing="shell", phantom=True),
    "f-23-two": lambda: two(13),
    "f-24-two": lambda: two(14, pose=(0.6, 0.0)),
    "f-25-carriage": lambda: carriage(15),
    "f-26-carriage": lambda: carriage(16, pose=(0.0, 0.5)),
    "f-27-block-hatch": lambda: assemble(17, "bayonet", hatch=True),
    "f-28-index-bayonet": lambda: assemble(18, "bayonet", stops={0: 5, 1: 9}, housing="shell"),
}

if __name__ == "__main__":
    want = sys.argv[1:] or list(PROBES)
    for n in want:
        try:
            st, size = PROBES[n]()
            ink.save(T, n, st, size=size, params={"probe": n})
            print("ok", n, len(st))
        except FileExistsError:
            print("exists", n)
