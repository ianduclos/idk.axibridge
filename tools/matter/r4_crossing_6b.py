"""q06b: the same, but no rope comes back to quite the same place, and the walls are short, of unlike stone, and can be worn through."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, numba as nb, ink
W, H = 640., 860.; DX = .25; N = int(W / DX) + 1; Y0, Y1 = 40., 822.
WALL = np.array([(70, 372, 232, 46), (300, 590, 404, 84), (120, 440, 628, 30)], float)      # x0 x1 edge tall
SOFT = np.array([.05, .042, .034]); BASE = 55.

@nb.njit(cache=True)
def go(A, B, WALL, SOFT, DX, N, BASE, feel, last):
    n = len(A); K = len(WALL); cut = np.zeros((K, N)); P = np.zeros((n, K)); w = 3.2; M = int(w / DX) + 1
    for i in range(n):
        for k in range(K): P[i, k] = A[i] + (B[i] - A[i]) * (WALL[k, 2] - 40.) / 782.
        for sweep in range(60):
            moved = False
            for k in range(K):
                xa = A[i] if k == 0 else P[i, k - 1]; ya = 40. if k == 0 else WALL[k - 1, 2]
                xb = B[i] if k == K - 1 else P[i, k + 1]; yb = 822. if k == K - 1 else WALL[k + 1, 2]
                j = int(P[i, k] / DX); best = 1e18; bj = j
                for m in range(max(1, j - feel), min(N - 1, j + feel + 1)):
                    x = m * DX; on = WALL[k, 0] <= x <= WALL[k, 1]
                    h = BASE + WALL[k, 3] - min(cut[k, m], WALL[k, 3]) if on else 0.
                    l = ((x - xa) ** 2 + (WALL[k, 2] - ya) ** 2 + h * h) ** .5 + ((x - xb) ** 2 + (WALL[k, 2] - yb) ** 2 + h * h) ** .5
                    if l < best - 1e-9: best = l; bj = m
                if bj != j: moved = True
                P[i, k] = bj * DX
            if not moved: break
        if i < n - last:
            for k in range(K):
                j = int(P[i, k] / DX)
                for q in range(-M, M + 1):
                    if 0 <= j + q < N: cut[k, j + q] += SOFT[k] * np.exp(-.5 * (q * DX / 1.3) ** 2)
    return P[n - last:], cut

def run(days, seed=8, n=104, vary=16.):
    rng = np.random.default_rng(seed); a = np.sort(np.r_[rng.uniform(62, 300, 40), np.linspace(120, 578, n - 40)])
    b = 110 + (a - 62) * .72 + 60 * np.sin((a - 62) / 516 * 5)
    i = np.concatenate([rng.permutation(n) for _ in range(days)] + [np.arange(n)])
    d = rng.normal(0, vary, len(i)); e = rng.normal(0, vary, len(i)); d[-n:] *= .0; e[-n:] *= .0
    P, cut = go(a[i] + d, b[i] + e, WALL, SOFT, DX, N, BASE, 22, n)
    return a, b, P, cut

if __name__ == "__main__":
    a, b, P, cut = run(330); x = np.arange(N) * DX; S = []
    drop = [0, 0, 0]
    for k, (x0, x1, e, tall) in enumerate(WALL):
        d = np.minimum(cut[k], tall); i = np.where((x >= x0) & (x <= x1) & (d < tall - .05))[0]
        ps = [r for r in np.split(i, np.where(np.diff(i) > 1)[0] + 1) if len(r) > 6]
        on = P[:, k][(P[:, k] >= x0) & (P[:, k] <= x1)]
        print("wall", k, len(ps), "pieces;", len(on), "ropes over it in", int((np.diff(np.sort(on)) > 3).sum()) + 1, "places; deepest", round(cut[k].max(), 1), "of", tall)
        for r in ps: S.append(np.r_[np.c_[x[r], e + d[r]], [[x[r[-1]], e + tall], [x[r[0]], e + tall]], [[x[r[0]], e + d[r[0]]]]])
    for i in range(len(a)):
        q = [(a[i], Y0)]
        for k, (x0, x1, e, tall) in enumerate(WALL):
            on = x0 <= P[i, k] <= x1; q.append((P[i, k], e + (min(cut[k, int(P[i, k] / DX)], tall) if on else 0)))
        S.append(np.array(q + [(b[i], Y1)]))
    print(ink.save("r4-crossing", "q06-never-twice-the-same", S, size=(W, H), pen=.35, px=3200, params=dict(days=330, vary=16)))
