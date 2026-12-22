"""sewn, third hand (o2 after f2): many nails, tension, a cut made after settling. usage: solids_o_sewn2.py t01-1 ..."""
import os; os.environ["NUMBA_NUM_THREADS"] = "1"
from solids_f_sewn1 import *
def fitview(c, R, fill=.86, size=S, squash=None):
    X = (c.X - c.X.mean(0)) @ np.asarray(R).T; sp = np.ptp(X[:, :2], axis=0); return Body(c, R, min(size[0] / sp[0], size[1] / sp[1]) * fill, (size[0] / 2, size[1] / 2))
def bars(r, wide, legs, w, long, spine=.1, both=.0, tilt=4):   # flat piece: a band with legs, uv kept as laid out (x right, y down)
    g = shapely.box(-wide, -spine, wide, spine)
    for x in np.linspace(-wide * .94, wide * .94, legs):
        q = r.uniform(*long) * (-1 if r.random() < both else 1); g = g.union(shapely.affinity.rotate(shapely.box(x - w * r.uniform(.6, 1.4), min(0, q), x + w * r.uniform(.6, 1.4), max(0, q)), r.normal() * tilt, origin=(x, 0)))
    return np.array(max(getattr(g, "geoms", [g]), key=lambda q: q.area).exterior.coords)[:-1]
def tips(c, below, n, r, q):   # stretches of edge at the far ends of legs, sewn in random pairs
    e = c.edge[0]; y = c.uv[e][:, 1]; i = np.flatnonzero((y > np.roll(y, 5)) & (y >= np.roll(y, -5)) & (y > below)); keep = []
    for k in i:
        if all(min(abs(k - j), len(e) - abs(k - j)) > 2 * q + 4 for j in keep): keep.append(k)
    keep = np.array(keep); r.shuffle(keep)
    for a, b in list(zip(keep[::2], keep[1::2]))[:n]: c.sew(e[(a + np.arange(-q, q)) % len(e)], e[(b - np.arange(-q, q)) % len(e)])
def lay(c, r, z=.12):   # first shape: as it was cut, crumpled a little in depth
    n = c.nv; X = np.zeros((n, 3)); W = np.zeros(n); np.add.at(X, c.w, np.c_[c.uv, z * np.sin(c.uv[:, 0] * 5 + r.uniform(0, 6)) * np.cos(c.uv[:, 1] * 3)]); np.add.at(W, c.w, 1); c.X = X / W[:, None] + r.normal(size=(n, 3)) * .01
def near(c, P): return [int(c.w[c.edge[0][np.argmin(np.linalg.norm(c.uv[c.edge[0]] - p, axis=1))]]) for p in P]
def nails(b, p): return [s for q in p for s in nail(b.v[q])]
def t01(r, lined=False):   # one piece as wide as the sheet on a line of nails, its legs sewn to the wrong legs
    A = bars(r, 1.5, 11, .085, (.5, 1.7)); c = Cloth([A], .026, r); tips(c, .4, 4, r, 5); c.close().chords(.1); lay(c, r); x = np.sort(r.uniform(-1.45, 1.45, 5)); x[0], x[-1] = -1.48, 1.48; p = near(c, np.c_[x, np.full(5, -.1)])
    c.X[p] *= [.93, 1, 1]; c.settle(4500, bend=.5, seam=0, g=(0, .004, 0), pin=p, damp=.985); b = fitview(c, rotm(0, .12), .92); H = Hits(b, S, .3); o = full(b, H) + nails(b, p); return o + (cloth(b, H, .3, .03) if lined else [])
def t02(r): return t01(r, True)
def t03(r, n=9, pull=1.12):   # pulled out flat by nails on every side
    c = comb(r, 7, 4, H=.02, wide=.11, long=(.5, 1.1)); R = look(c, r)[0]; c.X = (c.X - c.X.mean(0)) @ R.T; e = np.unique(c.border); a = np.arctan2(c.X[e, 1], c.X[e, 0]); d = np.hypot(c.X[e, 0], c.X[e, 1]); p = []
    for t in np.arange(n) * 2 * np.pi / n + r.uniform(0, 1): m = np.abs(np.angle(np.exp(1j * (a - t)))) < np.pi / n; p += [int(e[m][np.argmax(d[m])])] if m.any() else []
    p = list(dict.fromkeys(p)); c.X[p] *= [pull * 1.15, pull * .9, .2]; c.settle(4000, bend=.5, seam=0, pin=p, damp=.95); b = fitview(c, np.eye(3), .92); H = Hits(b, S, .3); return full(b, H) + nails(b, p)
def sawn(c, keep):   # triangles taken away after it has settled
    import copy
    d = copy.copy(c); m = keep(c.X[c.T].mean(1)); d.T, d.T0, d.piece = c.T[m], c.T0[m], c.piece[m]; E = np.sort(d.T[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), 1); u, k = np.unique(E, axis=0, return_counts=True); d.border = u[k == 1]; d.E = u; live = np.zeros(c.nv, bool); live[d.T] = True
    d.seams = [(I[live[c.w[I]]], J[live[c.w[I]]], s) for I, J, s in c.seams]; d.live = live; return d
def t04(r):   # cut open after settling, straight through, lining striped
    c = comb(r, 6, 4, H=.016, wide=.15); R, sp = look(c, r); X = (c.X - c.X.mean(0)) @ R.T; n = np.array([.35, .2, .9]); n /= np.linalg.norm(n); v = np.quantile(X @ n, .72); d = sawn(c, lambda P: (P - c.X.mean(0)) @ R.T @ n < v); b = fitview(d, R, .8); H = Hits(b, S, .3); return full(b, H) + cloth(b, H, r.uniform(0, 3), .028)
def t05(r):   # worn by something hard that is not drawn
    T = pp.Thing(pp.spin([pp.outline(r, "cut|tool"), pp.outline(r, "soft")], r), n=90); c = carton(r, 5, H=.03, gaps=(0, 9, 21), area=5.); c.X = c.X - c.X.mean(0) + T.sol.v.mean(0); u = unit3(r); c.settle(4000, bend=.4, seam=0, g=u * .003, hard=hardgrid(T.node), skin=.04, stiff=.1); b = fitview(c, frame_down(u, r, .4), .84); H = Hits(b, S, .3); return full(b, H)
def t06(r):   # several from one nail, over each other, close
    o = []; taken = np.zeros((726, 1000), bool); at = np.array([r.uniform(110, 190), 12.])
    for i in range(3):
        c = comb(r, int(r.integers(4, 8)), int(r.integers(2, 5)), H=.022, wide=r.uniform(.08, .17)); p, gd = hang(c, r, 1, it=3000); b, k = body(c, frame_down(gd, r, .1), fill=1.05); b.v[:, :2] += at - b.v[p[0], :2]; c0 = b.v[:, 0] - at[0]; b.v[:, 0] = at[0] + c0 * 1.; H = Hits(b, S, .3)
        for s in full(b, H): o += [{**s, "p": q} for q in clip(s["p"], ~taken[:H.H, :H.W], .3)]
        taken[:H.H, :H.W] |= H.mask
    return o + nail(at)
def t07(r):   # one long thing pinned across the sheet corner to corner, bigger than the sheet
    A = bars(r, 1.9, 9, .12, (.4, 1.3), both=.4); c = Cloth([A], .028, r); tips(c, .3, 4, r, 6); c.close().chords(.12); lay(c, r); P = np.array([[-1.85, -.05], [-.7, .1], [.5, -.1], [1.85, 0]]); p = near(c, P); c.X[p] = np.c_[[-1.75, -.6, .55, 1.7], [-.9, .1, -.7, .35], r.normal(size=4) * .15]
    c.settle(4500, bend=.5, seam=0, g=(0, .004, 0), pin=p, damp=.985); b = fitview(c, rotm(0, .1), 1.12); H = Hits(b, S, .3); return full(b, H) + nails(b, p)
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); f, sd = nm.split("-"); r = np.random.default_rng(int(sd))
        try: o = crop(globals()[f](r), S); save("solids", "o-" + nm, o, S, int(sd), {"probe": f}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
