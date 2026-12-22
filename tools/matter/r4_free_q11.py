"""Q11: the page is the territory. In book order each land begins at a corner of an earlier land (many of the deeds do begin
'at so-and-so's corner'). The earlier claim outranks: a later line stops where it meets land already taken. The side that was
never measured is left open. Then: what is left over, shut in between claims, is nobody's."""
import sys, json; sys.path.insert(0, "tools/matter")
import numpy as np
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
from ink import save
from r4_free_q07 import chained
D = json.load(open(".local/matter/out/r4-free/work/deeds.json")); D[17]["calls"][2][0] *= -1    # the wrong word put right
W = [np.vstack([[0, 0], np.cumsum(np.array(d["calls"]), 0)]) for d in D]
def poly(w): return Polygon(w).buffer(0)
def settle():
    placed, taken = [], None
    for i, w in enumerate(W):
        P = poly(w)
        if P.area < 1500: continue
        if taken is None: placed.append((i, w, P)); taken = P; continue
        best = None; c0 = np.array(taken.centroid.coords[0])
        for _, q, _ in placed:
            for v in q:
                p = w+v; Q = poly(p); s = Q.intersection(taken).area/Q.area; d = np.hypot(*(np.array(Q.centroid.coords[0])-c0))
                cost = s+d/2600.
                if best is None or cost < best[0]: best = (cost, p, Q, s)
        placed.append((i, best[1], best[2])); taken = taken.union(best[2])
    return placed, taken
def visible(placed):
    """each measured course, minus what lies inside earlier land"""
    out, T = [], None
    for i, p, P in placed:
        for a, b in zip(p[:-1], p[1:]):
            g = LineString([a, b]); g = g if T is None else g.difference(T.buffer(-.8))
            for s in getattr(g, "geoms", [g]):
                if not s.is_empty and s.length > 1: out.append(np.array(s.coords))
        T = P if T is None else T.union(P)
    return out
if __name__ == "__main__":
    pl, T = settle(); claimed = sum(P.area for _, _, P in pl); print(len(pl), "lands; claimed acres", round(claimed/160), "ground covered", round(T.area/160))
    T2 = T.buffer(.05); holes = [Polygon(r) for g in getattr(T2, "geoms", [T2]) for r in g.interiors]; holes = [h for h in holes if h.area > 30]
    print("shut-in pockets of nobody's land", len(holes), "acres", [round(h.area/160, 1) for h in sorted(holes, key=lambda h: -h.area)])
    x0, y0, x1, y1 = T.bounds; k = 1.15; M = 60; lo = np.array([x0, y0]); sz = ((x1-x0)*k+2*M, (y1-y0)*k+2*M); print("sheet", sz, "taken share", round(T.area*k*k/sz[0]/sz[1], 2))
    st = []
    for s in visible(pl): st += [(q-lo)*k+M for q in chained(s, k, gap=1.7)]
    save("r4-free", "q11-first-come", st, size=sz, px=3200, pen=.5, params={"order": [i for i, _, _ in pl], "mm_per_pole": k})
