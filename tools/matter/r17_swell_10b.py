"From ruled stripe to hand, every plate cut hard on its left and a little unsure on its right."
from r17_swell_lib import *
import sys
def go(nm, P, r, n, x0, x1, size, ang, pitch, w, B, power=1.8, soft=.8, c=INK, mem=90, boxes=(), least=1.2, m=16):
    y = np.linspace(-20, size[1] + 20, len(P)); X = P[:, 0].mean(); S = []; R = rows(B, pitch, w, c, ang); o = A([B[0] + B[2] / 2, B[1] + B[3] / 2]); v = A([-np.sin(ang), np.cos(ang)]); K = np.round([((s["p"][0] - o) @ v) / pitch for s in R]).astype(int); hard, gaps = [], [[] for _ in range(m)]; f = bits(m)
    for i in range(n):
        t = i / (n - 1); k = t ** power; x = x0 + (x1 - x0) * t; st = np.c_[np.full(len(P), x), y]; q = st * (1 - k) + (calm(P, mem * (1 - t) + 1) + [x1 - X, 0]) * k; h = least * (1 - k) + r * k; N = normal(q)
        for j in range(m):
            a = 1 - 2 * soft * k * f[j] * np.clip((r - .6) / max(r), 0, 1) ** .5; lft, rgt = q - N * (h * a)[:, None], q + N * h[:, None]
            gaps[j].append(between_(lft, rgt, .1, 4))
        if i == n - 1: end = side_(q + N * 0, [(1200, size[1] + 20), (1200, -20)])
    for j in range(m): S += outside([s for s, z in zip(R, K) if z % m == j], unary_union(gaps[j] + [end]))
    show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    p = silk(fit(hand("dancer_cristel", 6, 1.3, (0, 0, 100, 100)), (0, -20, 400, 460))[0], 3); print(p[0], p[-1], np.ptp(p, axis=0))
    if p[0, 1] > p[-1, 1]: p = p[::-1]
    r = swell(calm(p, 8), .6, 20, "bend", 22, 20)
    go("q10b", p, r, 12, 34, 430, L.A2, -.05, .72, .5, (12, 12, 570, 396), boxes=[(300, 150, 90, 90), (330, 300, 90, 90)])
    if len(sys.argv) > 1:
        S = go("q10b", p, r, 12, 34, 430, L.A2, -.05, .72, .5, (12, 12, 570, 396)); d = lambda s: np.hypot(*(s["p"][-1] - s["p"][0]))
        S = [s for s in S if not (d(s) < 3 and s["p"][0, 0] > 440 and (s["p"][0, 1] < 90 or 315 < s["p"][0, 1] < 335))]
        L.save(sys.argv[1], S, "A ruled stripe is repeated until it has become a hand. Each plate is cut hard on its left and gets less sure of its right side. The slab at the lower right was an accident of closing the shape; it stays.", T)
