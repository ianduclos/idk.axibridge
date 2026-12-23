"Plates strewn with sand hear four tones; the sand gathers where a plate stands still."
import pickle
from r18_cover_5 import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
from scipy.sparse.linalg import eigsh
TB = pickle.load(open(".local/matter/out/r18-cover/work/tauts2.pkl", "rb"))
def cut(sd, size, deg, at, flip=False):
    q = A(TB[sd]); q = q - (q.min(0) + q.max(0)) / 2; q = q * size / np.ptp(q, 0).max() * ([-1, 1] if flip else [1, 1]); c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg)); g = shapely.make_valid(Polygon(q @ A([[c, s], [-s, c]]) + at)); g = unary_union([e.buffer(0) for e in shapely.get_parts(g) if e.geom_type == "Polygon" and e.area > 20]).buffer(1.2).buffer(-.6); return max(shapely.get_parts(g), key=lambda e: e.area)
def ring(g, tones, h=2.):
    "Free plate: the way it swings nearest to each tone (wave length in mm)."
    x0, y0, x1, y1 = g.bounds; x, y = np.meshgrid(np.arange(x0 - 6, x1 + 6, h), np.arange(y0 - 6, y1 + 6, h)); shapely.prepare(g); on = shapely.contains_xy(g, x, y); n = on.sum(); I = -np.ones(on.shape, int); I[on] = np.arange(n); r, c = [], []
    for a, b in ((I[:, :-1], I[:, 1:]), (I[:-1], I[1:])): w = (a >= 0) & (b >= 0); r += [a[w], b[w]]; c += [b[w], a[w]]
    r, c = np.concatenate(r), np.concatenate(c); W = sp.csr_matrix((np.ones(len(r)), (r, c)), (n, n)); L_ = (sp.diags(np.asarray(W.sum(1)).ravel()) - W) / h ** 2; out = []
    for lam in tones:
        k2 = (2 * np.pi / lam) ** 2; v, V = eigsh(L_.tocsc(), k=5, sigma=k2, which="LM"); a = 1 / (np.abs(v - k2) + .35 * k2); f = V @ (a * A([1, -.8, .9, .7, -.6])); f /= np.sqrt((f ** 2).mean()); F = np.zeros(on.shape); F[on] = f
        for _ in range(3): m = _gf0(on.astype(float), 1.); F = np.where(on, F, _gf0(F, 1.) / np.maximum(m, 1e-6))
        out.append((F, x0 - 6, y0 - 6, h))
    return out
def a(size=(594, 420), PENS=(("#D8C9A6", 1.5), ("#A9A3B4", 1.), ("#8E5B3C", .7), ("#2F4152", .5)), tones=(300, 210, 150, 104)):
    P = [cut(2576, 400, 12, (200, 120)), cut(2533, 330, -70, (468, 300)), cut(2611, 270, 96, (180, 330)), cut(2411, 230, -40, (520, 70))]
    M = Mat(size, 10.); am = [np.zeros(M.x.shape) for _ in PENS]; ang = [np.zeros(M.x.shape) for _ in PENS]; taken = np.zeros(M.x.shape, bool)
    for g in P:
        shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y) & ~taken; taken |= _edt(~shapely.contains_xy(g, M.x, M.y)) * H < 1.8; de = _edt(on) * H
        for i, (F, x0, y0, h) in enumerate(ring(g, tones)):
            f = map_coordinates(F, [(M.y - y0) / h, (M.x - x0) / h], order=1, mode="nearest"); wd = (1.1, .34, .24, .13)[i]; loc = np.sqrt(gaussian_filter(np.where(on, f * f, 0), 60) / np.maximum(gaussian_filter(on.astype(float), 60), .02)) + .15; f = f / loc; band = np.exp(-np.abs(f) / wd) * (.85 + .15 * M.fract(14, 51 + i, 4)); gy, gx = np.gradient(gaussian_filter(f, 2)); t = np.arctan2(gy, gx) + np.pi / 2; w = PENS[i][1]
            x = (.85 * band, .85 * band, .9 * band, .8 * band)[i]; am[i] = np.where(on & (de > .52 * w + .25), x, am[i]); ang[i] = np.where(on, t, ang[i])
    S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((8, 40), (6, 30), (5, 22), (4, 16)))): S += lay(np.where(am[i] > .2, am[i] * (1 + .15 * M.fract(9, 41 + i, 3)), 0) * M.on, ang[i], w, c, 260000, lg, (.5, .6, .6, .6)[i], 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "a" in sys.argv: S, z = a(); look("13a", S, z, [(120, 60), (420, 260), (160, 300)])
