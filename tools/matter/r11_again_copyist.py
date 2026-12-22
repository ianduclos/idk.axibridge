"""q03. A copyist who sees only a little of the drawing at a time, and whose eye, coming back from the copy, may land on another line that looks the same."""
from r11_again_lib import *
def copy(P, seed, chunk=(10, 26), see=9., slip=.5, tremble=.35, most=1.5, hold=.6):
    """P: one line, 1 mm steps. The copyist looks, remembers a chunk, draws it from memory, looks back. slip: how easily another line will do.
    Returns the new line, and for each look: where he went from and to (index in P)."""
    r = np.random.default_rng(seed); T = np.gradient(P, axis=0); T /= np.maximum(1e-9, np.hypot(*T.T))[:, None]; K = cKDTree(P); i, d = 2, 1; h = P[2].copy(); out = [h[None]]; jumps = []; total = 0
    while total < most * len(P):
        m = int(r.uniform(*chunk)); j = np.clip(i + d * np.arange(m + 1), 0, len(P) - 1); q = P[j] - P[j[0]]; back = P[j[0]] - h; q = q + back * (hold * np.linspace(0, 1, len(q))[:, None]) + np.cumsum(r.normal(0, tremble * .3, q.shape), 0) * np.linspace(0, 1, len(q))[:, None]
        q = np.c_[nd.gaussian_filter1d(q[:, 0], 1.3), nd.gaussian_filter1d(q[:, 1], 1.3)]; q -= q[0]; out.append(h + q[1:]); td = out[-1][-1] - out[-1][-min(5, len(out[-1]))]; td /= max(1e-6, np.hypot(*td)); h = out[-1][-1]; total += m; i2 = j[-1]
        if i2 >= len(P) - 3 or i2 <= 2: break
        c = A(K.query_ball_point(h, see)); dot = T[c] @ td; dist = np.hypot(*(P[c] - h).T); cost = dist / see + (1 - np.abs(dot)) * 4 + (np.abs(c - i2) > 4) * (1 - slip) * 3; g = r.gumbel(size=len(c)) * .25
        if len(c) == 0: i = i2; continue
        k = int(np.argmin(cost - g)); n = int(c[k])
        if abs(n - i2) > 12: jumps.append((i2, n))
        i = n; d = 1 if (abs(n - i2) <= 12 and d == 1) or (abs(n - i2) > 12 and dot[k] > 0) else -1
    return np.vstack(out), jumps
if __name__ == "__main__":
    W, H = 700, 500; P = res(np.vstack(hand("river_oxbow", 5, 9, (60, 50, 580, 400), "smooth")), 1.); look("q03-nothing", [st(P)], (W, H)); C = [INK, BLUE, CYAN, YELLOW, RED]
    for sl in (0., .8):
        q = P; S = [st(P)]
        for g in range(1, 13):
            q, j = copy(q, g, slip=sl); q = res(q, 1.); S += [st(q, C[min(4, 1 + (g - 1) // 3)], .4, g)]; print(sl, g, len(q), len(j), end=" | ")
        look(f"q03-slip{int(sl * 10)}", S, (W, H)); print()
