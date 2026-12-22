"""mechanism: clearance.

A part is given a way to move: turn, slide, shift, in stages. Whatever it passes through is taken
out of the part that holds it. No socket, slot or mouth is designed; each is what a motion left.
If the motion only has resting places, every stop leaves its own notch. Then the part is drawn
where it rests, or pushed past its stop, or pulled out, or left out altogether.

  .local/gesture/.venv/bin/python tools/matter/mechanism_gen.py --seed 1 --count 12 --set stock=block --set absent=all
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np
from shapely.affinity import affine_transform
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).parent))

SIZE = (300, 218)
FAR = 520.0
TONGUES = ["ball", "tooth", "square", "cam", "tee", "hook", "dovetail", "fork", "key"]
MOTIONS = ["turn", "slide", "latch", "bayonet", "gate", "twoturn"]

PARAMS = {
    "stock": dict(default="any", choices=["any", "bar", "block"],
                  help="What holds the moving parts: a bar with a head that runs off the sheet, or one block they all enter."),
    "parts": dict(default=0, min=0, max=5,
                  help="How many parts move: along a bar they hang one from the next, in a block each has its own passage; 0 lets the seed choose."),
    "absent": dict(default="any", choices=["any", "none", "some", "all"],
                   help="Which moving parts are left out of the drawing, so that only the room they needed is seen."),
    "motion": dict(default="any", choices=["any"] + MOTIONS,
                   help="How a part moves: turn in place, slide, swing like a latch, turn then draw out, slide-shift-slide, or turn twice."),
    "tongue": dict(default="any", choices=["any"] + TONGUES,
                   help="The shape of the end that is held."),
    "stops": dict(default=-1, min=-1, max=13,
                  help="Resting places along a motion: 0 is a free motion and a smooth room, more leave one notch each; -1 lets the seed choose."),
    "error": dict(default="any", choices=["any", "none", "past", "pulled", "other"],
                  help="How a part sits wrong: forced past its stop, pulled out of its room, or in a room that was cut for another."),
    "wall": dict(default=0.0, min=0.0, max=14.0,
                 help="Thickness of metal kept round a room; in a block, above 0 the block becomes a thin case round its passages; 0 lets the seed choose."),
    "hand": dict(default=0.6, min=0.0, max=2.0,
                 help="How much the straight edges are ruled one by one, a hair past their corners; 0 is machine-clean with small fillets."),
    "near": dict(default=0.0, min=0.0, max=4.0,
                 help="How close the eye is; 0 lets the seed choose, large values leave only a part of one joint on the sheet."),
}


# ---------------------------------------------------------------- small geometry
def T(dx, dy):
    return np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1.0]])


def R(deg, p=(0, 0)):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return T(p[0], p[1]) @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]]) @ T(-p[0], -p[1])


def S(k):
    return np.diag([k, k, 1.0])


def ap(g, M):
    return affine_transform(g, [M[0, 0], M[0, 1], M[1, 0], M[1, 1], M[0, 2], M[1, 2]])


def pt(M, p):
    return (M @ np.array([p[0], p[1], 1.0]))[:2]


def disc(c, r, res=16):
    return Point(c).buffer(r, res)


def polys(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [h for h in getattr(g, "geoms", []) if h.geom_type == "Polygon" and not h.is_empty]


def big(g, least=8.0):
    return unary_union([p for p in polys(g) if p.area > least])


def fillet(g, r):
    return g.buffer(-r, 12).buffer(2 * r, 12).buffer(-r, 12) if r > 0 else g


# ---------------------------------------------------------------- tongues
def tongue(rng, kind, s):
    """The held end, round the origin; its bar leaves along +x. Returns shape and how far it reaches back."""
    if kind == "ball":
        return disc((0, 0), s), s
    if kind == "tooth":
        a = rng.uniform(100, 260)
        return unary_union([disc((0, 0), s), ap(box(s - 1, -1.4, s + rng.uniform(1.8, 3.6), 1.4), R(a))]), s + 3
    if kind == "square":
        return box(-s, -s, s, s), s * 1.4
    if kind == "cam":
        e = s * rng.uniform(0.35, 0.7)
        return disc((-e, 0), s), s + e
    if kind == "tee":
        w = s * rng.uniform(1.4, 2.2)
        return box(-s * 0.55, -w, s * 0.55, w), s
    if kind == "hook":
        sd = rng.choice([-1, 1])
        return unary_union([box(-s * 1.2, -s * 0.5, 0.2, s * 0.5),
                            box(-s * 1.2, min(0, sd * s * 2.1), -s * 0.2, max(0, sd * s * 2.1))]), s * 1.2
    if kind == "dovetail":
        return Polygon([(0.2, -s * 0.5), (-s * 1.5, -s * 1.3), (-s * 1.5, s * 1.3), (0.2, s * 0.5)]), s * 1.5
    if kind == "fork":
        return box(-s * 2.2, -s * 1.25, 0.2, s * 1.25).difference(box(-s * 2.4, -s * 0.5, -s * 0.7, s * 0.5)), s * 2.2
    # key: a stem with lugs
    Lk = rng.uniform(24, 46) * s / 6.2
    h = s * rng.uniform(0.5, 0.8)
    parts = [box(-Lk, -h, 0.2, h)]
    for _ in range(int(rng.integers(1, 4))):
        w = rng.uniform(4, 11) * s / 6.2
        x = -rng.uniform(w, Lk)
        sd = rng.choice([-1, 1])
        d = h + rng.uniform(4, 13) * s / 6.2
        parts.append(box(x, min(0, sd * d), x + w, max(0, sd * d)))
    if rng.random() < 0.35:
        r = h * rng.uniform(1.4, 2.0)
        parts.append(disc((-Lk, 0), r))
    return unary_union(parts), Lk


def make_motion(rng, kind, reach, s):
    """Stages, in the part's own frame: ('turn', degrees, pivot) | ('slide', mm along itself) | ('shift', mm sideways).
    pre: a turn that sets where the path begins."""
    sg = rng.choice([-1, 1])
    if kind == "turn":
        lo, hi = -rng.uniform(15, 100), rng.uniform(15, 100)
        return [("turn", hi - lo, (0.0, 0.0))], lo
    if kind == "slide":
        return [("slide", rng.uniform(12, 34))], rng.uniform(-50, 50)
    if kind == "latch":
        return [("turn", sg * rng.uniform(30, 95), (rng.uniform(8, 22), rng.uniform(-2, 2)))], rng.uniform(-30, 30)
    piv = (-reach * rng.uniform(0.0, 0.8), rng.uniform(-3, 3))
    if kind == "bayonet":
        return [("turn", sg * rng.uniform(20, 70), piv), ("slide", reach + s + 8)], rng.uniform(-40, 40)
    if kind == "gate":
        return [("slide", reach * rng.uniform(0.3, 0.6) + 4), ("shift", sg * rng.uniform(8, 20)),
                ("slide", reach * 0.7 + 8)], rng.uniform(-40, 40)
    return [("turn", sg * rng.uniform(15, 40), piv), ("slide", reach * rng.uniform(0.3, 0.5) + 3),
            ("turn", -sg * rng.uniform(20, 60), (rng.uniform(4, 16), rng.uniform(-5, 5))),
            ("slide", reach * 0.7 + 8)], rng.uniform(-40, 40)


def stage_M(st, f):
    if st[0] == "turn":
        return R(st[1] * f, st[2])
    if st[0] == "slide":
        return T(st[1] * f, 0)
    return T(0, st[1] * f)


def pose(stages, t):
    """t in [0, len(stages)]; values below 0 push the first stage backwards."""
    M = np.eye(3)
    for i, st in enumerate(stages):
        f = t - i
        f = min(1.0, f) if i else min(1.0, f)
        if i and f <= 0:
            break
        if i == 0 and t < 0:
            return stage_M(st, t)
        M = M @ stage_M(st, max(0.0, f))
    return M


def path_ts(stages, stops):
    ts = [0.0]
    for i, st in enumerate(stages):
        n = stops if stops else (max(2, int(math.ceil(abs(st[1]) / 2.0))) if st[0] == "turn" else 1)
        ts += list(i + np.linspace(0, 1, n + 1)[1:])
    return ts


def sweep(g, Ms, exact=True):
    """Everything g covers as it passes through the poses Ms. Exact between poses when asked."""
    g = max(polys(g), key=lambda p: p.area).simplify(0.02)
    K = [ap(g, M) for M in Ms]
    out = list(K)
    if exact:
        rings = [np.asarray(r.coords) for r in [g.exterior, *g.interiors]]
        for A, B in zip(Ms[:-1], Ms[1:]):
            for c in rings:
                a = (np.c_[c, np.ones(len(c))] @ A.T)[:, :2]
                b = (np.c_[c, np.ones(len(c))] @ B.T)[:, :2]
                for i in range(len(c) - 1):
                    q = Polygon([a[i], a[i + 1], b[i + 1], b[i]]).convex_hull
                    if q.geom_type == "Polygon" and q.area > 1e-6:
                        out.append(q)
    return unary_union(out)


# ---------------------------------------------------------------- the hand
def split_corners(p, deg=24.0):
    p = np.asarray(p, float)
    closed = np.hypot(*(p[0] - p[-1])) < 1e-6
    d = np.diff(p, axis=0)
    a = np.arctan2(d[:, 1], d[:, 0])
    if closed:
        turn = np.abs((np.diff(np.r_[a, a[0]]) + np.pi) % (2 * np.pi) - np.pi)
        idx = np.where(turn > math.radians(deg))[0] + 1  # vertex index after segment i
        if len(idx) == 0:
            return [p]
        q = p[:-1]
        n = len(q)
        idx = [int(i % n) for i in idx]
        idx = sorted(set(idx))
        out = []
        for u, v in zip(idx, idx[1:] + [idx[0] + n]):
            out.append(np.array([q[k % n] for k in range(u, v + 1)]))
        return out
    turn = np.abs((np.diff(a) + np.pi) % (2 * np.pi) - np.pi)
    idx = [0] + list(np.where(turn > math.radians(deg))[0] + 1) + [len(p) - 1]
    return [p[u:v + 1] for u, v in zip(idx[:-1], idx[1:]) if v > u]


def ruled(rng, p, amount):
    """A straight edge is ruled a hair past its corners and a hair off true. Curves are left alone."""
    L = np.hypot(*np.diff(p, axis=0).T).sum()
    chord = np.hypot(*(p[-1] - p[0]))
    if L < 1.5 or chord < 0.9995 * L:
        return p
    u = (p[-1] - p[0]) / chord
    n = np.array([-u[1], u[0]])
    o = np.clip(rng.normal(0.32, 0.26, 2) * amount, -0.1, 1.3)
    e = rng.normal(0, 0.05 * amount, 2)
    return np.array([p[0] - u * o[0] + n * e[0], p[-1] + u * o[1] + n * e[1]])


# ---------------------------------------------------------------- build
def choose(rng, q):
    c = {}
    c["stock"] = q["stock"] if q["stock"] != "any" else str(rng.choice(["bar", "block"], p=[0.5, 0.5]))
    n = int(q["parts"]) or (int(rng.choice([1, 1, 2, 3])) if c["stock"] == "bar" else int(rng.choice([1, 2, 2, 3, 3, 4])))
    c["n"] = n
    pa = [0.55, 0.2, 0.25] if c["stock"] == "bar" else [0.35, 0.25, 0.4]
    ab = q["absent"] if q["absent"] != "any" else str(rng.choice(["none", "some", "all"], p=pa))
    if ab == "all":
        gone = [True] * n
    elif ab == "some":
        gone = [bool(rng.random() < 0.5) for _ in range(n)]
        gone[int(rng.integers(n))] = True
    else:
        gone = [False] * n
    if c["stock"] == "bar" and ab != "none":   # along a bar, losing a part loses all that hang from it
        k = gone.index(True)
        gone = [i >= k for i in range(n)] if rng.random() < 0.6 else gone
    c["gone"] = gone
    c["error"] = q["error"] if q["error"] != "any" else str(rng.choice(["none", "past", "pulled", "other"], p=[0.5, 0.2, 0.15, 0.15]))
    c["stops"] = int(q["stops"]) if int(q["stops"]) >= 0 else int(rng.choice([0, 0, 0, 0, 0, 3, 5, 7, 9]))
    return c


def make_part(rng, q, c, in_block):
    kind = q["tongue"] if q["tongue"] != "any" else str(rng.choice(TONGUES))
    mk = q["motion"]
    if mk == "any":
        if kind in ("ball", "tooth", "square", "cam"):
            mk = str(rng.choice(["turn", "turn", "turn", "latch", "slide", "bayonet"]))
        else:
            mk = str(rng.choice(MOTIONS))
        if in_block and mk == "turn" and rng.random() < 0.5:
            mk = str(rng.choice(["bayonet", "latch", "twoturn", "gate"]))
    s = rng.uniform(4.5, 8.0) * (1.5 if in_block else 1.0)
    tg, reach = tongue(rng, kind, s)
    hb = min(rng.uniform(2.4, 5.5), s * 0.9)
    stages, pre = make_motion(rng, mk, reach, s)
    other = None
    if c["error"] == "other":
        k2 = str(rng.choice([k for k in TONGUES if k != kind]))
        other, _ = tongue(rng, k2, s * rng.uniform(0.8, 1.15))
    return dict(kind=kind, motion=mk, s=s, tongue=tg, reach=reach, hb=hb, stages=stages, pre=pre, other=other,
                L=rng.uniform(46, 90), mount=0.0, collar=rng.random() < 0.35, cx=rng.uniform(0.3, 0.7))


def bar_of(p, length):
    g = [box(0, -p["hb"], length, p["hb"])]
    if p["collar"] and length < FAR:
        x = length * p["cx"]
        g.append(box(x - 2.5, -p["hb"] - 2.2, x + 2.5, p["hb"] + 2.2))
    return unary_union(g)


def cut_and_head(rng, holder, F, child_geom, child_tongue, part, c, wall, clr, head=True, empty=False):
    """Take the child's room out of the holder; before that, give the holder a head round the tongue's room."""
    ts = path_ts(part["stages"], c["stops"])
    Ms = [F @ R(part["pre"]) @ pose(part["stages"], t) for t in ts]
    exact = not c["stops"]
    room = sweep(child_geom, Ms, exact).buffer(clr, 8, join_style=2)
    if head:
        core = sweep(child_tongue, Ms, exact)
        hk = rng.choice(["case", "box", "round"], p=[0.6, 0.4, 0.0] if empty else [0.5, 0.35, 0.15])   # an empty round head is a spanner
        if hk == "case":
            h = core.buffer(wall, 8, join_style=2, mitre_limit=2.5)
        elif hk == "box":
            h = core.minimum_rotated_rectangle.buffer(wall * 0.8, join_style=2)
        else:
            cc = core.centroid
            h = disc((cc.x, cc.y), max(math.hypot(x - cc.x, y - cc.y) for x, y in core.convex_hull.exterior.coords) + wall * 0.8, 32)
        holder = unary_union([holder, h])
    return holder, room, ts


def build(seed, q):
    rng = np.random.default_rng([seed, 2942])
    c = choose(rng, q)
    n = c["n"]
    clr = 0.55
    hand = float(q["hand"])
    fr = 0.0 if hand > 0 else 0.5
    parts = [make_part(rng, q, c, c["stock"] == "block") for _ in range(n)]
    bodies = []   # (geometry in world, absent?)
    marks = []
    info = dict(c)
    info["parts"] = [(p["kind"], p["motion"]) for p in parts]

    def rest_t(p, ts):
        if c["error"] == "past" and p.get("wrong"):
            st = p["stages"][0]
            return -(rng.uniform(8, 22) / abs(st[1]) if st[0] == "turn" else rng.uniform(3, 8) / abs(st[1]))
        N = len(p["stages"])
        if c["stops"]:
            return float(rng.choice([t for t in ts if t <= (1 if N > 1 else N)]))
        return float(rng.uniform(0, 1 if N > 1 else N)) if rng.random() < 0.7 else 0.0

    wrong = int(rng.integers(n))
    for i, p in enumerate(parts):
        p["wrong"] = (i == wrong) or rng.random() < 0.35

    if c["stock"] == "bar":
        wall = float(q["wall"]) or rng.uniform(3.5, 7.0)
        # geometry from the tip backwards, so a holder's room knows what its part carries
        geo = [None] * n
        tg = [None] * n
        Fs = [None] * n
        tss = [None] * n
        for i in range(n - 1, -1, -1):
            p = parts[i]
            last = i == n - 1
            g = unary_union([p["tongue"], bar_of(p, FAR if last else p["L"])])
            if not last:
                ch = parts[i + 1]
                F = T(p["L"], 0)
                Fs[i + 1] = F
                cg = geo[i + 1] if ch["other"] is None else unary_union([ch["other"], bar_of(ch, FAR)])
                g, room, tss[i + 1] = cut_and_head(rng, g, F, cg, ch["other"] or ch["tongue"], ch, c, wall, clr, empty=c["gone"][i + 1])
                g = big(fillet(g, fr).difference(room))
            else:
                g = fillet(g, fr)
            geo[i] = g
            tg[i] = p["tongue"]
        root = box(-FAR, -parts[0]["hb"] * rng.uniform(1.0, 1.6), 0, parts[0]["hb"] * rng.uniform(1.0, 1.6))
        p0 = parts[0]
        cg = geo[0] if p0["other"] is None else unary_union([p0["other"], bar_of(p0, FAR)])
        root, room, tss[0] = cut_and_head(rng, root, np.eye(3), cg, p0["other"] or p0["tongue"], p0, c, wall, clr, empty=c["gone"][0])
        root = big(fillet(root, fr).difference(room))
        Fs[0] = np.eye(3)
        best = None
        for _ in range(30):
            W = np.eye(3)
            placed, mk, centres = [root], [], []
            for i, p in enumerate(parts):
                t = rest_t(p, tss[i])
                base = W @ Fs[i] @ R(p["pre"])
                M = base @ pose(p["stages"], t)
                if c["error"] == "pulled" and p["wrong"]:
                    M = M @ T(rng.uniform(3, 9), 0)
                Mp = np.eye(3)
                for k, st in enumerate(p["stages"]):
                    if st[0] == "turn" and not (c["gone"][i] and k):
                        mk.append((pt(base @ Mp, st[2]), i))
                    Mp = Mp @ stage_M(st, 1.0)
                if i == 0 or not c["gone"][i - 1]:
                    centres.append(pt(base, (0, 0)))
                placed.append(ap(geo[i], M))
                W = M
            bad = sum(placed[a].intersection(placed[b]).area for a in range(len(placed)) for b in range(a + 2, len(placed)))
            if best is None or bad < best[0]:
                best = (bad, placed, mk, centres)
            if bad < 1:
                break
        _, placed, mk, centres = best
        bodies.append((placed[0], False))
        for i in range(n):
            bodies.append((placed[i + 1], c["gone"][i]))
        marks = [m for m, _ in mk]
        focus = np.mean(centres, axis=0)
        near = float(q["near"]) or {1: 2.6, 2: 1.7, 3: 1.3}.get(n, 1.0) * rng.uniform(0.85, 1.15) * (1.55 if c["gone"][0] else 1.0)   # an empty mouth is seen from close by
        tilt = rng.uniform(-35, 35) if rng.random() < 0.8 else rng.uniform(0, 360)
    else:
        Wb, Hb = rng.uniform(140, 215), rng.uniform(95, 150)
        blockg = box(-Wb / 2, -Hb / 2, Wb / 2, Hb / 2)
        rooms, cores, placed = [], [], []
        for i, p in enumerate(parts):
            # the held end lies somewhere in the middle of the block; its bar leaves in any direction
            o = np.array([rng.uniform(-0.3, 0.3) * Wb, rng.uniform(-0.3, 0.3) * Hb])
            out = (i * 360 / n + rng.uniform(-50, 50)) if rng.random() < 0.7 else rng.choice([0, 90, 180, 270]) + rng.normal(0, 6)
            F = T(*o) @ R(out)
            g = fillet(unary_union([p["tongue"], bar_of(p, FAR)]), fr)
            cg = g if p["other"] is None else unary_union([p["other"], bar_of(p, FAR)])
            ts = path_ts(p["stages"], c["stops"])
            Ms = [F @ R(p["pre"]) @ pose(p["stages"], t) for t in ts]
            rooms.append(sweep(cg, Ms, not c["stops"]).buffer(clr, 8, join_style=2))
            cores.append(sweep(p["other"] or p["tongue"], Ms, not c["stops"]))
            base = F @ R(p["pre"])
            M = base @ pose(p["stages"], rest_t(p, ts))
            if c["error"] == "pulled" and p["wrong"]:
                M = M @ T(rng.uniform(3, 9), 0)
            Mp = np.eye(3)
            for k, st in enumerate(p["stages"]):
                if st[0] == "turn" and not (c["gone"][i] and k):
                    marks.append((pt(base @ Mp, st[2]), i))
                Mp = Mp @ stage_M(st, 1.0)
            placed.append(ap(g, M))
        wall = float(q["wall"]) or (rng.uniform(3.5, 8) if rng.random() < 0.28 else 0.0)
        if wall and len(polys(unary_union(cores).buffer(wall, 8, join_style=2, mitre_limit=2.5))) > 1:
            wall = 0.0   # cases that do not touch are only staples on a sheet
        info["case"] = bool(wall)
        keep = n
        solid = blockg
        while True:   # a block that its passages have mostly eaten loses its last part instead
            whole = fillet(unary_union(cores[:keep]).buffer(wall, 8, join_style=2, mitre_limit=2.5) if wall else blockg, fr)
            blockg = big(whole.difference(unary_union(rooms[:keep])), 14)
            if wall and len(polys(blockg)) > 1:   # a case its passages have cut to pieces: back to the block
                wall, blockg, info["case"] = 0.0, solid, False
                continue
            if keep == 1 or wall or (blockg.area > 0.4 * whole.area and len(polys(blockg)) <= 12):
                break
            keep -= 1
        info["kept"] = keep
        marks = [m for m, i in marks if i < keep]
        bodies.append((blockg, False))
        for i in range(keep):
            bodies.append((placed[i], c["gone"][i]))
        focus = np.array(blockg.centroid.coords[0]) if not blockg.is_empty else np.zeros(2)
        bw = max(blockg.bounds[2] - blockg.bounds[0], 1)
        bh = max(blockg.bounds[3] - blockg.bounds[1], 1)
        near = float(q["near"]) or min(250 / bw, 180 / bh, 1.7) * rng.uniform(0.8, 1.0)
        tilt = rng.normal(0, 5) if rng.random() < 0.7 else rng.uniform(-30, 30)

    V = T(SIZE[0] / 2 + rng.normal(0, 8), SIZE[1] / 2 + rng.normal(0, 6)) @ S(near) @ R(tilt) @ T(-focus[0], -focus[1])
    return bodies, marks, V, info, rng, near


def generate(seed, **params):
    q = {k: v["default"] for k, v in PARAMS.items()}
    q.update(params)
    bodies, marks, V, info, rng, near = build(seed, q)
    hand = float(q["hand"])
    sheet = box(0, 0, *SIZE)
    strokes = []
    for g, gone in bodies:
        if gone or g.is_empty:
            continue
        g = ap(g, V)
        for pg in polys(g):
            for ring in [pg.exterior, *pg.interiors]:
                co = np.asarray(ring.simplify(0.03).coords)
                for e in split_corners(co):
                    if hand > 0:
                        e = ruled(rng, e, hand)
                    l = LineString(e).intersection(sheet)
                    for h in ([l] if l.geom_type == "LineString" else getattr(l, "geoms", [])):
                        if h.geom_type == "LineString" and h.length > 0.3:
                            strokes.append({"p": np.asarray(h.coords), "w": 0.4})
    for m in marks:
        c = pt(V, m)
        r = 3.2 * min(near, 1.8)
        for a, b in (((-r, 0), (r, 0)), ((0, -r), (0, r))):
            l = LineString([c + a, c + b]).intersection(sheet)
            if l.geom_type == "LineString" and l.length > 0.3:
                strokes.append({"p": np.asarray(l.coords), "w": 0.18})
    generate.info = info
    return strokes, SIZE


if __name__ == "__main__":
    import ink
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--seed", type=int, default=1)
    ap_.add_argument("--count", type=int, default=1)
    ap_.add_argument("--set", action="append", default=[])
    ap_.add_argument("--prefix", default="gen")
    a = ap_.parse_args()
    kw = {}
    for s in a.set:
        k, v = s.split("=")
        d = PARAMS[k]["default"]
        kw[k] = type(d)(v)
    for s in range(a.seed, a.seed + a.count):
        st, size = generate(s, **kw)
        try:
            ink.save("mechanism", f"{a.prefix}-{s:03d}", st, size=size, seed=s, params={**kw, "chosen": generate.info})
            print("ok", s, generate.info["stock"], generate.info["parts"], generate.info["error"], generate.info["gone"])
        except FileExistsError:
            print("exists", s)
