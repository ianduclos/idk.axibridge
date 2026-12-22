"""mechanism, Fable, probes 1: differences of kind. Bare.
Run: .local/gesture/.venv/bin/python tools/matter/mechanism_f_p1.py [names...]
"""
import math
import sys

import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

sys.path.insert(0, "tools/matter")
import ink  # noqa: E402
from mechanism_f_lib import *  # noqa: E402,F403

T = "mechanism"


def grashof(rng):
    """A crank-rocker that turns all the way round."""
    for _ in range(500):
        a = rng.uniform(12, 26)
        d = rng.uniform(50, 95)
        b = rng.uniform(45, 100)
        c = rng.uniform(35, 80)
        L = sorted([a, b, c, d])
        if L[0] == a and L[0] + L[3] < L[1] + L[2] - 4:
            return a, b, c, d
    raise RuntimeError


def trace(A, D, a, b, c, uv, n=360, sign=1):
    P = [[] for _ in uv]
    for th in np.linspace(0, 2 * math.pi, n, endpoint=False):
        r = fourbar(A, D, a, b, c, th, sign)
        if r is None:
            continue
        for k, (u, v) in enumerate(uv):
            P[k].append(on_coupler(r[0], r[1], u, v))
    return [np.array(p + p[:1]) for p in P]


# 1. a plate whose slots are exactly where the pins of a linkage go. Plate only.
def slotplate(seed, with_links=False, hidden=True):
    rng = np.random.default_rng(seed)
    a, b, c, d = grashof(rng)
    A, D = np.array([0.0, 0.0]), np.array([d, 0.0])
    uv = [(rng.uniform(-0.3, 1.3), rng.uniform(-0.9, 0.9)) for _ in range(int(rng.integers(2, 5)))]
    paths = trace(A, D, a, b, c, uv)
    pin = 2.0
    slots = unary_union([LineString(p).buffer(pin + 0.5, RES) for p in paths])
    plate = unary_union([slots, circle(A, 6), circle(D, 6)]).convex_hull.buffer(9, RES)
    plate = plate.difference(slots).difference(circle(A, 1.6)).difference(circle(D, 1.6))
    sc = Scene()
    sc.add(plate, z=0, w=0.45)
    if with_links:
        th = rng.uniform(0, 2 * math.pi)
        B, C = fourbar(A, D, a, b, c, th)
        P = [on_coupler(B, C, u, v) for u, v in uv]
        coup = unary_union([stadium(B, C, 3.6)] + [stadium(B, p, 3.0) for p in P] + [stadium(C, p, 3.0) for p in P])
        coup = coup.buffer(1.5).buffer(-1.5)
        sc.add(bar(A, B, 3.6, 1.2), z=2)
        sc.add(bar(D, C, 3.6, 1.2), z=2)
        sc.add(coup, z=3)
        for p in [A, B, C, D] + P:
            sc.add(circle(p, pin), z=5, w=0.3)
    return fit(sc.render(hidden=hidden)), (300, 218)


# 2. one linkage, every position at once.
def phantom(seed, n=9, style="solid"):
    rng = np.random.default_rng(seed)
    a, b, c, d = grashof(rng)
    A, D = np.array([0.0, 0.0]), np.array([d, 0.0])
    uv = (rng.uniform(0.2, 1.4), rng.uniform(-0.8, 0.8))
    out = []
    th0 = rng.uniform(0, 2 * math.pi)
    for k in range(n):
        th = th0 + 2 * math.pi * k / n
        B, C = fourbar(A, D, a, b, c, th)
        P = on_coupler(B, C, *uv)
        sc = Scene()
        sc.add(bar(A, B, 3.2, 1.1), z=1, w=0.4 if k == 0 else 0.2)
        sc.add(bar(D, C, 3.2, 1.1), z=1, w=0.4 if k == 0 else 0.2)
        coup = poly([B, C, P]).buffer(3.2, RES)
        for q in (B, C, P):
            coup = coup.difference(circle(q, 1.1))
        sc.add(coup, z=2, w=0.4 if k == 0 else 0.2)
        st = sc.render(hidden=False)
        if k and style == "chain":
            st = [{"p": dd, "w": 0.2} for s in st for dd in dash(s["p"], (7, 1, 1, 1, 1, 1))]
        out += st
    return fit(out), (300, 218)


def key_shape(rng):
    """A tongue: steps narrowing to the tip, one hook on one side."""
    n = int(rng.integers(2, 5))
    xs = np.concatenate([[0], np.cumsum(rng.uniform(8, 22, n))])
    hs = np.sort(rng.uniform(4, 16, n))[::-1]
    up, dn = [], []
    for i in range(n):
        up += [(xs[i], -hs[i]), (xs[i + 1], -hs[i])]
        dn += [(xs[i], hs[i] * rng.uniform(0.5, 1.0)), (xs[i + 1], hs[i] * rng.uniform(0.5, 1.0))]
    k = Polygon([(-30, -hs[0]), *up, *dn[::-1], (-30, dn[0][1])])
    # hook: a lug on the tip section that only clears after a turn
    j = n - 1
    lug = rrect((xs[j] + xs[j + 1]) / 2, -hs[j] - 3, (xs[j + 1] - xs[j]) * 0.5, 9, 0, 1.0)
    return unary_union([k, lug]).buffer(0.8, RES).buffer(-0.8, RES), xs[-1], hs[0]


# 3. key and its housing; the cavity is everything the key passes through on its way in.
def bayonet(seed, pose=0.5, turn=None):
    rng = np.random.default_rng(seed)
    K, tip, h0 = key_shape(rng)
    turn = rng.uniform(18, 50) * rng.choice([-1, 1]) if turn is None else turn
    piv = (tip * rng.uniform(0.3, 0.7), rng.uniform(-3, 3))
    travel = tip + 14

    def at(t):  # t 0 = locked, 1 = out
        if t < 0.4:
            return rot(K, turn * (t / 0.4), piv)
        return mov(rot(K, turn, piv), -travel * (t - 0.4) / 0.6 * math.cos(math.radians(turn)),
                   -travel * (t - 0.4) / 0.6 * math.sin(math.radians(turn)))

    sweep = unary_union([at(t) for t in np.linspace(0, 1, 90)]).buffer(0.7, RES)
    body = rrect(tip * 0.5 + 2, 0, tip + 26, 78, 0, 5)
    house = body.difference(sweep)
    if house.geom_type == "MultiPolygon":
        house = unary_union([g for g in house.geoms if g.area > 30])
    sc = Scene()
    sc.add(house, z=0, w=0.45)
    k = at(pose)
    sc.add(k, z=1, w=0.4)
    return fit(sc.render()), (300, 218)


# 4. repair: a broken bar, sistered. Side elevation, hidden lines by the book.
def repair(seed):
    rng = np.random.default_rng(seed)
    L, h = 230, rng.uniform(9, 14)
    xb = rng.uniform(-25, 25)
    jag = [(xb + rng.uniform(-5, 5), y) for y in np.linspace(-h, h, int(rng.integers(4, 8)))]
    left = Polygon([(-L / 2, -h / 2), *[(x, y / 2) for x, y in jag], (-L / 2, h / 2)])
    right = Polygon([(L / 2, -h / 2), *[(x + 1.2, y / 2) for x, y in jag], (L / 2, h / 2)])
    kink = rng.uniform(-5, 5)
    right = rot(right, kink, (xb, 0))
    sc = Scene()
    sc.add(left, z=1)
    sc.add(right, z=1)
    n = int(rng.integers(1, 4))
    for i in range(n):
        w = rng.uniform(50, 120)
        cx = xb + rng.uniform(-15, 15)
        side = -1 if i % 2 == 0 else 1
        t = rng.uniform(2.5, 4.5)
        ang = kink / 2 + rng.uniform(-1.5, 1.5)
        pl = rrect(cx, side * (h / 2 + t / 2 + 0.3), w, t, 0, 0.4)
        pl = rot(pl, ang, (xb, 0))
        sc.add(pl, z=2 + i)
        # through bolts: shank hidden inside bar, head and nut proud
        for bx in np.linspace(cx - w / 2 + 7, cx + w / 2 - 7, int(rng.integers(2, 5))):
            if abs(bx - xb) < 7:
                continue
            sh = rot(rrect(bx, 0, 2.6, h + 2 * t + 9, 0, 0), ang, (xb, 0))
            sc.add(sh, z=0, w=0.3)
            hd = rot(rrect(bx, side * (h / 2 + t + 1.8), 6.5, 3.2, 0, 0.3), ang, (xb, 0))
            sc.add(hd, z=6, w=0.35)
            nut = rot(rrect(bx, -side * (h / 2 + 2.0), 5.6, 3.6, 0, 0.2), ang, (xb, 0))
            sc.add(nut, z=6, w=0.35)
    return fit(sc.render(), margin=22), (300, 218)


# 5. housings around housings, end view. Each layer holds the one inside by a different rule.
def nest(seed, depth=None):
    rng = np.random.default_rng(seed)
    depth = int(rng.integers(4, 8)) if depth is None else depth
    c = np.array([0.0, 0.0])
    r = rng.uniform(4, 7)
    sc = Scene()
    inner = circle(c, r)
    sc.add(inner, z=100, w=0.4)
    sc.extend(cross(c, r * 0.7))
    z = 99
    for i in range(depth):
        kind = rng.choice(["ring", "split", "ecc", "hex", "block", "key"])
        t = rng.uniform(2.5, 6)
        hole = inner.buffer(0.35, RES)  # the fit
        if kind == "ring":
            outer = circle(c, r + t)
        elif kind == "ecc":
            e = rng.uniform(0.3, 0.8) * t
            a = rng.uniform(0, 2 * math.pi)
            c = c + e * np.array([math.cos(a), math.sin(a)])
            t += e
            outer = circle(c, r + t)
        elif kind == "hex":
            n = int(rng.choice([4, 6, 8]))
            t += r * (1 / math.cos(math.pi / n) - 1) * 0.3
            outer = ngon(c, (r + t) / math.cos(math.pi / n), n, rng.uniform(0, 90))
        elif kind == "block":
            w, h = 2 * (r + t) + rng.uniform(4, 30), 2 * (r + t) + rng.uniform(0, 8)
            a = rng.choice([0, 90, 45, 30])
            outer = rrect(c[0], c[1], w, h, a, rng.uniform(0, 3))
            # bolts in the long ends
            ar = math.radians(a)
            for s in (-1, 1):
                q = c + s * (w / 2 - 4) * np.array([math.cos(ar), math.sin(ar)])
                if (w / 2 - 4) > r + 4:
                    outer = outer.difference(circle(q, 1.5))
            t = max(w, h) / 2 - r
        elif kind == "split":
            a = rng.uniform(0, 360)
            ar = math.radians(a)
            u = np.array([math.cos(ar), math.sin(ar)])
            n = np.array([-u[1], u[0]])
            ear = stadium(c + u * r, c + u * (r + t + 9), 4.2)
            outer = unary_union([circle(c, r + t), ear])
            slit = stadium(c, c + u * (r + t + 20), 0.7)
            outer = outer.difference(slit)
            bolt = stadium(c + u * (r + t + 5) - n * 6, c + u * (r + t + 5) + n * 6, 1.3)
            sc.add(bolt, z=z - 0.5, w=0.3)
            t += 13
        else:  # key
            outer = circle(c, r + t)
            a = rng.uniform(0, 360)
            kw = rrect(c[0] + r, c[1], 3.5, 3.0, 0, 0)
            kw = rot(kw, a, c)
            hole = unary_union([hole, kw])
            sc.add(kw.buffer(-0.25), z=z + 0.5, w=0.3)
        part = outer.difference(hole)
        if part.geom_type == "MultiPolygon":
            part = max(part.geoms, key=lambda g: g.area)
        sc.add(part, z=z, w=0.4)
        inner = outer if kind != "split" else unary_union([outer, circle(c, r + 1)])
        r = r + t
        z -= 1
    return fit(sc.render(), margin=20), (300, 218)


PROBES = {
    "f-01-slotplate": lambda: slotplate(1),
    "f-02-slotplate": lambda: slotplate(2),
    "f-03-slotplate-links": lambda: slotplate(1, with_links=True),
    "f-04-slotplate-links": lambda: slotplate(3, with_links=True, hidden=False),
    "f-05-phantom": lambda: phantom(1),
    "f-06-phantom-chain": lambda: phantom(2, n=6, style="chain"),
    "f-07-bayonet": lambda: bayonet(1),
    "f-08-bayonet": lambda: bayonet(2, pose=0.9),
    "f-09-bayonet-locked": lambda: bayonet(3, pose=0.0),
    "f-10-repair": lambda: repair(1),
    "f-11-repair": lambda: repair(2),
    "f-12-nest": lambda: nest(1),
    "f-13-nest": lambda: nest(2),
    "f-14-nest": lambda: nest(4, depth=9),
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
