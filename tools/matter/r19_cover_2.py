"b02. No ground. Defined pieces; a skin grows in from every edge, fast here and slow there, and changes colour with depth. Where it has not arrived yet the piece is open."
from r19_cover_forms import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
def seep(M, own, reach, h=2.):
    "How deep a place lies for something that seeps in from the outline, in units of its local reach (mm). Corners are reached from two sides at once, so depth turns round them; the paper's edge lets nothing in."
    k = int(h / H); o = own[k // 2::k, k // 2::k]; r = reach[k // 2::k, k // 2::k]; J, I = o.shape; n = J * I; idx = np.arange(n).reshape(J, I); q = np.zeros(n); D = ((h / r) ** 2).ravel().copy(); R_, C_ = [], []
    for a, b in ((idx[:, :-1], idx[:, 1:]), (idx[:-1], idx[1:])):
        a, b = a.ravel(), b.ravel(); same = o.ravel()[a] == o.ravel()[b]; R_ += [a[same], b[same]]; C_ += [b[same], a[same]]; np.add.at(D, a, 1.); np.add.at(D, b, 1.); np.add.at(q, a[~same], 1.); np.add.at(q, b[~same], 1.)
    R_, C_ = np.concatenate(R_), np.concatenate(C_); u = spsolve(sp.csc_matrix((np.r_[-np.ones(len(R_)), D], (np.r_[R_, np.arange(n)], np.r_[C_, np.arange(n)])), (n, n)), q).reshape(J, I); f = -np.log(np.clip(u, 1e-9, 1)); f = np.where(o > 0, f, 0)
    return map_coordinates(f, [M.y / h - .5, M.x / h - .5], order=1, mode="nearest")
def a(key="n6", size=None, PENS=(("#D9D5C4", 1.5), ("#DDC684", 1.), ("#6E94AE", .7), ("#4C3149", .5)), sd=3):
    size, P = G[key]; M = Mat(size, 10.); own = np.zeros(M.x.shape, int)
    for q, g in enumerate(P): shapely.prepare(g); own = np.where(shapely.contains_xy(g, M.x, M.y) & (own == 0), q + 1, own)
    d = np.zeros(M.x.shape); foot = np.zeros((2,) + M.x.shape, int)
    for q in range(1, len(P) + 1): m = own == q; e, ix = _edt(np.pad(m, 40, mode="edge"), return_indices=True); e, ix = e[40:-40, 40:-40] * H, np.clip(ix[:, 40:-40, 40:-40] - 40, 0, A(M.x.shape)[:, None, None] - 1); d = np.where(m, e, d); foot = np.where(m, ix, foot)
    at = lambda F: F[foot[0], foot[1]]; big, mid, fine = M.fract(130, sd, 2), M.fract(34, sd + 2, 3), M.fract(5, sd + 5, 3); tooth = .5 * at(M.fract(26, sd + 8, 3)) + .3 * at(M.fract(5, sd + 9, 2)); full = A([1, 60., 42., 78., 24., 9.])[own]
    f = np.minimum(seep(M, own, full * np.exp(.45 * M.fract(120, sd + 11, 2) + .12 * mid)), d / 4) + .05 * tooth * np.clip(d / 12, 0, 1) * np.exp(-(d / 26) ** 2) + .05 * mid * np.clip(d / 16, 0, 1); b = lambda c, w: np.exp(-((f - c) / w) ** 2); soft = _gf0(d, 2); gy, gx = np.gradient(soft); nrm = np.arctan2(gy, gx); crease = 1 - np.clip(np.hypot(gx, gy) / H / .75, 0, 1)
    end = sig((1.12 - f + .07 * fine) / .07); spot = sig((fine + .4 * mid - 1.35) / .25)
    x = [.62 * sig((f - .42) / .1) * end + .25 * b(.2, .2) + .1 * mid * (f < 1),
         (.95 * b(.64, .27) + .22 * b(.2, .2)) * end * (1 + .16 * mid),
         (.95 * b(.3, .2) + .24 * b(.82, .14) * np.clip(.5 + .9 * mid, 0, 2)) * (1 + .2 * fine) * end + .22 * spot * b(.6, .3),
         1.05 * np.exp(-(np.clip(f, 0, 9) / .15) ** 1.4) * (1 + .15 * fine) + .5 * (own != 3) * b(.43, .035) * np.clip(.6 + .6 * mid, 0, 1.4) + .42 * spot * b(.34, .24) + .5 * np.exp(-(d / 1.1) ** 2)]
    from scipy.ndimage import label
    lb, _ = label((x[0] > .3) & (own > 0)); x[0] = x[0] * ((np.bincount(lb.ravel()) * H * H)[lb] > 220)
    curl = nrm + .9 * M.fract(14, sd + 13, 2) + np.pi / 2 * np.clip(crease, 0, 1); ang = [curl + .5, nrm + .35 * mid, nrm + .25 * fine, np.where(d < 1.6, nrm + np.pi / 2, nrm + .2 * fine)]; S = []
    for i, ((c_, w), lg, tr) in enumerate(zip(PENS, ((3, 12), (1.8, 8), (1.2, 5.5), (.7, 3.6)), (.3, .4, .4, .4))):
        y = np.where((own > 0) & (d > .52 * w + .25), x[i] * (.95, .85, .82, .85)[i], 0).clip(0, 1.05); S += lay(np.where(y > .06, y, 0) * M.on, ang[i], w, c_, (420000, 700000, 1200000, 1500000)[i], lg, tr, 3 + i, thr=(.3, .24, .2, .2)[i], clear=.25 if i < 3 else .1)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "a" in sys.argv: S, z = a(sys.argv[-1]); look9("2-" + sys.argv[-1], S, z, [(225, 110)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a("n6"); L18.save("b02-grown-in-from-the-edge", S, "No ground, only pieces with sure outlines; the largest is pinched to a neck a few millimetres wide. A skin seeps in from every edge, fast here and slow there, and changes colour with depth: aubergine, blue, green where blue lies on straw, straw, bone. Where it has not arrived the piece is open.", T9, z)
