"""q05 images from the corrected run: the drawer, and the scratches on its floor (five burrs under each thing; lifting leaves none)."""
from r4_fitting_lib import *
d = pickle.load(open(W / "q05c.pkl", "rb")); t = things(); n = 27; tr, hand = d["tr"], d["hand"]; M = [22, 22]; o = []
for i in range(n): o += drawn(t[d["ix"][i]], *d["x"][i], k=d["ks"][i])
save(T, "q05-drawer-corrected", [{**s, "p": s["p"] + M} for s in o], (664, 444), 6, dict(uses=420), px=3200); o = []; tot = 0
for i in range(n):
    P = np.vstack(rings(t[d["ix"][i]]["poly"])) * d["ks"][i]
    for z in [P[np.argmax(P @ [np.cos(a), np.sin(a)])] for a in np.linspace(0, 2 * np.pi, 6)[:5] + .4]:
        run = []
        for u in range(421):
            if run:      # a shove is a slide and a turn at once, so its scratch is an arc
                a, b = tr[u - 1, i], tr[u, i]; run += [rot(a[2] + (b[2] - a[2]) * f) @ z + a[:2] + (b[:2] - a[:2]) * f for f in np.linspace(0, 1, 7)[1:]]
            else: run = [rot(tr[u, i][2]) @ z + tr[u, i][:2]]
            if u == 420 or hand[u] == i:
                p = np.array(run); p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > .02]]; L = np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
                if L > 1: o.append(p); tot += L
                run = []
print(len(o), "scratches", round(tot / 1000, 1), "m"); save(T, "q05-floor-corrected", [dict(p=p + M, w=.3) for p in o], (664, 444), 6, dict(uses=420), px=3200)
