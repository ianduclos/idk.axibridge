"Silt in the lee of things that are no longer there."
from r18_cover_5 import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
def stream(M, bodies, way, h=2.):
    "Water going one way round the bodies (stream function), and how sheltered every place is behind them."
    k = int(h / H); pad = 40; J, I = M.x[k // 2::k, k // 2::k].shape; y, x = np.mgrid[-pad:J + pad, -pad:I + pad]; x, y = (x + .5) * h, (y + .5) * h; c, s = np.cos(way), np.sin(way); psi0 = -x * s + y * c; idx = np.arange(x.size).reshape(x.shape); fix = np.zeros(x.shape, bool); fix[[0, -1]] = fix[:, [0, -1]] = True; val = psi0.copy(); lab = np.full(x.shape, -1)
    for q, g in enumerate(bodies): shapely.prepare(g); m = shapely.contains_xy(g, x, y); lab[m] = q; fix |= m; val[m] = psi0[m].mean()
    n = x.size; r, cc = [], []
    for a, b in ((idx[:, :-1], idx[:, 1:]), (idx[:-1], idx[1:])): r += [a.ravel(), b.ravel()]; cc += [b.ravel(), a.ravel()]
    W = sp.csr_matrix((np.ones(sum(map(len, r))), (np.concatenate(r), np.concatenate(cc))), (n, n)); L_ = sp.diags(np.asarray(W.sum(1)).ravel()) - W; f = fix.ravel(); P = np.where(f, val.ravel(), 0.); fr = ~f; P[fr] = spsolve(L_[fr][:, fr].tocsc(), -(L_[fr][:, f] @ val.ravel()[f])); P = P.reshape(x.shape); gy, gx = np.gradient(P, h); U, V = gy, -gx; sp_ = np.hypot(U, V)
    ang = np.arctan2(V, U); jj, ii = np.mgrid[0:x.shape[0], 0:x.shape[1]].astype(float); inb = lab >= 0; uu, vv = np.where(inb, 0, U), np.where(inb, 0, V); u_, v_ = .62 * c + .38 * uu, .62 * s + .38 * vv; q_ = np.maximum(np.hypot(u_, v_), 1e-3); u_, v_ = u_ / q_, v_ / q_; ang = np.arctan2(np.where(inb, s, .45 * s + .55 * V), np.where(inb, c, .45 * c + .55 * U)); sh = inb.astype(float); fade = np.exp(-h / 90)
    for _ in range(260):
        sh = np.where(inb, 1., map_coordinates(sh, [jj - v_, ii - u_], order=1, mode="constant") * fade)
        if _ % 8 == 0: sh = np.where(inb, 1., _gf0(sh, .8))
    far = -90 * np.log(np.maximum(sh, 1e-6))
    pick = lambda F: map_coordinates(F, [M.y / h - .5 + pad, M.x / h - .5 + pad], order=1, mode="nearest"); return pick(far), pick(sp_), .5 * np.arctan2(pick(np.sin(2 * ang)), pick(np.cos(2 * ang))), pick(_gf0(inb.astype(float), .8))
def a(size=(594, 420), PENS=(("#CFC2A4", 1.5), ("#93A58F", 1.), ("#A35F5C", .7), ("#40364A", .5)), way=.42):
    B = [thing(529, 250, 60, (150, 130)), thing(556, 190, -20, (356, 66)), Polygon([(300, 330), (309, 326), (386, 196), (377, 192)]), thing(765, 170, 100, (92, 330)), thing(583, 34, 20, (470, 196))]
    M = Mat(size, 10.); far, spd, ang, _ = stream(M, B, way); UB = unary_union(B); shapely.prepare(UB); body = shapely.contains_xy(UB, M.x, M.y); out = _edt(~body) * H; print("far", np.quantile(far[~body], [.02, .1, .3, .6]).round(1))
    g = .13 * M.fract(30, 5, 3) + .26 * M.noise(70, 9, across=2.2, angle=way * .8) + .18 * M.noise(90, 19, across=9, angle=way * .8); f = far * (1 + g); reach = lambda a_, b_: sig((b_ - f) / a_); front = np.exp(-(out / 5) ** 2) * sig((.55 - spd) / .12); ok = ~body & (far < 240)
    am = [.78 * reach(26, 170) * (.8 + .3 * M.noise(60, 61, across=3, angle=way * .8).clip(-1, 1)), .8 * reach(17, 104) * sig((M.noise(50, 71, across=4, angle=way * .8) + .9) / .4) , .82 * reach(9, 56) * sig((M.noise(40, 81, across=3, angle=way * .8) + .8) / .4), .85 * reach(4, 24)]
    from scipy.ndimage import label
    lb, n_ = label(ok & (am[0] > .12)); ar = np.bincount(lb.ravel()) * H * H; ok = ok & (ar[lb] > 330) & (np.hypot(M.x - 107, M.y - 266) > 8); am = [x * .96 for x in am]
    S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((16, 110), (12, 80), (8, 50), (4, 26)))): S += lay(np.where(ok & (out > .52 * w + .15), am[i], 0) * M.on, ang, w, c, 260000, lg, (.12, .16, .22, .4)[i], 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "a" in sys.argv: S, z = a(); look("6a", S, z, [(200, 150), (390, 80), (150, 300)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(); L18.save("a05-silt", S, "Things lay in running water and are gone. Only the silt that settled in their shelter is drawn: heavy grains close behind them, light ones far down.", T8, z)
