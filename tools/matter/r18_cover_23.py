"A copy of a copy of a copy, each one larger and blunter."
from r18_cover_14 import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt, shift as _sh
def copies(sd, n=5, N=520, seed=1, gain=9., blur=3.2, flip=False):
    "The plate as four ink maps on an N x N field (plate size = 400 cells), then copied again and again."
    r = np.random.default_rng(seed); g = cut(sd, 400, 0, (N / 2, N / 2), flip); shapely.prepare(g); y, x = np.mgrid[0:N, 0:N] + .5; on = shapely.contains_xy(g, x, y).astype(float); F = lambda s, k: (lambda a_: a_ / a_.std())(_gf0(np.random.default_rng(seed * 50 + k).normal(size=(N, N)), s)); st = lambda a, k: (lambda q: q / q.std())(map_coordinates(np.random.default_rng(seed * 70 + k).normal(size=(N, 40)), [(-x * np.sin(a) + y * np.cos(a)) % (N - 1) / 1.8, (x * np.cos(a) + y * np.sin(a)) / 42 % 38], order=1))
    w, m, f = F(48, 1), F(17, 2), F(5, 3); C = [on * (.55 + .3 * sig((w + .4 * m) / .3)), on * sig((m + .6 * w + .3 * st(.7, 1) - .1) / .22), on * sig((-w + .7 * F(14, 4) + .35 * st(.7, 2) - .25) / .2), on * sig((F(11, 5) + .5 * f + .5 * w - 1.0) / .16)]; out = [C]
    for k in range(n - 1):
        D = []
        for i, c in enumerate(C):
            b = _gf0(_sh(c, r.normal(0, 3.2 + 1.5 * k, 2), order=1), blur * (1 + .55 * k)) + .07 * F(4 + 2 * k, 20 + 9 * k + i) * _gf0(on, 6); D.append(sig((b - (.5, .5, .47, .40)[i] + .0 * k) * gain * (1 + .5 * k) / 2.2))
        soot = np.clip(D[3] + .5 * (D[1] * D[2]) * (.35 + .2 * k), 0, 1); D[3] = soot; C = D; out.append(C)
    return out
LAY = {"a": (2487, [(96, (352, 196), 30), (138, (222, 118), -20), (200, (452, 92), 75), (292, (486, 318), 150), (470, (92, 330), -35)]), "b": (2440, [(92, (330, 214), 0), (134, (238, 92), 60), (206, (424, 98), -35), (300, (470, 330), 30), (480, (80, 320), -80)]), "c": (2533, [(92, (318, 206), 20), (140, (214, 100), -40), (215, (424, 104), 60), (300, (490, 322), 140), (470, (104, 344), 10)])}
def a(name="a", size=(594, 420), PENS=(("#DDB9A4", 1.5), ("#87914F", 1.), ("#4C6E8F", .7), ("#2A2530", .7)), seed=1, cap=2.1):
    sd, L = LAY[name]; G = copies(sd, len(L), seed=seed); M = Mat(size, 10.); am = np.zeros((4,) + M.x.shape); ang = np.full(M.x.shape, .7); taken = np.zeros(M.x.shape, bool); S = []
    for q in range(len(L)):                                                     # the small ones lie on the large ones
        sz, at, dg = L[q]; c, s = np.cos(np.radians(dg)), np.sin(np.radians(dg)); X, Y_ = M.x - at[0], M.y - at[1]; u, v = (c * X + s * Y_) * 400 / sz + 260, (-s * X + c * Y_) * 400 / sz + 260; P_ = [map_coordinates(m, [v - .5, u - .5], order=1, mode="constant") for m in G[q]]; body = np.max(P_, 0) > .3; free = body & ~taken; taken |= _edt(~body) * H < 2.2
        for i in range(4): am[i] = np.where(free, P_[i], am[i])
        ang = np.where(free, np.radians(dg) + .7 + .25 * q + .1 * M.fract(60, 60 + q, 2), ang)
    am = am * A([.85, .95, .95, 1.])[:, None, None]; low = np.minimum(1, cap / np.maximum(am.sum(0), .01))
    for i, ((c, w), lg) in enumerate(zip(PENS, ((12, 90), (8, 70), (6, 56), (5, 50)))): de = _edt(am[i] > .3) * H; S += lay(np.where((am[i] > .3) & (de > .4 * w), am[i] * low, 0) * M.on, ang + (0, .12, -.1, .45)[i], w, c, 300000, lg, .08, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "l" in sys.argv: n_ = sys.argv[-1]; S, z = a(n_); look("23-" + n_, S, z, [(310, 175), (400, 60), (60, 280)])
