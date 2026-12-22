"""exceptions2, the piece Fable carries: sweep.
Give it a shape and a list of stages (turn about a point, slide along itself, shift sideways) and it returns
everything the shape covers on the way: exactly, or only at a number of resting places.

    stages = [("turn", 40, (0, 0)), ("slide", 30)]
    Ms = [pose(stages, t) for t in path_ts(stages, stops=0)]
    covered = sweep(shape, Ms, exact=True)
"""
import math

import numpy as np
from shapely.affinity import affine_transform
from shapely.geometry import Polygon
from shapely.ops import unary_union


def T(dx, dy):
    return np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1.0]])


def R(deg, p=(0, 0)):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return T(p[0], p[1]) @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]]) @ T(-p[0], -p[1])


def ap(g, M):
    return affine_transform(g, [M[0, 0], M[0, 1], M[1, 0], M[1, 1], M[0, 2], M[1, 2]])


def pt(M, p):
    return (M @ np.array([p[0], p[1], 1.0]))[:2]


def polys(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [h for h in getattr(g, "geoms", []) if h.geom_type == "Polygon" and not h.is_empty]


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
