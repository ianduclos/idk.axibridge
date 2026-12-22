"""solids / hull: the solid that is demanded by outlines which know nothing of each other. every ridge has a reason you cannot see."""
import os; os.environ["NUMBA_NUM_THREADS"] = "1"
from solids_sewn import *
def frame(n):
    n = np.asarray(n, float) / np.linalg.norm(n); u = np.cross(n, [.3, .9, .2]); u /= np.linalg.norm(u); return np.stack([u, np.cross(n, u), n], 1)
def notch(r):   # an outline with one or two bites and a tongue
    g = Polygon(scaled(rough(r, 6, .75, 1.), 3.)).buffer(0)
    for _ in range(int(r.integers(1, 4))):
        p = np.array(g.exterior.interpolate(r.uniform(0, g.length)).coords[0]); w, h = r.uniform(.15, .5), r.uniform(.5, 1.4); b = shapely.affinity.rotate(shapely.box(p[0] - w / 2, p[1] - h / 2, p[0] + w / 2, p[1] + h / 2), r.uniform(0, 180)); g2 = g.difference(b) if r.random() < .75 else g.union(b); g = max(getattr(g2, "geoms", [g2]), key=lambda q: q.area)
    return np.array(Polygon(g.exterior).simplify(.02).exterior.coords)[:-1]
def hull(r, n=3, skew=.35):
    ax = np.eye(3) + r.normal(size=(3, 3)) * skew; s = None
    for i in range(n): e = poly(notch(r), 3.).at([0, 0, 0], frame(ax[i % 3])); s = e if s is None else s & e
    return s
S = (300, 218)
def pic(node, r, n=110, hidden=.0, k=78, R=None):
    b = Solid(node, 1.45, n); cr = b.creases(); R = rrot(r) if R is None else R; q = b.moved(R); X = q.v; m = (X[:, :2].max(0) + X[:, :2].min(0)) / 2; k = min(300 / np.ptp(X[:, 0]), 218 / np.ptp(X[:, 1])) * .78; at = np.array([150 - m[0] * k, 109 - m[1] * k, 0]); q.v = X * k + at; H = Hits(q, S, .3); o = []
    for ps, w in (([c @ R.T * k + at for c in cr], .34), (q.silhouette([0, 0, 1]), .42)):
        for p in ps:
            p = resample(p, .5)
            if len(p) < 4: continue
            for l, z in runs(p, np.minimum(med(behind(H, p, 1.), 3), 2)):
                if len(z) > 4 and (l == 0 or (hidden and l == 1)): o += st([z], w if l == 0 else hidden)
    return o
def h1(r): return pic(hull(r), r)
def h2(r): return pic(hull(r).shell(.06) - box(3, 3, 3).at([0, 0, 3.3], rrot(r)), r, 130)
def h3(r): return pic(hull(r, 4, .8), r, hidden=.15)
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); f, sd = nm.split("-"); r = np.random.default_rng(int(sd))
        try: o = globals()[f](r); save("solids", "o-" + nm, crop(o, S), S, int(sd), {"probe": f}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
