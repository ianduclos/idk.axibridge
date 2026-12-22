"""solids2, matter-o3 in matter-f5's cloth. A cloth hangs. Something stiff goes through it and takes the room it needs. The cloth
sags again without what it lost. Only edges are drawn: smooth where the scissors went, ragged where the thing went. No outline, no
folds; the thing itself is never drawn. usage: solids2_o_tear.py b01-3 ..."""
import os; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
from solids2_f1 import *
import solids2_o_pass as W, solids_push as SP
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
G0 = np.array([0, .004, 0])
def hangs(r, hold="line", z=0., shift=(0, 0), **kw):
    """a cloth in the room's own frame: x right, y down, z towards the eye"""
    q = {**Q0, **kw}; c, p, R = (G.band if hold in ("line", "slope") else G.around)(r, q, hold); X = c.X @ np.asarray(R).T; c.X = X - (X.max(0) + X.min(0)) / 2 + [shift[0], shift[1], z]; c.g = np.asarray(R) @ G0; c.p = [int(i) for i in p]; return c
def tear(c, node, again=1500, keep_loose=False):
    """take away what lies in the room of the passing; let the rest settle"""
    if not len(c.T0): return c      # nothing of it is left to tear
    gone = node.d(c.X.astype(np.float32)) < 0; c.bare = getattr(c, "bare", np.zeros(len(c.X), bool)) | gone; T = c.w[c.T0]; bad = gone[T].any(1)
    if not bad.any(): return c
    lost = c.uv[np.unique(c.T0[bad])]; c.T0, c.piece = c.T0[~bad], c.piece[~bad]; T = T[~bad]; n = len(c.X); e = np.vstack([T[:, [0, 1]], T[:, [1, 2]]]); k, l = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)), directed=False)
    if not keep_loose:   # what no nail holds any more has fallen out of the picture
        held = np.isin(l, l[[i for i in c.p if not gone[i]]]); m = held[T].all(1); c.T0, c.piece = c.T0[m], c.piece[m]; T = T[m]
    if not len(T): c.p = []; return c      # no nail holds any of it any more
    has = np.zeros(n, bool); has[T.ravel()] = True; c.p = [i for i in c.p if has[i]]
    U = np.zeros((n, 2)); U[c.w] = c.uv; q = c.C; mid = (U[q[:, 0]] + U[q[:, 1]]) / 2; ok = has[q].all(1) & (cKDTree(lost).query(mid)[0] > c.h * .8); c.C, c.CL = c.C[ok], c.CL[ok]
    c.X[~has] = c.X[has].mean(0); c.close(); c.settle(again, bend=.5, seam=0, g=c.g, pin=np.r_[c.p, np.flatnonzero(~has)].astype(int), damp=.985); c.has = has; return c
def body_(c, k, at=(150, 109)):
    b = Body(c); b.v = c.X * k + [at[0], at[1], 0]; b.nrm(2); return b
def edges(bs, size=S, w=.4, folds=0., sm=.7, minlen=2.5, eps=1.4, nail=True):
    H = Hits(SP.joined(bs), size, .3); o = []
    for b in bs:
        for ps, ww in ((b.open(), w),) + (((b.sil(), folds),) if folds else ()):
            for p in ps:
                p = round3(p, sm)
                if len(p) < 4: continue
                for l, q in runs(p, np.minimum(med(behind(H, p, eps), 3), 1)):
                    if l == 0 and np.linalg.norm(np.diff(q[:, :2], axis=0), axis=1).sum() > minlen: o += st([q], ww)
        if nail: o += nails(b, [i for i in b.c.p if H.front(b.v[i][None], 3.)[0] == 0])
    return o, H
def scale(cs, f): X = np.vstack([c.X for c in cs]); lo, hi = X[:, :2].min(0), X[:, :2].max(0); k = f * min(300 / (hi[0] - lo[0]), 218 / (hi[1] - lo[1])); return k, np.array([150, 109]) - (lo + hi) / 2 * k
def thing(r, c, t=(.05, .2), size=(.5, 1.), kind="soft|cut|arch", through=True, n=70):
    """a stiff plate that starts in front and leaves behind, turning"""
    R0 = rrot(r); d = np.array([r.normal() * .5, r.normal() * .5, -1.]); d /= np.linalg.norm(d); a = SP.outline(r, kind); return W.room(a, U_(r, *t), W.path(r, R0, np.asarray(c, float) - d * 1.4, U_(r, .6, 2.4), 2.8, n, away=d, hinge=r.normal(size=3) * .3), size=U_(r, *size))
U_ = lambda r, a, b: float(r.uniform(a, b))
def spot(r, c):
    e = c.X[r.integers(len(c.X))]; return e * [.8, .8, 1]
def one(r, hold, holes, f, folds=0., layers=1, gap=.45, **kw):
    cs = [hangs(np.random.default_rng((int(r.integers(1 << 30)), i)), hold, -i * gap, (r.normal() * .25 * (i > 0), r.normal() * .2 * (i > 0)), **kw) for i in range(layers)]; N = [thing(r, spot(r, cs[0])) for _ in range(holes)]
    for c in cs:
        for nd in N: tear(c, nd, 900)
    k, at = scale(cs, f); return [body_(c, k, at) for c in cs]
def b01(r): return edges(one(r, "line", 2, .92))[0]
def b02(r): return edges(one(r, "line", 3, 1.6))[0]
def b03(r): return edges(one(r, "slope", 2, 1.0, layers=3))[0]                     # one thing went through all three
def b04(r): return edges(one(r, "line", 2, 1.5, layers=2), folds=.2)[0]            # folds thin
def b05(r): return edges(one(r, "line", 0, 1.0, layers=3))[0]                      # nothing went through: is the hole needed?
def b06(r):   # few long legs of the carried ruled line on a torn cloth, from one nail
    b, = one(r, "line", 2, 1.1); oc = OnCloth(b); o, H = edges([b]); g = oc.outline; x0, y0, x1, y1 = g.bounds; z = zigzag(r, 4, (.5 * (x1 - x0), .9 * (x1 - x0))); inv = {int(w): i for i, w in enumerate(b.c.w)}; k = b.c.p[int(r.integers(len(b.c.p)))]
    return o + oc.seen(H, deed_on(oc, r, door=b.c.uv[inv[k]], joint=1, z=z), .4)
def wide(r, z=0., nails_=7, w=1.75, h=1.1, H=.036, inner=.4, sag=.9):
    """a plain large cloth, crookedly cut, on nails along its top and a few anywhere"""
    n = int(r.integers(5, 9)); a = np.sort((np.arange(n) + r.uniform(-.35, .35, n)) / n * 2 * np.pi); q = r.uniform(.8, 1.25, n); A = np.c_[w * q * np.cos(a), h * q * np.sin(a)]; m = np.abs(A) / [w, h]; A = A / np.maximum(m.max(1), .75)[:, None] ** .6
    c = Cloth([A], H, r); c.close().chords(.12); lay(c, r, r.uniform(.05, .3)); g = Polygon(A); P = []
    for x in np.linspace(-.93, .93, nails_) + r.normal(size=nails_) * .06:
        y0, y1 = A[:, 1].min(), A[:, 1].max(); up = r.random() > inner; L = g.intersection(shapely.LineString([(x * w, y0 - 1), (x * w, y1 + 1)]))
        if L.is_empty: continue
        a0, a1 = L.bounds[1], L.bounds[3]; P.append(int(np.argmin(np.linalg.norm(c.X[:, :2] - [x * w, a0 + (.01 if up else r.uniform(.25, .8)) * (a1 - a0)], axis=1))))
    P = list(dict.fromkeys(P)); c.X[P, 0] *= sag; c.X[P, 2] = r.normal(size=len(P)) * .1; c.settle(2600, bend=.5, seam=0, g=G0, pin=P, damp=.985); c.g = G0; c.p = P; c.X[:, 2] += z; return c
def passed(r, layers=1, holes=3, f=1.12, gap=.5, size=(.45, .95), t=(.05, .2), again=900, stay=False, **kw):
    cs = [wide(np.random.default_rng((int(r.integers(1 << 30)), i)), -i * gap, **kw) for i in range(layers)]
    for i, c in enumerate(cs[1:]): c.X[:, :2] += r.normal(size=2) * [.35, .3]
    sols = []
    for j in range(holes):
        c = spot(r, cs[0]); R0 = rrot(r); d = np.array([r.normal() * .5, r.normal() * .5, -1.]); d /= np.linalg.norm(d); a = SP.outline(r, "soft|cut|arch"); th, sz = U_(r, *t), U_(r, *size); po = W.path(r, R0, c - d * 1.2, U_(r, .6, 2.4), 2.6, 60, away=d, hinge=r.normal(size=3) * .3)
        if stay and j == 0: po = po[:36]; m = SP.Solid(W.room(a, th - .012, po[-1:], size=sz).at([0, 0, 0]).warp(lambda p, q=np.array(po[-1][1], np.float32): p + q), 1.3, 130); m.crz = [x + po[-1][1] for x in m.creases()]; m.v = m.v + po[-1][1]; sols.append(m)
        nd = W.room(a, th, po, size=sz)
        for c in cs: tear(c, nd, 0 if stay else again)
    k, at = scale(cs, f); return [body_(c, k, at) for c in cs], sols, k, at
def c01(r): return edges(passed(r)[0])[0]
def c02(r): return edges(passed(r, 2, 3)[0])[0]
def c03(r): return edges(passed(r, 3, 3, f=1.0, size=(.6, 1.2))[0])[0]
def c04(r): return edges(passed(r, 1, 6, size=(.5, 1.))[0])[0]      # until only what the nails hold is left
def c05(r, layers=2, holes=2, size=(.7, 1.1), f=1.12):   # one of them stopped half way and is still there
    bs, so, k, at = passed(r, layers, holes, stay=True, size=size, t=(.12, .3), f=f); q = SP.place3(so[0], np.eye(3), k, [at[0], at[1], 0]); H = Hits(SP.joined(bs + [q]), S, .3); o = []
    for c in q.crz + q.silhouette([0, 0, 1]):
        c = resample(c, .4)
        for l, x in runs(c, np.minimum(med(W.behind(H, c, 1.4), 3), 1)):
            if l == 0 and len(x) > 6: o += st([x], .4)
    for b in bs:
        for p in b.open():
            p = round3(p, .7)
            for l, x in runs(p, np.minimum(med(behind(H, p, 1.4), 3), 1)):
                if l == 0 and len(x) > 6: o += st([x], .4)
        o += nails(b, [i for i in b.c.p if H.front(b.v[i][None], 3.)[0] == 0])
    return SG.once(o, S)
def c06(r): return c05(r)      # c05 with the plate exact: nothing tore the plate
def c07(r): return c05(r, 3, 3, (.8, 1.3), .95)
def plate_ridges(q): return [c for g in np.unique(q.lab)[:-1] for c in q.level(np.where(q.lab == g, 1., -1.), 0)]
import solids_gen as SG
if __name__ == "__main__":
    import traceback
    for nm in sys.argv[1:]:
        t = time.time(); fn, sd = nm.split("-")
        try: o = globals()[fn](np.random.default_rng(int(sd))); save("solids2", "o-" + nm, crop(o, S), S, int(sd), {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
