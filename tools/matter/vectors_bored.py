"""A line that is its own audience. It keeps a table of its habits (what usually follows
the last three turns) and takes the turn whose surprise is nearest to what it wants now.
Bored, it wants more; flustered, it wants less. A second sense keeps it off crowded paper."""
import sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import numpy as np
from numba import njit
from ink import save

@njit(cache=True)
def bored(n, W, H, x, y, a, want, gain, tau, keep, alpha, space, look, turns, steps, rnd, cell, gx, m):
    K = len(turns); c = np.zeros((K, K, K, K)); i0 = i1 = i2 = K // 2; nx, ny = int(W / cell) + 1, int(H / cell) + 1
    occ = np.zeros((ny, nx)); out = np.zeros((n, 4)); mean = want; trail = np.zeros((n, 2), np.int64)
    for t in range(n):
        w0 = want + gx * (x / W - .5); goal = max(0., w0 + gain * (w0 - mean)); r = c[i0, i1, i2]; tot = r.sum() + K * alpha; best = 1e9; bs = 0
        for s in range(K):
            b = -np.log2((r[s] + alpha) / tot); cost = abs(b - goal) + rnd[t, s] * .02
            q = a; px, py = x, y
            for j in range(look):
                q += turns[s] * (.55 ** j); px += steps[s] * np.cos(q); py += steps[s] * np.sin(q)
                if px < m or py < m or px > W - m or py > H - m: cost += 6. / (j + 1)
                else: cost += space * occ[int(py / cell), int(px / cell)] / (j + 1)
            if cost < best: best = cost; bs = s; bb = b
        r *= keep; r[bs] += 1; i0, i1, i2 = i1, i2, bs; mean += (bb - mean) / tau
        a += turns[bs]; x += steps[bs] * np.cos(a); y += steps[bs] * np.sin(a)
        ix, iy = min(nx - 1, max(0, int(x / cell))), min(ny - 1, max(0, int(y / cell))); trail[t, 0] = iy; trail[t, 1] = ix
        if t > 6: occ[trail[t - 6, 0], trail[t - 6, 1]] += 1
        out[t] = (x, y, bb, goal)
    return out

T7 = np.array([-1.57, -.6, -.16, 0, .16, .6, 1.57]); S7 = np.array([1.2, 1.2, 1.6, 2.4, 1.6, 1.2, 1.2])
def run(seed, n=4000, W=300, H=218, want=1.2, gain=1.5, tau=30, keep=.97, alpha=.1, space=.6, look=6, turns=T7, steps=S7, gx=0, cell=1.6, m=8):
    r = np.random.default_rng(seed); return bored(n, W, H, W * r.uniform(.2, .8), H * r.uniform(.2, .8), r.uniform(0, 6.28), want, gain, float(tau), keep, alpha, space, look, turns, steps, r.random((n, len(turns))), cell, gx, m)
if __name__ == "__main__":
    J = dict(calm=dict(want=.5, gain=1), wanting=dict(want=1.5, gain=3), restless=dict(want=2.6, gain=2), moods=dict(want=1.3, gain=6, tau=160), forgetful=dict(want=1.2, keep=.8, gain=3, tau=80), across=dict(want=1.6, gx=3, gain=1, n=7000),
             long=dict(want=.9, gain=5, tau=300, steps=S7 * np.array([1, 1, 1, 3, 1, 1, 1]), look=5), squareish=dict(want=.8, gain=4, tau=120, turns=np.array([-1.5708, -.05, 0, .05, 1.5708]), steps=np.array([3., 2, 3, 2, 3])))
    for i, (k, v) in enumerate(J.items()):
        o = run(i + 1, **v); save("vectors", f"a{i + 1}-bored-{k}", [o[:, :2]], seed=i + 1, params={k: str(v)}, pen=.35)
