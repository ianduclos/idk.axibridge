"A tube goes under a ruled skin. The skin is stretched over it (membrane on an obstacle); rows are pushed by its height, never drawn as relief twice."
from r17_skin_lib import *
import sys, numba as nb
from scipy.ndimage import map_coordinates
@nb.njit(cache=True)
def drape(o, it, tx, ty, k):
    h = o.copy(); ny, nx = o.shape; c = 1. / (2 * tx + 2 * ty + k)
    for _ in range(it):
        for p in (0, 1):
            for j in range(1, ny - 1):
                for i in range(1 + (j + p) % 2, nx - 1, 2):
                    v = c * (tx * (h[j, i - 1] + h[j, i + 1]) + ty * (h[j - 1, i] + h[j + 1, i])); v = h[j, i] + 1.6 * (v - h[j, i]); h[j, i] = v if v > o[j, i] else o[j, i]
    return h
def under(tubes, size, g=1.5, k=.004, tx=1., ty=1., it=900):
    "tubes: (path, half-width, how near the skin 0..1). Height of the skin, mm, on a grid of g."
    from scipy.spatial import cKDTree
    y, x = np.mgrid[0:size[1] + g:g, 0:size[0] + g:g]; o = np.zeros(x.shape)
    for p, r, up in tubes:
        d, i = cKDTree(p).query(np.c_[x.ravel(), y.ravel()]); r, up = np.broadcast_to(r, len(p)), np.broadcast_to(up, len(p)); o = np.maximum(o, (np.sqrt(np.maximum(r[i] ** 2 - d ** 2, 0)) + r[i] * (d < r[i])).reshape(x.shape) * up[i].reshape(x.shape))
    return drape(o, it, tx, ty, k)
def skin(h, size, pitch, w, c, push, ang=0., bow=0., g=1.5, vs=None):
    "Rows pushed by the height; where they would run into each other they stack side by side."
    m = A(size) / 2; R = np.hypot(*size) / 2 + 20; s = np.arange(-R, R, .6); v = np.arange(-R, R, pitch) if vs is None else vs; u = A([np.cos(ang), np.sin(ang)]); n = A([-u[1], u[0]]); out = []; last = None
    for z in v:
        off = z + bow * (s / R) ** 2 * R; q = m + s[:, None] * u + off[:, None] * n; H = map_coordinates(h, [q[:, 1] / g, q[:, 0] / g], order=1, mode="nearest"); t = off - push * H
        if last is not None: t = np.maximum(t, last + w * .97)
        last = t; out.append(line(m + s[:, None] * u + t[:, None] * n, w, c))
    return out
def t1():
    sz = L.A2; t = curve((585, 60), (520, 120), (470, 100), (410, 150), (330, 130), (250, 190), (270, 290), (170, 320), (110, 240), step=.6); u = along(t) / along(t)[-1]
    r = 6 + 5 * np.exp(-((u - .28) / .1) ** 2) + 13 * np.exp(-((u - 1.) / .07) ** 2) + 3 * np.sin(u * 9) ** 2
    i0 = np.searchsorted(u, .27); up = np.interp(u, [.27, .3, .45, .6, .72, .9, 1], [1, 1, .8, .45, .3, .75, .9])
    h = under([(t[i0:], r[i0:], up[i0:])], sz); S = skin(h, sz, 1.5, .5, K, .62, np.radians(-7), .05)
    edge = shapely.Polygon(np.vstack([curve((452, -40), (440, 60), (476, 150), (438, 260), (470, 372), (300, 402), (120, 388), (36, 300), (60, 130), (20, 20), (120, -60)), ])).buffer(0)
    P = Pile(); P.S = inside(S, edge); P.S = L.crop(P.S, (12, 12, 570, 396))
    k = slice(0, np.searchsorted(u, .30)); q, rr = t[k], r[k]; b = body(q, rr)
    P.put(b, lock(q, rr, .7, K, 33, .66, seed=2), 1.2, cut=False)
    return L.crop(P.S, (12, 12, 570, 396)), [(380, 60, 120, 100), (90, 190, 130, 110)]
def stiff(h, pts, half, top, size, g=1.5):
    "A bar with square elbows as an obstacle: flat top, steep sides."
    y, x = np.mgrid[0:size[1] + g:g, 0:size[0] + g:g]; b = shapely.LineString(pts).buffer(half, cap_style="flat", join_style="mitre"); d = shapely.distance(shapely.boundary(b), shapely.points(x, y)) * shapely.contains_xy(b, x, y)
    return np.maximum(h, top * np.minimum(d / 3., 1))
def t2():
    sz = L.A2; t = curve((560, 398), (574, 300), (500, 262), (524, 160), (470, 96), (380, 118), (300, 150), step=.6); u = along(t) / along(t)[-1]
    from scipy.interpolate import PchipInterpolator as PI
    r = PI([0, .2, .42, .58, .74, .86, 1], [1.2, 4, 11, 7, 17, 13, 8])(u); i0 = np.searchsorted(u, .66)
    from scipy.spatial import cKDTree
    g = 1.5; y, x = np.mgrid[0:sz[1] + g:g, 0:sz[0] + g:g]; d, i = cKDTree(t[i0:]).query(np.c_[x.ravel(), y.ravel()]); rr, uu = r[i0:][i], u[i0:][i]; o = (np.sqrt(np.maximum(rr ** 2 - d ** 2, 0)) * 1.7 * np.interp(uu, [.8, 1], [1, .5])).reshape(x.shape)
    o = stiff(o, [(312, 146), (196, 118), (226, 262), (122, 284), (112, 236)], 9, 15, sz); h = drape(o, 700, 1., 1., .02)
    hem = curve((392, -20), (404, 60), (446, 150), (424, 262), (330, 350), (318, 440)); edge = shapely.Polygon(np.vstack([hem, [(84, 440), (34, -20)]])).buffer(0)
    P = Pile(); q = slice(0, np.searchsorted(u, .9)); P.S = lock(t[q], r[q], .7, K, 65, .68, warp=lambda v: v + .1 * np.sin(np.pi * v + 1), seed=2)
    P.put(edge, skin(h, sz, 1.4, .5, K, .62, np.radians(-7), .05), 1.3)
    return L.crop(P.S, (14, 14, 566, 392)), [(380, 60, 120, 100), (90, 190, 170, 110)]
def t3():
    from scipy.interpolate import PchipInterpolator as PI; from scipy.spatial import cKDTree
    sz = L.A2; g = .75; t = curve((548, 404), (560, 290), (566, 170), (528, 62), (452, 74), (400, 142), (322, 158), step=.6); u = along(t) / along(t)[-1]
    r = PI([0, .3, .48, .62, .76, .86, 1], [.5, 3.2, 8, 19, 11, 14, 8])(u); i0 = np.searchsorted(u, .68)
    y, x = np.mgrid[0:sz[1] + g:g, 0:sz[0] + g:g]; d, i = cKDTree(t[i0:]).query(np.c_[x.ravel(), y.ravel()]); rr, uu = r[i0:][i], u[i0:][i]; o = (np.sqrt(np.maximum(rr ** 2 - d ** 2, 0)) * 1.8 * np.interp(uu, [.8, 1], [1, .5])).reshape(x.shape)
    o = gaussian_filter1d(gaussian_filter1d(stiff(stiff(o, [(334, 150), (150, 104), (176, 232)], 8, 15, sz, g), [(164, 226), (262, 250), (248, 306)], 15, 11, sz, g), 1.3, axis=0), 1.3, axis=1); h = drape(o, 1500, 1., 1., .004)
    hem = curve((372, -20), (398, 60), (440, 150), (412, 262), (366, 340), (376, 440)); edge = shapely.Polygon(np.vstack([hem, [(96, 440), (30, -20)]])).buffer(0)
    k = np.arange(400); vs = -290 + np.cumsum(1.4 + 5.5 * ease(np.clip((k - 285) / 70, 0, 1)) ** 1.5); print(vs[[200, 285, 330]])
    P = Pile(); q = slice(0, np.searchsorted(u, .9)); P.S = lock(t[q], r[q], .7, K, 65, .68, warp=lambda v: v + .1 * np.sin(np.pi * v + 1), seed=2)
    P.put(edge, skin(h, sz, 1.4, .5, K, .62, np.radians(-7), .05, g, vs), 1.3)
    return L.crop(P.S, (13, 13, 568, 394)), [(370, 60, 120, 100), (130, 90, 170, 130), (150, 200, 140, 120)]
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(show("q3-" + n, r[0], T, *([r[2]] if len(r) > 2 else []), boxes=r[1]))
