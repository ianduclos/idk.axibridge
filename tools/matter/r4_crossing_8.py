"""q08: rows fall one after another on parts that can turn. Rows have thickness and cannot pass through each other. Their weight works the parts."""
import sys, time; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, numba as nb, ink, shapely
from shapely.geometry import Polygon, Point, box, LineString
from shapely.affinity import rotate, translate
from shapely.ops import unary_union
from scipy.ndimage import distance_transform_edt as edt
G = 260; D = .5                                             # body grid half-size in mm, cell

def body(poly):
    a = np.arange(-G, G + D, D); X, Y = np.meshgrid(a, a); m = shapely.contains_xy(poly, X, Y)
    return ((edt(~m) - edt(m)) * D).astype(np.float64)

@nb.njit(cache=True)
def samp(f, x, y):
    u = (x + G) / D; v = (y + G) / D
    if u < 1 or v < 1 or u >= f.shape[1] - 2 or v >= f.shape[0] - 2: return 99.
    i = int(v); j = int(u); a = v - i; b = u - j
    return (f[i, j] * (1 - b) + f[i, j + 1] * b) * (1 - a) + (f[i + 1, j] * (1 - b) + f[i + 1, j + 1] * b) * a

@nb.njit(cache=True)
def fall(p, first, n, stiff, when, seg, rad, F, piv, ang, com, inert, lo, hi, steps, floor, W, H, it, fric, snaps):
    N = len(p); q = p.copy(); K = len(piv); av = np.zeros(K); own = np.zeros(N, nb.int64); hist = np.zeros((steps // snaps + 1, K))
    for r in range(len(first)): own[first[r]:first[r] + n[r]] = r
    cs = 2 * rad; gx = int(W / cs) + 12; gy = int(H / cs) + 12; head = np.empty(gx * gy, nb.int64); nxt = np.empty(N, nb.int64); g = .012
    for s in range(steps):
        if s % snaps == 0: hist[s // snaps] = ang
        old = p.copy(); live = 0
        for r in range(len(first)):
            if when[r] <= s: live = r + 1
        M = first[live - 1] + n[live - 1] if live else 0
        for i in range(M):
            for c in range(2):
                v = (p[i, c] - q[i, c]) * .985
                v = max(-.9, min(.9, v)); p[i, c] += v
            p[i, 1] += g
        a0 = ang.copy()
        for k in range(K):
            av[k] = av[k] * .97 + g * com[k, 2] * (np.cos(ang[k]) * com[k, 0] - np.sin(ang[k]) * com[k, 1]) / inert[k]
            ang[k] += av[k]
        head[:] = -1
        for i in range(M):
            cx = int(p[i, 0] / cs) + 5; cy = int(p[i, 1] / cs) + 5
            if 0 <= cx < gx and 0 <= cy < gy: nxt[i] = head[cy * gx + cx]; head[cy * gx + cx] = i
        for _ in range(it):
            for r in range(live):
                a = first[r]; b = a + n[r]
                for i in range(a, b - 1):
                    dx = p[i + 1, 0] - p[i, 0]; dy = p[i + 1, 1] - p[i, 1]; d = (dx * dx + dy * dy) ** .5 + 1e-12; c = .5 * (d - seg) / d
                    p[i, 0] += c * dx; p[i, 1] += c * dy; p[i + 1, 0] -= c * dx; p[i + 1, 1] -= c * dy
                m = 2 if stiff[r] < .5 else 12
                if stiff[r] > 0:
                    for i in range(a, b - m):
                        dx = p[i + m, 0] - p[i, 0]; dy = p[i + m, 1] - p[i, 1]; d = (dx * dx + dy * dy) ** .5 + 1e-12; L = m * seg * (.93 if m == 2 else .998)
                        if d < L:
                            c = .5 * (d - L) / d * min(1., stiff[r] * 2); p[i, 0] += c * dx; p[i, 1] += c * dy; p[i + m, 0] -= c * dx; p[i + m, 1] -= c * dy
            for i in range(M):
                cx = int(p[i, 0] / cs) + 5; cy = int(p[i, 1] / cs) + 5
                for ey in range(max(cy - 1, 0), min(cy + 2, gy)):
                    for ex in range(max(cx - 1, 0), min(cx + 2, gx)):
                        j = head[ey * gx + ex]
                        while j >= 0:
                            if j < i and (own[i] != own[j] or i - j > 2):
                                dx = p[j, 0] - p[i, 0]; dy = p[j, 1] - p[i, 1]; d2 = dx * dx + dy * dy
                                if 1e-9 < d2 < cs * cs:
                                    d = d2 ** .5; c = .5 * (d - cs) / d; p[i, 0] += c * dx; p[i, 1] += c * dy; p[j, 0] -= c * dx; p[j, 1] -= c * dy
                            j = nxt[j]
                if p[i, 1] > floor: p[i, 1] = floor; p[i, 0] += (old[i, 0] - p[i, 0]) * .8
                for k in range(K):
                    X = p[i, 0] - piv[k, 0]; Y = p[i, 1] - piv[k, 1]
                    if X * X + Y * Y > 62000: continue
                    co = np.cos(ang[k]); si = np.sin(ang[k]); x = co * X + si * Y; y = -si * X + co * Y
                    d = samp(F[k], x, y) - rad
                    if d < 0:
                        nx = samp(F[k], x + .5, y) - samp(F[k], x - .5, y); ny = samp(F[k], x, y + .5) - samp(F[k], x, y - .5); l = (nx * nx + ny * ny) ** .5 + 1e-9; nx /= l; ny /= l
                        wx = co * nx - si * ny; wy = si * nx + co * ny; arm = X * wy - Y * wx; wa = arm * arm / inert[k]; lam = -d / (1 + wa)
                        p[i, 0] += lam * wx; p[i, 1] += lam * wy; ang[k] -= lam * arm / inert[k]
                        tx = -wy; ty = wx; sl = (p[i, 0] - old[i, 0]) * tx + (p[i, 1] - old[i, 1]) * ty; sl = max(-fric * lam, min(fric * lam, sl)); p[i, 0] -= sl * tx; p[i, 1] -= sl * ty
            for k in range(K): ang[k] = max(lo[k], min(hi[k], ang[k]))
        for k in range(K): av[k] = max(-.02, min(.02, ang[k] - a0[k]))
        q[:M] = old[:M]
    return p, hist

def place(poly, piv, a): return translate(rotate(poly, a, origin=(0, 0), use_radians=True), *piv)

if __name__ == "__main__":
    W, H = 620., 820.; t0 = time.time(); rng = np.random.default_rng(3)
    A = unary_union([box(-150, -7, 92, 7), box(58, 0, 100, 48), Polygon([(-150, -7), (-138, -7), (-150, -34), (-158, -34), (-158, 7), (-150, 7)])])
    B = unary_union([Point(0, 0).buffer(24), rotate(box(-6, -78, 6, 78), 35, origin=(0, 0)), rotate(box(-6, -78, 6, 78), 95, origin=(0, 0)), rotate(box(-6, -78, 6, 0), 155, origin=(0, 0))])
    C = Polygon([(-70, -58), (-58, -58), (-46, 6), (46, 6), (62, -40), (74, -40), (58, 20), (-56, 20)])
    parts = [A, B, C]; piv = np.array([(262., 300.), (468., 452.), (190., 560.)])
    com = np.array([(q.centroid.x, q.centroid.y, m) for q, m in zip(parts, (900., 500., 420.))])
    inert = np.array([900 * 80. ** 2, 500 * 45. ** 2, 420 * 50. ** 2])
    F = np.stack([body(q) for q in parts]); seg = 2.4; rad = 1.15
    first, n, stiff, when, pts = [], [], [], [], []; at = 0; NR = 44; kinds = []
    for r in range(NR):
        kind = "rod" if r in (5, 6, 15, 27, 28, 29, 38) else "limp"; cut = r % 9 == 4
        L = 330 if not cut else 330; x0 = 96 + 26 * np.sin(r * 1.7) + rng.uniform(-6, 6); cs = [(x0, L)] if not cut else [(x0, 84), (x0 + 96, 120), (x0 + 228, 100)]
        for a, l in cs:
            m = int(l / seg); first.append(at); n.append(m); at += m; stiff.append(1. if kind == "rod" else .1); when.append(400 * r); kinds.append(kind)
            pts.append(np.c_[a + seg * np.arange(m), 42 + rng.normal(0, .02, m)])
    p0 = np.concatenate(pts); wait = 34                    # the last rows have not gone yet
    p, hist = fall(p0.copy(), np.array(first), np.array(n), np.array(stiff), np.array(when, float), seg, rad, F, piv, np.zeros(3), com, inert, np.array([-1.0, -9., -1.3]), np.array([1.1, 9., 1.3]), 400 * wait + 60, H - 46, W, H, 12, .35, 200)
    ang = hist[-1]; print(time.time() - t0, "turned to", np.round(np.degrees(ang)), "range", np.round(np.degrees(hist.min(0))), np.round(np.degrees(hist.max(0))))
    S = []
    for r in range(len(first)):
        w = .75 if kinds[r] == "rod" else .4; k = int(when[r] / 400); q = p[first[r]:first[r] + n[r]].copy()
        if k >= wait: q[:, 1] = 34 + (k - wait) * 5.
        S.append(dict(p=q, w=w))
    for q, v, a in zip(parts, piv, ang): S.append(np.array(place(q, v, a).exterior.coords))
    print(ink.save("r4-crossing", "q08-rows-work-the-parts", S, size=(W, H), pen=.35, px=3200, params=dict(ang=ang.tolist())))
    np.save(ink.ROOT / "r4-crossing/work/q08_hist.npy", hist)
