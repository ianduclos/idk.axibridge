"""a, question 10: one corner as large as the sheet, two honest readings (it comes out, it goes in). Each reader writes only on what it believes to be near."""
from r15_misread_a5 import *
def corner(): return Graph(boxes([((245, 212), (128, 108, 92), rot(.66, .58, .22)), ((498, 118), (30, 62, 24), rot(.5, .8, -.5))]))
def near(G, r, keep, soft=0.):
    "every region cut to the part that lies nearer than the given share of the thing it belongs to"
    z = r.depth(steep=1.1, bend=1.4, far=900, paper=False); P = {}
    comp = unary_union(G.R); comp = list(getattr(comp, "geoms", [comp]))
    for c in comp:
        ids = [i for i, q in enumerate(G.R) if c.contains(q.representative_point())]; v = np.concatenate([A(G.R[i].exterior.coords) @ z[i, :2] + z[i, 2] for i in ids]); t = v.max() - keep * (v.max() - v.min())
        for i in ids:
            a, b, e = z[i]; g = np.hypot(a, b); q = G.R[i]
            if g < 1e-3: P[i] = q if e > t else shapely.Polygon(); continue
            n = A([a, b]) / g; u = A([-n[1], n[0]]); m = n * (t - e) / g; P[i] = q.intersection(shapely.Polygon([m - u * 2e3, m + u * 2e3, m + u * 2e3 + n * 2e3, m - u * 2e3 + n * 2e3]))
    return z, {i: p for i, p in P.items() if p.area > 5}
def corners():
    G = corner(); O = G.read(like=OUT_); I = G.read(like=lambda k, i, a: (-8 if a == "-" else 4) if -1 not in G.side[k, i] else 0., sheet=0); S = []
    zi, Pi = near(G, I, .55); zo, Po = near(G, O, .6)
    for i, q in Pi.items(): S += pen(written(q, bent(zi, i, (1, .2), .8), 8.5, ACTS["latch"], 9, .8, lambda x, y: np.clip((np.hypot(x - 232, y - 200) - 110) / 110, .0, .7)), 1., "#D8604A")
    for i, q in Po.items(): S += pen(written(q, bent(zo, i, (.15, 1), .8), 4.6, ACTS["crook"], 3.8, .85, lambda x, y: np.clip(1 - np.hypot(x - 232, y - 200) / 90, 0, .9)), .4, K)
    return S
if __name__ == "__main__": S = corners(); look("a10", S); look("a10-c", S, box=(120, 40, 150, 105)); look("a10-d", S, box=(280, 230, 130, 91))
