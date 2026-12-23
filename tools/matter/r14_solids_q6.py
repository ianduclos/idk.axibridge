"""q6: the fill is printed on flat cloth first; then the cloth is sewn into something and hung up. The print goes along, inside and out.
A second pen is given the same print but doesn't know that the cloth was sewn: it prints straight onto the paper where the thing hangs."""
from r14_solids_things import *
import solids_f_sewn1 as sw
from solids_sewn import Body, show, Hits as SH
from scipy.spatial import cKDTree
class Printed:
    "carries points of one flat pattern piece to the settled cloth on paper"
    def __init__(s, c, b, piece): s.c, s.b = c, b; s.T = np.flatnonzero(c.piece == piece); s.tc = cKDTree(c.uv[c.T0[s.T]].mean(1)); u = c.uv[np.unique(c.T0[s.T])]; s.box = np.r_[u.min(0), u.max(0)]
    def __call__(s, p):
        "p: N x 2 in pattern units -> N x 3 in mm, and the triangle (or -1)"
        _, ix = s.tc.query(p, k=10); ix = s.T[np.minimum(ix, len(s.T) - 1)]; tri = np.full(len(p), -1); X = np.full((len(p), 3), np.nan)
        for k in range(10):
            t = ix[:, k]; U = s.c.uv[s.c.T0[t]]; a, b, c = U[:, 0], U[:, 1], U[:, 2]; den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1]); d = p - c
            u = ((b[:, 1] - c[:, 1]) * d[:, 0] + (c[:, 0] - b[:, 0]) * d[:, 1]) / den; v = ((c[:, 1] - a[:, 1]) * d[:, 0] + (a[:, 0] - c[:, 0]) * d[:, 1]) / den; ok = (tri < 0) & (u > -1e-3) & (v > -1e-3) & (u + v < 1.001)
            V = s.b.v[s.c.T[t]]; X[ok] = (u[:, None] * V[:, 0] + v[:, None] * V[:, 1] + (1 - u - v)[:, None] * V[:, 2])[ok]; tri[ok] = t[ok]
        return X, tri
def draw_on(P, h, ps, step, side=None, depth=0):
    "the parts of printed lines that are seen (depth=0) or lie `depth` layers down. side: +1 only the outside of the cloth, -1 only the inside"
    o = []
    for p in ps:
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; t = np.linspace(0, d[-1], max(2, int(d[-1] / step))); q = np.c_[np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])]; X, tri = P(q); ok = tri >= 0
        f = np.full(len(q), 99); f[ok] = h.front(X[ok], 1.); m = ok & (f == depth)
        if side: m &= np.sign(P.b.fn[tri, 2]) == side
        m = med(m.astype(int), 2); o += [thin(gaussian_filter1d(r[:, :2], 1., axis=0, mode="nearest"), .015) for l, r in runs(X, m) if l for r in [r[np.isfinite(r).all(1)]] if len(r) > 6]
    return o
def garment(seed, at, height, n=6, k=4, nails=2, wide=.14, turn=0.):
    r = rg(seed); c = sw.comb(r, n, k, wide=wide); p, gd = sw.hang(c, r, nails); R = sw.frame_down(gd, r); X = (c.X - c.X.mean(0)) @ R.T; b = Body(c, R, height / np.ptp(X[:, 1]), at); return c, b, p
def q6(which=((3, (152, 212), 372, 6, 4), (11, (452, 150), 235, 7, 3), (5, (322, 118), 150, 5, 3))):
    S = []; flat = rows((0, 0, W, H), ACTS["key"], 11, 9, 12, -24)
    for sd, at, hgt, n, k in which:
        c, b, nl = garment(sd, at, hgt, n, k); h = Hits(b, (W, H), PX, K=16); e = lambda X: np.linalg.norm(X[:, 0] - X[:, 1], axis=1).mean(); u = e(c.uv[c.T0]) / e(b.v[c.T]); pc = np.unique(c.piece); print("pieces", len(pc), b.v.min(0).round(), b.v.max(0).round())
        for i in pc:
            P = Printed(c, b, i); bx = tuple(P.box / u); ang = 90 * (i % 2)
            S += pen(draw_on(P, h, [q * u for q in rows(bx, ACTS["crook"], 5.2, 4.4, 5.2, ang + 20)], .3 * u), .3, K)
            S += pen(draw_on(P, h, [q * u for q in rows(bx, A([[0, 0], [1, 0]]), 5, 1, 15, ang)], .3 * u), 5., ("#F3C1C6", "#F6DC7C")[i % 2])
        S += pen(Region.of(h.mask).moved(6, 4).cut(flat), .7, "#3E7CB8") + show(b, (W, H), w=(.5, .3, .5), hits=h)
    return S
if __name__ == "__main__": S = L.crop(q6(), (9, 9, 576, 402)); look("q6", S); look("q6-c", S, box=(100, 150, 120, 85))
