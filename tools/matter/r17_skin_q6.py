"A loop under tension and suction, held off by stiff things. Every line is one equilibrium; on a stiff thing line k keeps its place in the pile."
from r17_skin_lib import *
import sys, numba as nb, shapely.affinity as F
@nb.njit(cache=True)
def settle(q, D, GX, GY, g, off, p, it, dt):
    n = len(q); ny, nx = D.shape
    for _ in range(it):
        o = q.copy(); L_ = 0.
        for i in range(n): L_ += np.hypot(o[i, 0] - o[i - 1, 0], o[i, 1] - o[i - 1, 1])
        h = L_ / n
        for i in range(n):
            a, b = o[i - 1], o[(i + 1) % n]; tx, ty = (b[0] - a[0]) / (2 * h), (b[1] - a[1]) / (2 * h)
            x = o[i, 0] + dt * ((a[0] + b[0] - 2 * o[i, 0]) - p * h * h * -ty * -1.); y = o[i, 1] + dt * ((a[1] + b[1] - 2 * o[i, 1]) - p * h * h * tx * -1.)
            fx, fy = min(max(x / g, 0), nx - 2), min(max(y / g, 0), ny - 2); I, J = int(fx), int(fy); u, v = fx - I, fy - J
            d = (1 - v) * ((1 - u) * D[J, I] + u * D[J, I + 1]) + v * ((1 - u) * D[J + 1, I] + u * D[J + 1, I + 1])
            if d < off:
                gx = (1 - v) * (D[J, I + 1] - D[J, I]) + v * (D[J + 1, I + 1] - D[J + 1, I]); gy = (1 - u) * (D[J + 1, I] - D[J, I]) + u * (D[J + 1, I + 1] - D[J, I + 1]); m = np.hypot(gx, gy) + 1e-9; x += gx / m * (off - d); y += gy / m * (off - d)
            q[i, 0] = x; q[i, 1] = y
    return q
def dist(gs, size, g=1.):
    y, x = np.mgrid[0:size[1] + g:g, 0:size[0] + g:g]; pt = shapely.points(x, y); u = unary_union(gs); return shapely.distance(shapely.boundary(u), pt) * np.where(shapely.contains_xy(u, x, y), -1, 1)
def rect(x, y, w, h, a): return F.rotate(shapely.box(x - w / 2, y - h / 2, x + w / 2, y + h / 2), a).buffer(-1).buffer(1)
def shrink(things, size, K_, w, pmax, how=1.6, n=1500, g=1.):
    D = dist(things, size, g); hull = unary_union(things).convex_hull.buffer(w * K_ + 1); q = shapely.get_coordinates(hull.exterior.segmentize(1.)); q = closedres(q, n); out = []
    if shapely.Polygon(q).exterior.is_ccw: q = q[::-1].copy()
    for k in range(K_): q = settle(q, D, 0, 0, g, (K_ - k) * w * .96 + .3, pmax * (k / (K_ - 1)) ** how, 9000, .24); q = closedres(q, n); out.append(q.copy())
    return out
def closedres(q, n): q = np.vstack([q, q[:1]]); s = along(q); t = np.linspace(0, s[-1], n, endpoint=False); return np.c_[np.interp(t, s, q[:, 0]), np.interp(t, s, q[:, 1])]
def t1():
    T0 = [rect(84, 86, 58, 13, 35), rect(540, 70, 16, 44, 12), rect(498, 356, 70, 20, -28), rect(120, 338, 13, 50, 8), rect(330, 214, 54, 12, 62)]
    qs = shrink(T0, L.A2, 42, .4, .0072); S = [line(np.vstack([q, q[:1]]), .4, K) for q in qs]
    for k, b in enumerate(T0): S += flat_(b, 1., K, np.radians((35, 102, -28, 98, 62)[k]))
    print([shapely.Polygon(q).area for q in qs[::10]]); return L.crop(S, (9, 9, 576, 402)), [(60, 60, 90, 70), (290, 160, 110, 100)]
def flat_(g, w, c, ang): x0, y0, x1, y1 = g.bounds; return inside(rows((x0 - 5, y0 - 5, x1 - x0 + 10, y1 - y0 + 10), w * .92, w, c, ang), g)
def t2():
    T0 = [rect(52, 262, 50, 10, 72), rect(236, 52, 66, 14, -18), rect(560, 116, 12, 56, 6), rect(424, 366, 46, 22, 40), rect(292, 226, 44, 9, 28)]
    qs = shrink(T0, L.A2, 46, .4, -.0068, 1.0); S = [line(np.vstack([q, q[:1]]), .4, K) for q in qs]
    for k, b in enumerate(T0): S += flat_(b, 1., K, np.radians((72, -18, 96, 40, 28)[k]))
    print([round(shapely.Polygon(q).area) for q in qs[::6]], shapely.LinearRing(qs[-1]).is_simple); return L.crop(S, (9, 9, 576, 402)), [(20, 210, 110, 100), (380, 300, 110, 90)]
def tighten(things, size, ps, w, n=1700, g=1.):
    D = dist(things, size, g); K_ = len(ps); q = shapely.get_coordinates(unary_union(things).convex_hull.buffer(w * K_ + 1).exterior.segmentize(1.)); q = closedres(q, n); out = []
    if shapely.Polygon(q).exterior.is_ccw: q = q[::-1].copy()
    for k in range(K_): q = settle(q, D, 0, 0, g, (K_ - k) * w * .96 + .3, ps[k], 14000 if k == 0 else 6000, .24); q = closedres(q, n); out.append(q.copy())
    return out
def t3():
    T0 = [rect(108, 236, 24, 128, 14), rect(500, 104, 46, 11, -34), rect(414, 338, 11, 26, 20)]; k = np.linspace(0, 1, 54); ps = .0030 - .0104 * (1 - (1 - k) ** 1.7)
    qs = tighten(T0, L.A2, ps, .4); S = [line(np.vstack([q, q[:1]]), .4, K) for q in qs]
    for i, b in enumerate(T0): S += flat_(b, 1., K, np.radians((104, -34, 110)[i]))
    print([round(shapely.Polygon(q).area) for q in qs[::8]], shapely.LinearRing(qs[-1]).is_simple, np.vstack(qs).min(0), np.vstack(qs).max(0)); return L.crop(S, (9, 9, 576, 402)), [(60, 150, 130, 110), (440, 50, 120, 100)]
def spring(p, L_, turn, ease_=2.2):
    "The last L_ mm of p let go: they curl by turn radians."
    s = along(p); a = s[-1] - L_
    if a < 5: return p
    d = np.diff(p, axis=0); th = turn * np.clip((s[1:] - a) / L_, 0, 1) ** ease_; c, z = np.cos(th), np.sin(th); return np.vstack([p[:1], p[0] + np.cumsum(np.c_[d[:, 0] * c - d[:, 1] * z, d[:, 0] * z + d[:, 1] * c], axis=0)])
def t4():
    T0 = [rect(94, 262, 27, 150, 13), rect(528, 86, 54, 12, -36), rect(432, 366, 11, 30, 24)]; k = np.linspace(0, 1, 58); ps = .0026 - .0086 * (1 - (1 - k) ** 1.6)
    qs = tighten(T0, L.A2, ps, .4, 1900); g = np.random.default_rng(11); S = []; tear = curve((330, 60), (318, 140), (346, 240), (338, 300))
    for i, q in enumerate(qs):
        ring_ = shapely.LineString(np.vstack([q, q[:1]])); x = shapely.intersection(ring_, shapely.LineString(tear[along(tear) < 215]).buffer(.3))
        if i < 17 or x.is_empty: S.append(line(shapely.get_coordinates(ring_), .4, K)); continue
        c = A(shapely.get_parts(x)[0].centroid.coords[0]); j = np.argmin(np.hypot(*(q - c).T)); r = np.roll(q, -j, axis=0); r = r[::-1] if r[60, 0] < r[0, 0] else r; r = res(r, .4)       # starts at the tear, runs right, comes back from the left
        w = 1.5 + 62 * ((i - 16) / 41) ** 1.3; s = along(r); r = r[(s > w * .35) & (s < s[-1] - w * .65 - 14 * g.random() ** 2)]
        f = (i - 16) / 41; r = spring(r, 14 + 60 * f * (.6 + .8 * g.random()), (.3 + 2.6 * f) * (.55 + .9 * g.random()) * (1 if g.random() < .8 else -.6)); S.append(line(r, .4, K))
    for i, b in enumerate(T0): S += flat_(b, 1., K, np.radians((103, -36, 114)[i]))
    print(shapely.LinearRing(qs[-1]).is_simple, np.vstack(qs).min(0), np.vstack(qs).max(0)); return L.crop(S, (9, 9, 576, 402)), [(240, 110, 150, 130), (470, 40, 110, 100)]
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(show("q6-" + n, r[0], T, *([r[2]] if len(r) > 2 else []), boxes=r[1]))
