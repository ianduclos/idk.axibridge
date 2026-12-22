"""q06: ropes over three walls, day after day. A rope goes the shortest way it can feel; where it rubs the wall gets lower; the lower place draws the next rope."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, numba as nb, ink
W, H = 600., 800.; DX = .25; N = int(W / DX) + 1
EDGE = np.array([215., 420., 610.]); TALL = np.array([44., 70., 26.]); SOFT = np.array([.055, .035, .05])

@nb.njit(cache=True)
def days(A, B, order, EDGE, TALL, SOFT, DX, N, height):
    n = len(A); K = len(EDGE); cut = np.zeros((K, N)); P = np.zeros((n, K)); bell = np.exp(-.5 * (np.arange(-16, 17) * DX / .9) ** 2)
    for i in range(n):
        for k in range(K): P[i, k] = A[i] + (B[i] - A[i]) * (k + 1) / (K + 1)
    gone = np.zeros(K)
    for t in range(len(order)):
        i = order[t]
        for k in range(K): P[i, k] = A[i] + (B[i] - A[i]) * (k + 1) / (K + 1)
        for sweep in range(40):
            moved = False
            for k in range(K):
                xa = A[i] if k == 0 else P[i, k - 1]; ya = 50. if k == 0 else EDGE[k - 1]
                xb = B[i] if k == K - 1 else P[i, k + 1]; yb = 760. if k == K - 1 else EDGE[k + 1]
                j = int(P[i, k] / DX); best = 1e18; bj = j
                for m in range(max(1, j - 14), min(N - 1, j + 15)):          # it feels 3.5 mm to either side
                    h = height - .6*min(cut[k, m], TALL[k]); x = m * DX
                    l = (((x - xa) ** 2 + (EDGE[k] - ya) ** 2 + h * h) ** .5 + ((x - xb) ** 2 + (EDGE[k] - yb) ** 2 + h * h) ** .5)
                    if l < best - 1e-9: best = l; bj = m
                if bj != j: moved = True
                P[i, k] = bj * DX
            if not moved: break
        for k in range(K):
            j = int(P[i, k] / DX)
            for q in range(-16, 17):
                if 0 <= j + q < N: cut[k, j + q] += SOFT[k] * bell[q + 16]
    return P, cut

if __name__ == "__main__":
    rng = np.random.default_rng(8); n = 96
    A = np.linspace(52, 548, n); B = 70 + (A - 52) * .62 + 150 * ((A - 52) / 496) ** 3
    order = np.concatenate([rng.permutation(n) for _ in range(75)])
    P, cut = days(A, B, order, EDGE, TALL, SOFT, DX, N, 60.)
    S = []; x = np.arange(N) * DX
    for k in range(3):
        d = np.minimum(cut[k], TALL[k]); m = (x > 30) & (x < 570); solid = d < TALL[k] - .01
        print("wall", k, "ropes use", len(np.unique(np.round(P[:, k]))), "places; worn through at", int((np.diff(solid[m].astype(int)) == -1).sum()))
        i = np.where(m & solid)[0]
        for r in np.split(i, np.where(np.diff(i) > 1)[0] + 1):
            if len(r) < 2: continue
            top = np.c_[x[r], EDGE[k] + d[r]]; b = EDGE[k] + TALL[k]
            S.append(np.r_[top, [[x[r[-1]], b], [x[r[0]], b]], top[:1]])
    for i in range(n):
        q = [(A[i], 50.)] + [(P[i, k], EDGE[k] + min(cut[k, int(P[i, k] / DX)], TALL[k])) for k in range(3)] + [(B[i], 760.)]
        S.append(np.array(q))
    print(ink.save("r4-crossing", "q06-ropes-over-three-walls", S, size=(W, H), pen=.35, px=3200, params=dict(n=n, days=75)))
