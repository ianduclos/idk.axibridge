"""Friction. A height field in mm, paper stretched over it, and hands that rub. Ink stays where the paper is held up against the pressure of that moment.
    G = Field()                       grid over the sheet; G.x, G.y
    H = heights (0 = table)           materials: fibres(), pits(), creases(), tooth()
    K = drape(H, sag, reach)          0..1: how firmly the paper lies on what is under it (near a tall edge it hangs free)
    S = rub(K, pen, colour, force(xy), bouts...)
"""
from r17_rib_kit import *
from scipy.ndimage import gaussian_filter, maximum_filter, map_coordinates, zoom
from scipy.spatial import cKDTree
class Field:
    def __init__(s, size=L.A2, d=.3, seed=1):
        s.d = d; s.W, s.H = size; s.n = (int(s.H / d) + 1, int(s.W / d) + 1); s.y, s.x = np.mgrid[:s.n[0], :s.n[1]] * d; s.r = np.random.default_rng(seed)
    def smooth(s, mm, seed=0, aspect=1.):
        "Soft noise of one size, variance 1. Made coarse and enlarged."
        r = np.random.default_rng(seed); c = max(s.d, mm / 5); h, w = int(s.H / c) + 9, int(s.W / c) + 9; g = gaussian_filter(r.normal(size=(h, w)), mm / c * .5); g = (g - g.mean()) / g.std(); q = 4 if mm > 12 else 1
        if q == 1: return map_coordinates(g, [s.y / c + 3, s.x / c + 3], order=3, output=np.float32)
        b = map_coordinates(g, [s.y[::q, ::q] / c + 3, s.x[::q, ::q] / c + 3], order=3, output=np.float32); return map_coordinates(np.pad(b, ((0, 1), (0, 1)), mode="edge"), [s.y / s.d / q, s.x / s.d / q], order=1, output=np.float32)     # smooth on a grid of 1.2 mm, then filled in: ten times cheaper
    def at(s, g, p): return map_coordinates(g, [p[:, 1] / s.d, p[:, 0] / s.d], order=1, mode="nearest")
    def mask(s, g):
        "Signed distance to a shapely area, + inside."
        from scipy.ndimage import distance_transform_edt as E
        m = shapely.contains_xy(g, s.x, s.y); return np.where(m, E(m), -E(~m)) * s.d
def sample(n, uv, ds):
    "Look a noise picture up at coordinates uv (mm), wrapped."
    return map_coordinates(n, [uv[1] / ds % n.shape[0], uv[0] / ds % n.shape[1]], order=1, mode="grid-wrap")
def fibres(G, angle, seed, period=3.2, bend=26., knots=()):
    "Worn wood: hard rings stand up, soft ones are worn away, and they part round the knots."
    u = G.x * np.cos(angle) + G.y * np.sin(angle); v = -G.x * np.sin(angle) + G.y * np.cos(angle); v = v + bend * G.smooth(120, seed) * .5 + 2.2 * G.smooth(24, seed + 1)
    for kx, ky, R in knots: a, b = G.x - kx, G.y - ky; du, dv = a * np.cos(angle) + b * np.sin(angle), -a * np.sin(angle) + b * np.cos(angle); q = np.exp(-(du / (2.4 * R)) ** 2 - (dv / R) ** 2); v = v + np.sign(dv + 1e-6) * R * 1.1 * q * (1 - np.exp(-np.abs(dv) / (R * .35)))
    w = v / period + .55 * G.smooth(70, seed + 2); f = w % 1; ring = np.where(f < .78, (f / .78) ** 1.6, 1 - (np.clip(f - .78, 0, 1) / .22) ** .8)
    r = np.random.default_rng(seed + 3); fine = gaussian_filter(r.normal(size=(1200, 1200)), (1.1, 16), mode="wrap"); fine /= fine.std()
    return .75 * ring + .16 * sample(fine, (u, v), .3)
def pits(G, seed, n=9000, lo=.7, hi=5.):
    "Stone eaten by weather: hollows of all sizes, some run into each other."
    r = np.random.default_rng(seed); h = np.ones(G.n)
    for R in np.geomspace(hi, lo, 6):
        m = int(n * (lo / R) ** 1.35); c = r.uniform([0, 0], [G.W, G.H], (m, 2)); keep = G.at(G.smooth(55, seed + 5), c) > r.normal(0, .8, m); d = cKDTree(c[keep]).query(np.c_[G.x.ravel(), G.y.ravel()], distance_upper_bound=R * 1.2, workers=2)[0].reshape(G.n) / R; h = np.minimum(h, np.clip(d + .15 * G.smooth(1.6, seed + 9), 0, 1.1) ** 1.5)
    return h + .1 * G.smooth(1.4, seed + 11)
def creases(G, seed, n=5, size=60.):
    "Something folded and crushed: flat facets, ridges that run straight and stop."
    r = np.random.default_rng(seed); h = 0.
    for k in range(n):
        s = size * .62 ** k
        for _ in range(3): a = r.uniform(0, np.pi); c = G.x * np.cos(a) + G.y * np.sin(a) + s * .55 * G.smooth(s * 2.2, int(r.integers(1e6))); f = np.abs((c / s + r.random()) % 2 - 1); h = h + f * .62 ** k * (.5 + .5 * np.tanh(2 * G.smooth(s * 2.5, int(r.integers(1e6)))))
    h -= h.min(); return h / h.max()
def drape(H, sag=1.6, reach=5., G=None):
    d = G.d; k = int(reach / d) | 1; E = gaussian_filter(maximum_filter(H, k), reach / d * .45); return np.clip(1 - (E - H) / sag, 0, 1.2)
def rub(G, K, pen, c, force, n, seed, aim, spread=.5, long=(26, 62), rows=(14, 40), gap=1.25, bow=.16, grit=.06, least=None):
    """n bouts. A bout is one place where the hand goes to and fro: strokes with a wrist in them, all bent the same way. force(p): 0..1. aim(p): direction, radians."""
    r = np.random.default_rng(seed); out = []; least = least or pen * 1.1; live = maximum_filter((K > .05).astype(np.float32), int(8 / G.d))
    done = np.zeros((int(G.H / 6) + 2, int(G.W / 6) + 2))                 # where the hand has been, so that it goes where it hasn't
    while n > 0:
        q = r.uniform([0, 0], [G.W, G.H], (24, 2)); f = force(q) * (G.at(live, q) > 0); f = np.where(f > .02, f + .1, 0) / (.25 + done[(q[:, 1] / 6).astype(int), (q[:, 0] / 6).astype(int)]); o = q[np.argmax(f)]; n -= 1
        if f.max() <= 0: continue
        yy, xx = np.mgrid[:done.shape[0], :done.shape[1]] * 6; done += np.exp(-((xx - o[0]) ** 2 + (yy - o[1]) ** 2) / 16 ** 2)
        a = float(aim(o[None])[0]) + r.normal(0, spread); u = A([np.cos(a), np.sin(a)]); m = A([-u[1], u[0]]); l = r.uniform(*long); k = int(r.integers(*rows)); b = bow * r.choice([-1, 1]) * r.uniform(.5, 1.5); q = -k / 2 * pen * gap; e = r.normal(0, l * .06, (k + 4, 2)); e = gaussian_filter1d(e, 1., axis=0) * 1.5; slip = 0.
        for i in range(k):
            q += pen * gap * r.gamma(6, 1 / 6); slip += r.normal(0, l * .02); env = np.sqrt(max(0, 1 - (2 * i / k - 1) ** 2)) * .55 + .45; h = l / 2 * env; x = np.arange(-h + e[i, 0] + slip, h + e[i, 1] + slip, .3)
            if len(x) < 8: continue
            p = o + x[:, None] * u + (q + b * x * x / l)[:, None] * m; t = np.linspace(0, 1, len(x)); P = force(p) * (.62 + .38 * np.sin(np.pi * t) ** .6) * (.82 + .18 * env) + r.normal(0, .035); on = G.at(K, p) + r.normal(0, grit) + grit * gaussian_filter1d(r.normal(size=len(x)), 1.6) * 1.9 > 1 - P; g = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
            for s, z in zip(g[::2], g[1::2]):
                if (z - s) * .3 > least: out.append(dict(p=p[s:z][:: 2] if z - s > 6 else p[s:z], w=pen, c=c))
    return out
def close(name, S, boxes, size=L.A2, ppmm=26):
    "Crops of 60 x 45 mm, big."
    from PIL import Image
    ims = [L.paint([s for s in S if (s["p"].max(0) > [b[0] - 3, b[1] - 3]).all() and (s["p"].min(0) < [b[0] + 63, b[1] + 48]).all()], size, ppmm, (b[0], b[1], 60, 45)) for b in boxes]; w, h = ims[0].size; Z = Image.new("RGB", (w * len(ims) + 10 * (len(ims) - 1), h), "#888"); [Z.paste(i, (k * (w + 10), 0)) for k, i in enumerate(ims)]; f = L.OUT / T / "work" / f"{name}-close.jpg"; Z.save(f, quality=88); return f
