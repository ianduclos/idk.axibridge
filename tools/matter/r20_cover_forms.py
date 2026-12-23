"""Round 20, cover: outlines with soft corners. soft((x, y, b, r), ...): the side to the next point is an arc of height b times its length (+ bulges out, clockwise, y down);
r is how far the corner is softened, in mm, so one shape can hold a tight corner and a slow swelling one."""
from r18_cover_14 import *
from r17_skin_pile import cad
from scipy.ndimage import gaussian_filter as _gf0, gaussian_filter1d as _g1, distance_transform_edt as _edt, label
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
T10 = "r20-cover"; WK = L18.OUT / T10 / "work"
def soft(*q):
    raw = shapely.get_coordinates(cad(*[(x, y, b) for x, y, b, _ in q]).exterior)[:-1]; u = np.r_[0, np.cumsum(np.hypot(*np.diff(np.vstack([raw, raw[:1]]), axis=0).T))]; n = int(u[-1]); t = np.arange(n) * u[-1] / n; p = np.c_[np.interp(t, u, np.r_[raw[:, 0], raw[0, 0]]), np.interp(t, u, np.r_[raw[:, 1], raw[0, 1]])]
    at = [np.hypot(*(p - A([x, y])).T).argmin() for x, y, *_ in q]; d = np.stack([np.minimum(np.abs(np.arange(n) - a), n - np.abs(np.arange(n) - a)) for a in at]); r = A([c[3] for c in q], float); w = np.exp(-(d / (2.2 * r[:, None] + 6)) ** 2) + 1e-9; s = (w * r[:, None]).sum(0) / w.sum(0) * np.clip(w.max(0) * 1.6, 0, 1); s = _g1(s, 8, mode="wrap"); G = [0, 3, 7, 14, 25, 40, 60]; B = np.stack([p if g == 0 else _g1(p, g, axis=0, mode="wrap") for g in G]); k = np.interp(s, G, np.arange(len(G))); j = np.clip(k.astype(int), 0, len(G) - 2); f = (k - j)[:, None]; i = np.arange(n)
    o = B[j, i] * (1 - f) + B[j + 1, i] * f; return max(shapely.get_parts(shapely.make_valid(Polygon(o))), key=lambda g: g.area)
def seep(own, reach, h=2.):
    "Smooth depth from the outline, in units of the local reach (r19_cover_2). Off the paper nothing is known, so nothing comes in there."
    k = int(h / H); o = own[k // 2::k, k // 2::k]; r = np.broadcast_to(reach, own.shape)[k // 2::k, k // 2::k]; J, I = o.shape; n = J * I; idx = np.arange(n).reshape(J, I); q = np.zeros(n); D = ((h / r) ** 2).ravel().copy(); R_, C_ = [], []
    for a, b in ((idx[:, :-1], idx[:, 1:]), (idx[:-1], idx[1:])): a, b = a.ravel(), b.ravel(); same = o.ravel()[a] == o.ravel()[b]; R_ += [a[same], b[same]]; C_ += [b[same], a[same]]; np.add.at(D, a, 1.); np.add.at(D, b, 1.); np.add.at(q, a[~same], 1.); np.add.at(q, b[~same], 1.)
    R_, C_ = np.concatenate(R_), np.concatenate(C_); u = spsolve(sp.csc_matrix((np.r_[-np.ones(len(R_)), D], (np.r_[R_, np.arange(n)], np.r_[C_, np.arange(n)])), (n, n)), q).reshape(J, I); return -np.log(np.clip(u, 1e-9, 1))
def look10(name, S, z, boxes=()):
    f = [L18.look(name + "-all", S, T10, z)] + [L18.look(f"{name}-{i}", S, T10, z, box=(*b, 90, 68)) for i, b in enumerate(boxes)]; print(*f, sep="\n")
def plainset(D, out, cols=4):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    n = len(D); f, ax = plt.subplots(-(-n // cols), cols, figsize=(5 * cols, 5 * -(-n // cols)), squeeze=False)
    for x in ax.flat: x.axis("off")
    for x, (k, (z, P)) in zip(ax.flat, D.items()):
        for i, g in enumerate(P):
            for e in shapely.get_parts(g.intersection(rect(9, 9, z[0] - 9, z[1] - 9))):
                if e.geom_type == "Polygon": x.fill(*shapely.get_coordinates(e.exterior).T, color="#333", alpha=.75)
        x.set_xlim(0, z[0]); x.set_ylim(z[1], 0); x.set_aspect("equal"); x.set_title(k); x.plot([0, z[0], z[0], 0, 0], [0, 0, z[1], z[1], 0], "k", lw=.5)
    f.tight_layout(); f.savefig(WK / out, dpi=56)
import numba as nb
@nb.njit(cache=True, fastmath=True)
def _long(T, cx, sx, w, n, lo, hi, turn, seed, h, reach, maxpts):
    "Few long marks: a mark follows an undirected field (so nothing flips), its ink is counted over a wide surrounding, so a light tone means marks far apart, not a patch of full ones."
    np.random.seed(seed); J, I = T.shape; cov = np.zeros((J, I), np.float32); pts = np.empty((maxpts, 2), np.float32); idx = np.empty(n + 1, np.int64); idx[0] = 0; k = 0; m = 0; ds = .6; R = int(np.ceil(reach / h)); buf = np.empty((2, 2000, 2)); K = np.empty((2 * R + 1, 2 * R + 1)); s0 = 0.
    for v in range(-R, R + 1):
        for u in range(-R, R + 1): K[v + R, u + R] = np.exp(-(u * u + v * v) / (.32 * R * R + .3)) * (u * u + v * v <= R * R); s0 += K[v + R, u + R]
    K *= w * ds / (h * h) / s0; cnt = np.zeros(2, np.int64)
    for t in range(n):
        x0 = np.random.random() * I * h; y0 = np.random.random() * J * h; j = int(y0 / h); i = int(x0 / h); d0 = T[j, i] - cov[j, i]
        if T[j, i] < .03 or d0 < .5 * T[j, i] * (1 - .6 * t / n): continue
        L = lo + (hi - lo) * np.random.random() ** 1.6; dev0 = np.random.normal() * turn
        for side in range(2):
            x, y = x0, y0; px = np.cos(.5 * np.arctan2(sx[j, i], cx[j, i])) * (1 - 2 * side); py = np.sin(.5 * np.arctan2(sx[j, i], cx[j, i])) * (1 - 2 * side); c = 0; d = 0.; dev = dev0
            while d < L / 2 and c < 1999:
                jj = int(y / h); ii = int(x / h)
                if jj < 0 or ii < 0 or jj >= J or ii >= I or x < 0 or y < 0: break
                if T[jj, ii] < .03 or (d > 0 and cov[jj, ii] > T[jj, ii] * 1.02): break
                buf[side, c, 0] = x; buf[side, c, 1] = y; c += 1; a = .5 * np.arctan2(sx[jj, ii], cx[jj, ii]); q = np.cos(a); r = np.sin(a)
                if q * px + r * py < 0: q = -q; r = -r
                px, py = q, r; x += (q - dev * r) * ds; y += (r + dev * q) * ds; d += ds
            cnt[side] = c
        c = cnt[0] + max(0, cnt[1] - 1)
        if c * ds < lo * .6 or m + c >= maxpts: continue
        b = m
        for q_ in range(cnt[1] - 1, 0, -1): pts[m, 0] = buf[1, q_, 0]; pts[m, 1] = buf[1, q_, 1]; m += 1
        for q_ in range(cnt[0]): pts[m, 0] = buf[0, q_, 0]; pts[m, 1] = buf[0, q_, 1]; m += 1
        k += 1; idx[k] = m
        for q_ in range(b, m):
            jj = int(pts[q_, 1] / h); ii = int(pts[q_, 0] / h)
            for v in range(max(0, jj - R), min(J, jj + R + 1)):
                for u in range(max(0, ii - R), min(I, ii + R + 1)): cov[v, u] += K[v - jj + R, u - ii + R]
    return pts[:m], idx[:k + 1]
def long_(T, ang, w, c, n=300000, long=(10, 60), turn=.03, seed=1, reach=1.6, tol=.03):
    ang = np.broadcast_to(ang, T.shape); p, i = _long(T.astype(np.float32), np.cos(2 * ang).astype(np.float32), np.sin(2 * ang).astype(np.float32), float(w), int(n), *map(float, long), float(turn), seed, H, float(max(reach, .6 * w)), 9_000_000)
    return [dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(p[a:b]), tol)), w=w, c=c) for a, b in zip(i[:-1], i[1:]) if b - a > 1]
def stand(S, size, cw=False):
    "Turn a lying sheet upright."
    W, Hh = size; return [dict(s, p=np.c_[Hh - s["p"][:, 1], s["p"][:, 0]] if cw else np.c_[s["p"][:, 1], W - s["p"][:, 0]]) for s in S], (Hh, W)
