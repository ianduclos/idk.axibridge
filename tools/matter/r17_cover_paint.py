"""Round 17, cover, after the turn: paint made of marks. Every pen has an amount it should lay at every place; marks are drawn one at a time where most is still missing,
follow a direction of their own, and stop where enough is already there. So marks answer each other and no row is ruled.
    M = Mat(size)                                  a grid of H mm cells over the sheet, with helpers for noise and for the path of a blade
    S = lay(T, ang, w, c, n, long, turn, seed)     T[j,i] amount (1 = a closed surface), ang[j,i] direction, long=(least, most) mm, turn: how much a mark wanders
"""
from r17_cover_lib import *
from r14_lib import crop, save
import numba as nb
from scipy.ndimage import gaussian_filter as _gf, map_coordinates
from scipy.spatial import cKDTree
H = .5
def gaussian_filter(a, k, **kw):
    "The same blur; wide ones on a wrapping grid are done by FFT, many times faster."
    if kw.get("mode") != "wrap" or max(np.atleast_1d(k)) < 5: return _gf(a, k, **kw)
    ky, kx = np.broadcast_to(k, 2); J, I = a.shape; g = lambda n, s, f: np.exp(-2 * (np.pi * s * f(n)) ** 2); return np.fft.irfft2(np.fft.rfft2(a) * g(J, ky, np.fft.fftfreq)[:, None] * g(I, kx, np.fft.rfftfreq)[None], s=a.shape)
@nb.njit(cache=True, fastmath=True)
def _lay(T, ang, w, n, lo, hi, turn, thr, seed, h, both, clear, maxpts):
    np.random.seed(seed); J, I = T.shape; cov = np.zeros((J, I), np.float32); pts = np.empty((maxpts, 2), np.float32); idx = np.empty(n + 1, np.int64); idx[0] = 0; k = 0; m = 0; ds = .45; R = max(1, int(np.ceil((w / 2 + clear) / h))); buf = np.empty((2, 4000, 2))
    dep = 1.05 * w * ds / (h * h)
    for _ in range(n):
        x0 = np.random.random() * I * h; y0 = np.random.random() * J * h; j = int(y0 / h); i = int(x0 / h)
        if T[j, i] - cov[j, i] < thr or T[j, i] < .02: continue
        L = lo + (hi - lo) * np.random.random() ** 2; a0 = ang[j, i] + np.random.normal() * turn * .6; cnt = [0, 0]
        s0 = 1 if np.random.random() < .5 else -1
        for side in range(2 if both else 1):
            x, y = x0, y0; d = 0.; sg = s0 * (1 if side == 0 else -1); bend = np.random.normal() * turn * .06; dev = a0 - ang[j, i]
            while d < L / (2 if both else 1) and cnt[side] < 3999:
                jj = int(y / h); ii = int(x / h)
                if jj < 0 or ii < 0 or jj >= J or ii >= I: break
                if T[jj, ii] - cov[jj, ii] < thr * .35 and d > 0: break
                buf[side, cnt[side], 0] = x; buf[side, cnt[side], 1] = y; cnt[side] += 1
                bend = bend * .96 + np.random.normal() * turn * .02; dev += bend; dev *= .985
                a = ang[jj, ii] + dev; x += sg * np.cos(a) * ds; y += sg * np.sin(a) * ds; d += ds
        c = cnt[0] + (cnt[1] - 1 if cnt[1] > 1 else 0)
        if c * ds < lo * .5 or c < 3 or m + c >= maxpts: continue
        b = m
        if cnt[1] > 1:
            for q in range(cnt[1] - 1, 0, -1): pts[m, 0] = buf[1, q, 0]; pts[m, 1] = buf[1, q, 1]; m += 1
        for q in range(cnt[0]): pts[m, 0] = buf[0, q, 0]; pts[m, 1] = buf[0, q, 1]; m += 1
        k += 1; idx[k] = m
        for q in range(b, m):
            jj = int(pts[q, 1] / h); ii = int(pts[q, 0] / h); tot = 0.; 
            for v in range(max(0, jj - R), min(J, jj + R + 1)):
                for u in range(max(0, ii - R), min(I, ii + R + 1)): tot += np.exp(-((v - jj) ** 2 + (u - ii) ** 2) / (.5 * R * R + .3))
            for v in range(max(0, jj - R), min(J, jj + R + 1)):
                for u in range(max(0, ii - R), min(I, ii + R + 1)): cov[v, u] += dep * np.exp(-((v - jj) ** 2 + (u - ii) ** 2) / (.5 * R * R + .3)) / tot
    return pts[:m], idx[:k + 1]
def lay(T, ang, w, c, n=200000, long=(2, 14), turn=.5, seed=1, thr=.3, both=True, clear=.25, tol=.03):
    p, i = _lay(T.astype(np.float32), np.broadcast_to(ang, T.shape).astype(np.float32), float(w), int(n), *map(float, long), float(turn), float(thr), seed, H, both, clear, 9_000_000)
    return [dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(p[a:b]), tol)), w=w, c=c) for a, b in zip(i[:-1], i[1:])]
class Mat:
    def __init__(s, size=L.A2, edge=9.):
        s.W, s.Hh = size; s.J, s.I = int(size[1] / H), int(size[0] / H); s.x, s.y = np.meshgrid((np.arange(s.I) + .5) * H, (np.arange(s.J) + .5) * H); s.P = np.stack([s.x, s.y], -1)
        s.on = ((s.x > edge) & (s.x < s.W - edge) & (s.y > edge) & (s.y < s.Hh - edge)).astype(float)
    def noise(s, mm, seed, across=None, angle=0.):
        "Soft noise, spread 1. across: a second scale, for grain that runs along `angle`."
        r = np.random.default_rng(seed)
        if across is None: g = gaussian_filter(r.normal(size=(s.J, s.I)), mm / H, mode="wrap"); return g / g.std()
        q = gaussian_filter(r.normal(size=(1700, 1700)), (across / H, mm / H), mode="wrap"); ca, sa = np.cos(angle), np.sin(angle); u, v = (s.x * ca + s.y * sa) / H, (-s.x * sa + s.y * ca) / H; q /= q.std(); return map_coordinates(q, [v % 1699, u % 1699], order=1, mode="wrap")
    def fract(s, mm, seed, n=4, fall=.6): g = sum(fall ** k * s.noise(mm / 2.1 ** k, seed + k) for k in range(n)); return g / g.std()
    def curl(s, mm, seed): f = s.noise(mm, seed); gy, gx = np.gradient(f); return np.arctan2(gx, -gy)
    def inside(s, g, soft=0.):
        shapely.prepare(g); m = shapely.contains_xy(g, s.x, s.y)
        if not soft: return m.astype(float)
        from scipy.ndimage import distance_transform_edt as E
        d = (E(m) - E(~m)) * H; return 1 / (1 + np.exp(-d / soft))
    def path(s, pts):
        "u: mm along a path, v: mm to its side, a: its direction, for every cell."
        q = res(A(pts, float), 1.); q = silk(q, 3, 1.); u = along(q); t = np.gradient(q, axis=0); t /= np.hypot(*t.T)[:, None]; d, i = cKDTree(q).query(s.P.reshape(-1, 2)); e = s.P.reshape(-1, 2) - q[i]; v = e[:, 0] * -t[i, 1] + e[:, 1] * t[i, 0]; du = (e * t[i]).sum(1)
        return (u[i] + du).reshape(s.J, s.I), v.reshape(s.J, s.I), np.arctan2(t[i, 1], t[i, 0]).reshape(s.J, s.I)
def streaks(u, v, seed, long=90., wide=1.1):
    "Grain a blade leaves: long along its way, narrow across."
    r = np.random.default_rng(seed); q = gaussian_filter(r.normal(size=(1200, 1600)), (wide / .5, long / 2.), mode="wrap"); q /= q.std(); return map_coordinates(q, [(v / .5) % 1199, (u / 2.) % 1599], order=1, mode="wrap")
sig = lambda x: 1 / (1 + np.exp(-np.clip(x, -40, 40)))
def crops(name, S, size, boxes): return show(name, S, T_, size, boxes)
T_ = "r17-cover"
from scipy.ndimage import distance_transform_edt as _edt
def edge(M, g, cut, seed=0, fur=8., lost=30.):
    """How much paint an area holds, and which way its marks lie near the contour. cut: 1 a cut edge, 0 furry, -1 lost (array). Returns amount, a function angle -> angle, depth inside (mm)."""
    shapely.prepare(g); m = shapely.contains_xy(g, M.x, M.y); d = (_edt(m) - _edt(~m)) * H; f = gaussian_filter(d, 3); gy, gx = np.gradient(f); nrm = np.arctan2(gy, gx); tan = nrm + np.pi / 2
    c = np.clip(cut, 0, 1); l = np.clip(-cut, 0, 1); n = M.fract(5, seed + 900, 3); n2 = M.fract(26, seed + 950, 4)
    hard = (d > .3).astype(float); furry = sig((d + fur * .55 * n) / (fur * .22)); gone = sig((d - lost * .5 + lost * .5 * n2) / (lost * .16)); T = c * hard + (1 - c) * ((1 - l) * furry + l * gone)
    def turn(a):
        k = np.exp(-(np.maximum(d, 0) / 1.6) ** 2) * (cut > .5); k2 = np.exp(-(d / (fur * .9)) ** 2) * (1 - c) * (1 - l); a = mix(a, tan, k); return mix(a, nrm, k2)
    return T, turn, d
def mix(a, b, k):
    "Blend two directions without heads or tails."
    return .5 * np.arctan2((1 - k) * np.sin(2 * a) + k * np.sin(2 * b), (1 - k) * np.cos(2 * a) + k * np.cos(2 * b))
def blade(M, pts, wide, deep, seed, start=1.5, run=40., grain=.3, burr=.5, lean=0.):
    "What a blade takes: depth, where it was, its direction, and the ridge it pushes up. wide: half its width (left, right)."
    u, v, a = M.path(pts); wl, wr = wide if np.ndim(wide) else (wide, wide); g = streaks(u, v, seed, 80, .9); g2 = streaks(u, v, seed + 7, 18, 4); end = u.max(); chat = np.sin(u / 5.5 + 1.5 * g2) * .06
    was = sig((v + wl) / .5) * sig((wr - v) / .5) * sig(u / start) * sig((end - run * .5 - u + run * .5 * g) / (run * .12)); pile = burr * (np.exp(-((v - wr - 1.3) / 1.3) ** 2) + .5 * np.exp(-((v + wl + 1.) / .9) ** 2)) * sig(u / 3) * sig((end - u - 6) / 4) * (1 + .5 * g2).clip(0, 2)
    pile = pile + burr * was * np.exp(-((end - run * .5 + run * .5 * g - u) / 6) ** 2) * 1.2
    return was * (deep + grain * g + chat + .1 * g2 + lean * v / max(wl, wr)), was, a, pile
