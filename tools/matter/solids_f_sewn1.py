"""sewn, after the first swap (Fable): the sewn thing gets weight and meets the world: a nail, a floor, something hard under it.
usage: solids_f_sewn1.py s01-1 s03-7 ...   images are saved as f-s01-1 ..."""
import os; os.environ["NUMBA_NUM_THREADS"] = "1"
from solids_o3 import *
import solids_push as pp

def frame_down(gd, r, pitch=.25, yaw=None):
    """a camera in which the direction gd points down the sheet"""
    y = np.asarray(gd, float) / np.linalg.norm(gd); a = np.cross(y, unit3(r)); a /= np.linalg.norm(a); z = np.cross(a, y); R = np.stack([a, y, z]); return rotm(0, pitch) @ R
def unit3(r): n = r.normal(size=3); return n / np.linalg.norm(n)
def body(c, R, size=S, fill=.78, at=None):
    X = (c.X - c.X.mean(0)) @ R.T; sp = np.ptp(X[:, :2], axis=0); k = min(size[0] / sp[0], size[1] / sp[1]) * fill; b = Body(c, R, k, at or (size[0] / 2, size[1] / 2)); return b, k
def nail(p, r=1.1): a = np.linspace(0, 2 * np.pi, 20); return st([np.c_[p[0] + r * np.cos(a), p[1] + r * np.sin(a)]], .35)
def far(c, u, k=1):
    """the k welded edge points furthest along u (well apart)"""
    e = np.unique(c.border); d = c.X[e] @ u; out = []
    for i in e[np.argsort(-d)]:
        if all(np.linalg.norm(c.X[i] - c.X[j]) > .5 for j in out): out.append(i)
        if len(out) == k: break
    return out
def hang(c, r, k=1, g=.004, it=3500, spread=None):
    u = unit3(r); p = far(c, u, 1)
    if k == 2: v = np.cross(u, unit3(r)); v /= np.linalg.norm(v); p = far(c, v, 1) + far(c, -v, 1); u = np.cross(v, unit3(r)); u /= np.linalg.norm(u)
    c.settle(it, bend=.5, seam=0, g=-u * g, pin=p, damp=.985); return p, -u

def s01(r):   # hung from one nail
    c = comb(r, 6, 4); p, gd = hang(c, r); R = frame_down(gd, r); b, k = body(c, R); H = Hits(b, S, .3); return full(b, H) + nail(b.v[p[0]])
def s02(r):   # hung between two nails
    c = comb(r, 7, 4, wide=.12); p, gd = hang(c, r, 2); R = frame_down(gd, r); b, k = body(c, R); H = Hits(b, S, .3); return full(b, H) + nail(b.v[p[0]]) + nail(b.v[p[1]])
def s03(r):   # put down on a floor and left
    c = comb(r, 6, 4, wide=.13); u = unit3(r); lo = (c.X @ u).min(); c.settle(4000, bend=.5, seam=0, g=-u * .004, floor=(u, lo - .3), damp=.985)
    R = frame_down(-u, r, pitch=.55); b, k = body(c, R, fill=.7); H = Hits(b, S, .3); return full(b, H)
def hardgrid(node, half=1.8, n=88):
    x = np.linspace(-half, half, n); g = np.stack(np.meshgrid(x, x, x, indexing="ij"), -1).reshape(-1, 3).astype(np.float32); return node.d(g).reshape(n, n, n).astype(np.float32), np.full(3, -half), x[1] - x[0]
def lines_of(q, H, w=.4, eps=1.0):
    o = []
    for c in [resample(c, .4) for c in q.crz + q.silhouette([0, 0, 1])]:
        if len(c) < 4: continue
        o += st([p for l, p in runs(c, med(H.front(c, eps), 3) > 0) if not l and len(p) > 2], w)
    return o
def cover(r, area=5., h=.05, kinds=("tool|cut", "soft"), shape="rough", drop=5000, shift=.15, reach=.12, bend=.2):
    """a hard thing on a table, a sheet let fall over it. returns cloth, Thing, floor height"""
    T = pp.Thing(pp.spin([pp.outline(r, k) for k in kinds], r), n=120); z0 = T.sol.v[:, 2].min(); z1 = T.sol.v[:, 2].max(); m = (T.sol.v.min(0) + T.sol.v.max(0))[:2] / 2
    P = scaled(rough(r, 7, .6, 1., sharp=False) if shape == "rough" else strips(r, 3), area); c = Cloth([P], h, r).close().chords(reach=reach)
    c.X = np.c_[c.uv[np.unique(c.w, return_index=True)[1]] + m + r.normal(size=2) * shift, np.full(c.nv, z1 + .08)] + r.normal(size=(c.nv, 3)) * .002
    c.settle(drop, bend=bend, seam=0, g=(0, 0, -.004), floor=((0, 0, 1.), z0), hard=hardgrid(T.node), skin=.03, damp=.98, stiff=.1); return c, T, z0
def both(c, T, r, pitch=.75, fill=.8, w=.4, hidden=0.):
    R = rotm(0, -pitch) @ rotm(r.uniform(0, 6.283)); X = np.vstack([c.X, T.sol.v]) @ R.T; lo, hi = X[:, :2].min(0), X[:, :2].max(0); k = fill * min(S[0] / (hi[0] - lo[0]), S[1] / (hi[1] - lo[1])); at = np.array(S) / 2 - (lo + hi) / 2 * k
    b = Body(c, R, k); b.v = c.X @ R.T * k + [at[0], at[1], 0]; q = pp.place3(T.sol, R, k, [at[0], at[1], 0]); H = Hits(pp.joined([b, q]), S, .3); return show(b, S, hits=H, seams=False, hidden=hidden) + lines_of(q, H, w)
def s04(r):   # something hard on a table, a sheet let fall over it
    c, T, z0 = cover(r); return both(c, T, r)
def s05(r):   # the sheet is too small: the thing shows
    c, T, z0 = cover(r, area=1.6, h=.035, shift=.5); return both(c, T, r)
def s06(r):   # only the sheet is drawn; what holds it up is not
    c, T, z0 = cover(r, area=6.5, kinds=("tool|arch", "cut", "soft")); R = rotm(0, -.8) @ rotm(r.uniform(0, 6.283)); b, k = body(c, R); return show(b, S, seams=False)
def s07(r):   # a row of them on one line of nails
    o = []; n = 4; xs = np.linspace(42, 258, n) + r.normal(size=n) * 6; taken = None
    for i in range(n):
        c = comb(r, int(r.integers(4, 8)), int(r.integers(2, 5)), H=.026, wide=r.uniform(.08, .16)); k2 = int(r.choice([1, 1, 2])); p, gd = hang(c, r, k2, it=2600); R = frame_down(gd, r, pitch=.15)
        X = (c.X - c.X.mean(0)) @ R.T; sp = np.ptp(X[:, :2], axis=0); k = min(62 / sp[0], r.uniform(120, 175) / sp[1]); b = Body(c, R, k, (xs[i], 109)); top = b.v[p][:, 1].min(); b.v[:, 1] += 22 - top; H = Hits(b, S, .3); o += full(b, H)
        for q in p: o += nail(b.v[q])
    return o
def s08(r):   # hung, and the inside of the cloth is striped
    c = comb(r, 5, 3, wide=.17); p, gd = hang(c, r, int(r.choice([1, 2]))); R = frame_down(gd, r); b, k = body(c, R); H = Hits(b, S, .3); o = full(b, H) + cloth(b, H, r.uniform(0, 3.14), .03)
    for q in p: o += nail(b.v[q])
    return o
def s09(r):   # a cover that was sewn for something, put over something else
    T = pp.Thing(pp.spin([pp.outline(r, "tool|arch"), pp.outline(r, "cut"), pp.outline(r, "soft")], r), n=120); z0, z1 = T.sol.v[:, 2].min(), T.sol.v[:, 2].max(); m = (T.sol.v.min(0) + T.sol.v.max(0))[:2] / 2
    A = scaled(strips(r, 4), 6.); c = Cloth([A], .05, r); n = len(c.edge[0]); a = 0
    while a < n - 20: L = int(r.integers(5, 12)); L = min(L, (n - a) // 2 - 1); zipself(c, 0, a + L, L) if L > 3 else 0; a += 2 * max(L, 4) + int(r.choice([8, 20, 40]))
    c.close().chords(reach=.12); c.X = np.c_[c.uv[np.unique(c.w, return_index=True)[1]] + m, np.full(c.nv, z1 + .08)] + r.normal(size=(c.nv, 3)) * .01
    c.settle(6000, bend=.2, seam=0, g=(0, 0, -.004), floor=((0, 0, 1.), z0), hard=hardgrid(T.node), skin=.03, stiff=.1)
    R = rotm(0, -.8) @ rotm(r.uniform(0, 6.283)); b, k = body(c, R); H = Hits(b, S, .3); return full(b, H)
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); f, sd = nm.split("-"); r = np.random.default_rng(int(sd))
        try: o = crop(globals()[f](r), S); save("solids", "f-" + nm, o, S, int(sd), {"probe": f}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()

