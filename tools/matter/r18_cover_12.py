"Two broken plates stood upright before three lamps and are gone; each lamp's shadow is one ink."
import pickle
from r18_cover_5 import *
from scipy.ndimage import gaussian_filter as _gf0
TB = pickle.load(open(".local/matter/out/r18-cover/work/tauts2.pkl", "rb"))
def plate(sd, size, deg, flip=False):
    "The plate seen from the front: solid, softened for every height; returns look-up f(u, z, blur)."
    q = A(TB[sd]); q = q - (q.min(0) + q.max(0)) / 2; q = q * size / np.ptp(q, 0).max() * ([-1, 1] if flip else [1, 1]); c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg)); q = q @ A([[c, s], [-s, c]]); q[:, 1] = q[:, 1].max() - q[:, 1]; g = shapely.make_valid(Polygon(q)); g = unary_union([e for e in shapely.get_parts(g) if e.geom_type == "Polygon" and e.area > 30]); shapely.prepare(g); u, z = np.meshgrid(np.arange(-420, 421.), np.arange(-120, 620.)); m = shapely.contains_xy(g, u, z).astype(float); sg = A([.01, 2., 4., 8., 14., 22., 32.]); B = np.stack([m] + [_gf0(m, s_) for s_ in sg[1:]])
    return lambda U, Z, b: map_coordinates(B, [np.interp(b, sg, np.arange(7.)), Z + 120, U + 420], order=1, mode="constant")
def dith(v, M, way, sd):
    "Fading by leaving strokes out: a stroke is there where the shade beats its own small threshold."
    n = M.noise(26, sd, across=1.5, angle=way); from scipy.special import ndtr; t = ndtr(n / n.std()); return np.where(v > .08 + .6 * t, np.minimum(v * 1.12, .95), 0)
def a(size=(594, 420), PENS=(("#D3B48C", 1.5), ("#7C9A94", 1.), ("#8A4560", .7)), things=((2567, 300, 190, False, (176, 384), -.1), (2533, 270, 155.5, False, (424, 262), .3)), lamps=((-2.25, .98, .0010, .085), (-1.62, 1.12, .0006, .055), (-.98, .9, .0012, .03))):
    M = Mat(size, 10.); am = []; angs = []; r_ = [M.fract(40, 5 + i, 3) for i in range(3)]
    P = [(plate(sd, sz, dg, fl), at, ft) for sd, sz, dg, fl, at, ft in things]
    for i, (way, long, wide, soft) in enumerate(lamps):
        T = np.zeros(M.x.shape); an = np.full(M.x.shape, way)
        for f, at, ft in P:
            e, d = A([np.cos(ft), np.sin(ft)]), A([np.cos(way), np.sin(way)]) * long; X, Y_ = M.x - at[0], M.y - at[1]; D = e[0] * d[1] - e[1] * d[0]; u, z = (X * d[1] - Y_ * d[0]) / D, (e[0] * Y_ - e[1] * X) / D
            u = u / (1 + wide * np.clip(z, 0, None)); v = f(u, z, np.clip(z, 0, None) * soft) * (z > -.5); v = v * (1 - .32 * np.clip(z / 230, 0, 1)); T = np.maximum(T, v)
        am.append(T * (.9, .86, .8)[i] * (1 + .14 * r_[i])); angs.append(an + .1 * M.fract(90, 15 + i, 2))
    S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((18, 120), (12, 90), (9, 70)))): S += lay(np.where(am[i] > .04, dith(am[i], M, lamps[i][0], 31 + i), 0) * M.on, angs[i], w, c, 260000, lg, .06, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "a" in sys.argv: S, z = a(); look("12a", S, z, [(150, 320), (400, 240), (200, 120)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(); L18.save("a10-three-lamps", S, "Two broken plates stood upright on the paper before three lamps and are gone. Each lamp's shadow is one ink: together almost black at the foot, coming apart and going soft with height.", T8, z)
