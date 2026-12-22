"""q05 images: the drawer as it stands, and the floor of the drawer when everything is lifted out: what was shoved left scratches, what was lifted did not."""
from r4_fitting_lib import *
d = pickle.load(open(W / "q05.pkl", "rb")); t = things(); n = 27; tr = d["tr"]; S = (620, 400); M = [22, 22]; o = []
for i in range(n): o += drawn(t[d["ix"][i]], *d["x"][i], k=d["ks"][i])
save(T, "q05-drawer", [{**s, "p": s["p"] + M} for s in o], (664, 444), 6, dict(uses=420), px=3200)
# the same draws in the same order give back which thing was in the hand
r = np.random.default_rng(6); r.permutation(len(t)); r.normal(size=n); r.permutation(28); r.uniform(0, 6.283, n); w = 1 / (1 + np.arange(n)) ** 1.35; w[-8:] = 0; w /= w.sum(); hand = []
for u in range(420):
    hand.append(int(r.choice(n, p=w))); r.normal(); r.random(); r.normal(); r.normal()
assert (np.bincount(hand, minlength=n) == d["cnt"]).all(); hand = np.array(hand); o = []; tot = 0
for i in range(n):
    P = np.vstack(rings(t[d["ix"][i]]["poly"])) * d["ks"][i]; h = P[shapely.MultiPoint(P).convex_hull.exterior.coords[0:0]] if 0 else P; q = [h[np.argmax(h @ [np.cos(a), np.sin(a)])] for a in np.linspace(0, 2 * np.pi, 6)[:5] + .4]   # it rests on five burrs
    for z in q:
        run = []
        for u in range(421):
            x = tr[u, i]; run.append(rot(x[2]) @ z + x[:2])
            if u < 420 and hand[u] == i or u == 420:
                p = np.array(run); L = np.linalg.norm(np.diff(p, axis=0), axis=1).sum() if len(p) > 1 else 0
                if L > 1.2: keep = np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > .15]; o.append(p[keep] if keep.sum() > 1 else p); tot += L
                run = []
print(len(o), "scratches", round(tot / 1000, 1), "m"); save(T, "q05-floor-of-the-drawer", [dict(p=p + M, w=.3) for p in o], (664, 444), 6, dict(uses=420), px=3200)
