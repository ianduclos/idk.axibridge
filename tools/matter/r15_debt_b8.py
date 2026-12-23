"""b, Q8: what has arrived. Left of `split` the sheet is whole. Everything right of it may only be told with windows from the left."""
import r15_debt_b4 as B4
from r15_debt_b4 import *
def b8(f, split=250., cells=16, seed=2, turns=24, g=2.):
    S, size = load(f); feat = B4.features; big = 40.
    left = L.crop(S, (8, 8, split - 8, size[1] - 16)); right = L.crop(S, (split, 8, size[0] - 8 - split, size[1] - 16))
    # the target is the right part, the book is the left part; pens are the same in both, so colour is compared too
    X, H, K, who, pens = dense(S); allink, _, _ = feat(X, H, K, pens, size, g)
    def f2(X_, H_, K_, P_, z_, g_=2., st=.3):
        k = A([pens.index(p) for p in P_])[K_]; return feat(X_, H_, k, pens, z_, g_, st)
    B4.features = f2; q = b4_colour(right, left, size, cells, seed, turns, split, pens); B4.features = feat
    return left + q, size
def b4_colour(right, left, size, cells, seed, turns, split, pens, g=2., wt=.7):
    X, H, K, who, P1 = dense(right); ink, z, m = B4.features(X, H, K, P1, size, g); hh, ww = m.shape; yy, xx = np.mgrid[:hh, :ww]; body = (m > .25) & (xx * g > split)
    F = np.concatenate([np.stack([xx, yy], 0)[:, body] * g / 60., ink[:, body] * 1.4, np.stack([z.real, z.imag])[:, body] * wt]).T; lab = np.full(m.shape, -1); lab[body] = KMeans(cells, n_init=2, random_state=seed).fit_predict(F)
    X, H, K, who, P2 = dense(left); ik, zk, mk_ = B4.features(X, H, K, P2, size, g); T_ = np.concatenate([ink * 1.5, m[None]]); C = np.concatenate([ik * 1.5, mk_[None]]); C2 = (C ** 2).sum(0) + abs(zk) ** 2 * wt + 50. * (xx * g > split - 1.5); out = []; C2[:5] += 50; C2[-5:] += 50; C2[:, :5] += 50
    for c in range(cells):
        M = blur((lab == c).astype(float), 1.) > .5
        if M.sum() < 25: continue
        cy, cx = yy[M].mean(), xx[M].mean(); R = min(80, int(np.hypot(yy[M] - cy, xx[M] - cx).max()) + 2); o = np.arange(-R, R + 1); v, u = np.meshgrid(o, o, indexing="ij"); best = (1e18,)
        for k in range(turns):
            t = 2 * np.pi * k / turns; co, si = np.cos(t), np.sin(t); iu, iv = np.round(cx + co * u - si * v).astype(int), np.round(cy + si * u + co * v).astype(int); ok = (iu >= 0) & (iu < ww) & (iv >= 0) & (iv < hh); iu, iv = iu.clip(0, ww - 1), iv.clip(0, hh - 1); mk = (M[iv, iu] & ok).astype(float)
            e = conv(C2, mk[::-1, ::-1], "same"); zt = z[iv, iu] * np.exp(-2j * t) * mk
            for q, q0 in zip(C, T_): e -= 2 * conv(q, (q0[iv, iu] * mk)[::-1, ::-1], "same")
            e -= 2 * wt * (conv(zk.real, zt.real[::-1, ::-1], "same") + conv(zk.imag, zt.imag[::-1, ::-1], "same")); j = np.unravel_index(e.argmin(), e.shape)
            if e[j] < best[0]: best = (e[j], t, A([j[1], j[0]]) + .5)
        _, t, src = best; dst = A([cx, cy]) + .5; ct = max(find_contours(np.pad(blur(M.astype(float), 1.), 1), .5), key=len)[:, ::-1] - 1 + .5; poly = shapely.Polygon(ct * g).simplify(.6)
        R_ = A([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]]); Q = shapely.Polygon((shapely.get_coordinates(poly.exterior) - dst * g) @ R_.T + src * g).buffer(0); shapely.prepare(Q); i = np.flatnonzero(shapely.contains_xy(Q, X))
        for r in np.split(i, np.flatnonzero((np.diff(i) != 1) | (np.diff(who[i]) != 0)) + 1):
            if len(r) > 4: out.append(dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings((X[r] - src * g) @ R_ + dst * g), .012)), w=P2[K[r[0]]][1], c=P2[K[r[0]]][0]))
    return L.crop(out, (8, 8, size[0] - 16, size[1] - 16))
if __name__ == "__main__":
    f, split, cells, tag = sys.argv[1:5]; R, z = b8(f, float(split), int(cells)); show("b8-" + tag, R, z, [(float(split) - 50, 170, 120, 85), (400, 220, 120, 85)])
