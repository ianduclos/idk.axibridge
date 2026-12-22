"""q11: sixteen lines of equal length go through five places. What each has used up on the way it lacks at the end; the rest is counted out."""
import sys, time; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, numba as nb, ink
from scipy.interpolate import CubicSpline
from shapely.geometry import Polygon
from r4_crossing_6b import go, DX
from r4_crossing_3 import pull, resample, inside

@nb.njit(cache=True)
def crowd(p, first, n, full, rad, steps, it, W, H, bend):
    """lines held at both ends are given more and more length; they may not pass through each other or themselves"""
    N = len(p); own = np.zeros(N, nb.int64); cs = 2 * rad; gx = int(W / cs) + 4; gy = int(H / cs) + 4; head = np.empty(gx * gy, nb.int64); nxt = np.empty(N, nb.int64)
    for r in range(len(first)): own[first[r]:first[r] + n[r]] = r
    s0 = np.array([abs(p[first[r] + n[r] - 1, 0] - p[first[r], 0]) / (n[r] - 1) for r in range(len(first))]); e0 = p[first].copy(); e1 = p[first + n - 1].copy(); v = np.zeros_like(p)
    for s in range(steps):
        f = min(1., s / (steps * .85)); old = p.copy(); p += v * .8
        head[:] = -1
        for i in range(N):
            cx = min(max(int(p[i, 0] / cs), 0), gx - 1); cy = min(max(int(p[i, 1] / cs), 0), gy - 1); nxt[i] = head[cy * gx + cx]; head[cy * gx + cx] = i
        for _ in range(it):
            for r in range(len(first)):
                a = first[r]; b = a + n[r]; seg = s0[r] + (full - s0[r]) * f if n[r] > 2 else 0.
                if s0[r] >= full: seg = s0[r]
                for i in range(a, b - 1):
                    dx = p[i + 1, 0] - p[i, 0]; dy = p[i + 1, 1] - p[i, 1]; d = (dx * dx + dy * dy) ** .5 + 1e-12; c = .5 * (d - seg) / d
                    p[i, 0] += c * dx; p[i, 1] += c * dy; p[i + 1, 0] -= c * dx; p[i + 1, 1] -= c * dy
                for i in range(a + 1, b - 1):
                    for c in range(2): p[i, c] += bend * (.5 * (p[i - 1, c] + p[i + 1, c]) - p[i, c])
                p[a] = e0[r]; p[b - 1] = e1[r]
            for i in range(N):
                cx = min(max(int(p[i, 0] / cs), 0), gx - 1); cy = min(max(int(p[i, 1] / cs), 0), gy - 1); r = own[i]; sg = max(s0[r] + (full - s0[r]) * f, s0[r]); skip = cs * 1.6 / sg
                for ey in range(max(cy - 1, 0), min(cy + 2, gy)):
                    for ex in range(max(cx - 1, 0), min(cx + 2, gx)):
                        j = head[ey * gx + ex]
                        while j >= 0:
                            if j < i and (own[j] != r or i - j > skip):
                                dx = p[j, 0] - p[i, 0]; dy = p[j, 1] - p[i, 1]; d2 = dx * dx + dy * dy
                                if 1e-9 < d2 < cs * cs:
                                    d = d2 ** .5; c = .5 * (d - cs) / d; p[i, 0] += c * dx; p[i, 1] += c * dy; p[j, 0] -= c * dx; p[j, 1] -= c * dy
                            j = nxt[j]
        v = p - old
        for i in range(N):
            for c in range(2): v[i, c] = max(-.5, min(.5, v[i, c]))
    return p

if __name__ == "__main__":
    t0 = time.time(); W, H = 1160., 800.; rng = np.random.default_rng(6); n = 16
    slack = np.array([20, 190, 460, 100, 760, 0, 300, 1010, 70, 560, 350, 0, 1200, 160, 420, 50.]); wire = {5, 11}; S = []
    wid = [.8 if i in wire else .4 for i in range(n)]
    # 1, 2: evenly spaced, then a wall that has been worn by them for years
    A = 74 + 15.5 * np.arange(n); room = 168 + 3.4 * np.arange(n); B = room + (room - A) * 1.2
    idx = np.concatenate([rng.permutation(n) for _ in range(900)] + [np.arange(n)]); jit = rng.normal(0, 9, len(idx)); jit[-n:] = 0
    WALL = np.array([(58., 322., 250., 40.)]); N = int(400 / DX); P, cut = go(A[idx] + jit, B[idx], WALL, np.array([.03]), DX, N, 55., 26, n); P = P[:, 0]; c = np.minimum(cut[0], 40)
    y = np.arange(N) * DX; i = np.where((y >= 58) & (y <= 322) & (c < 39.9))[0]
    for r in np.split(i, np.where(np.diff(i) > 1)[0] + 1):
        if len(r) > 6: S.append(np.r_[np.c_[232 + c[r], y[r]], [[272, y[r[-1]]], [272, y[r[0]]]], [[232 + c[r[0]], y[r[0]]]]])
    # 3: more length than room
    X0, X1, seg, rad = 372., 590., 2.4, 1.25; exitp = 176 + 3.1 * np.arange(n); first, cnt, pts = [], [], []; at = 0
    for i in range(n):
        m = int((X1 - X0 + slack[i]) / seg); u = np.linspace(0, 1, m); first.append(at); cnt.append(m); at += m
        pts.append(np.c_[X0 + (X1 - X0) * u, room[i] + (exitp[i] - room[i]) * u + rng.normal(0, .03, m)])
    Q = crowd(np.concatenate(pts), np.array(first), np.array(cnt), seg, rad, 3200, 14, W, H, .10); print("crowd", time.time() - t0, Q.min(0), Q.max(0))
    # 4: the two wires saw a stone, from above and from below; the others follow through the cuts
    stone = Polygon([(716, 118), (842, 96), (868, 262), (806, 330), (702, 300)])
    e1, e2 = np.array([905, 246.]), np.array([905, 262.])
    top = pull(resample(np.array([(X1, exitp[5]), (690, 100), (850, 78), e1]), 1.2), [stone], [2.6], 900, 1., keep=22)
    bot = pull(resample(np.array([(X1, exitp[11]), (680, 330), (806, 348), (884, 270), e2]), 1.2), [stone], [2.6], 900, 1., keep=30)
    S += [dict(p=q, w=.35) for q in inside(top[1:-1], stone) + inside(bot[1:-1], stone)] + [np.array(stone.exterior.coords)]
    # 5: laid up
    C = np.array([(938, 256), (1010, 300), (1060, 400), (1010, 520), (860, 590), (700, 560), (560, 580), (420, 610.)]); d = np.r_[0, np.cumsum(np.hypot(*np.diff(C, axis=0).T))]
    s = np.linspace(0, d[-1], 7000); C = CubicSpline(d, C)(s); T = np.gradient(C, axis=0); T /= np.hypot(*T.T)[:, None]; Nn = np.c_[-T[:, 1], T[:, 0]]; rho = 1.4; U, Z = [], []
    for l, m, hand, pitch in ((0, 1, 1, 1e9), (1, 5, 1, 44.), (2, 10, -1, 62.)):
        for q in range(m): a = 2 * np.pi * q / m + .3 * l + hand * 2 * np.pi * s / pitch; U.append(2 * rho * l * np.sin(a)); Z.append(2 * rho * l * np.cos(a))
    U, Z = np.array(U), np.array(Z); order_in, order_out = np.argsort(U[:, 0]), np.argsort(-U[:, -1])
    for i in range(n):
        L = Q[first[i]:first[i] + cnt[i]]; via = top[-1] if i <= 5 else bot[-1]; off = (i - 5) * .45 if i <= 5 else (i - 11) * .45 if i < 11 else (i - 11) * .45
        k = order_in[i]; start = C[0] + Nn[0] * U[k, 0]; mid = via[2:-1] + [0, off]
        S.append(dict(p=np.r_[[[36 + 5 * (i % 3), A[i]], [232 + (cut[0][int(P[i] / DX)] if cut[0][int(P[i] / DX)] < 40 else 40), P[i]]], L, mid, [start]], w=wid[i]))
        v = np.ones(len(s), bool)
        for j in range(n):
            if j != k: v &= ~((np.abs(U[k] - U[j]) < rho * .98) & (Z[j] > Z[k] + 1e-6))
        ix = np.where(v)[0]; p = C + Nn * U[k][:, None]
        S += [dict(p=p[z], w=wid[i]) for z in np.split(ix, np.where(np.diff(ix) > 1)[0] + 1) if len(z) > 4]
        # 6: what is left of it, cut into equal lengths and counted
        e = int(np.where(order_out == k)[0][0]); left = 1230 - slack[i]; y0 = 470 + 18.2 * e
        for b in range(int(left / 13)): S.append(dict(p=np.array([(330 - 3.3 * b + rng.normal(0, .15), y0), (330 - 3.3 * b + rng.normal(0, .35), y0 + 13)]), w=wid[i]))
    print(len(S), time.time() - t0, ink.save("r4-crossing", "q11-equal-lengths-five-places", S, size=(W, H), pen=.4, px=3200, params=dict(slack=slack.tolist(), total=1230)))
