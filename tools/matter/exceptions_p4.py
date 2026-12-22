"""Bare probes toward a second law: one figure far too large for its land.
pressed: the excess follows the edge. returned: the excess is folded back in. plots: several small lands."""
import numpy as np, ink
from exceptions_round import vec
T = "exceptions"
def figure(r, n, side, turns, hand, start, h, times):
    out = [np.array(start, float)]
    for _ in range(times):
        for i in range(n):
            out.append(out[-1] + side * vec(h))
            h += turns[i % len(turns)] + r.uniform(-hand, hand)
    return np.array(out)
def cut(p, box):                       # split where the lines through the box's sides are crossed
    x0, y0, x1, y1 = box; out = [p[0]]
    for a, b in zip(p[:-1], p[1:]):
        ts = [0.0]
        for k, l0, L in ((0, x0, x1 - x0), (1, y0, y1 - y0)):
            lo, hi = sorted((a[k], b[k]))
            for m in range(int(np.ceil((lo - l0) / L)), int(np.floor((hi - l0) / L)) + 1):
                if hi > lo: ts.append((l0 + m * L - a[k]) / (b[k] - a[k]))
        out += [a + t * (b - a) for t in sorted(ts)[1:]] + [b]
    return np.array(out)
def press(p, b): return np.clip(cut(p, b), b[:2], b[2:])
def fold(p, b):
    q = cut(p, b); o = np.array(b[:2]); L = np.array(b[2:]) - o
    m = np.mod(q - o, 2 * L); return o + np.where(m > L, 2 * L - m, m)
E90 = (90, -18)
sheet = (4., 4., 296., 214.)
def go(name, s, seed): ink.save(T, name, s, seed=seed)
r = np.random.default_rng(1); f = figure(r, 10, 260, E90, 3, (60, 160), -70, 1)
go("o-10-large-pressed", [press(f, sheet)], 1); go("o-10-large-returned", [fold(f, sheet)], 1)
r = np.random.default_rng(2); f = figure(r, 10, 900, (36,), 1, (60, 160), -70, 1)
go("o-10-ring900-returned", [fold(f, sheet)], 2)
# the same oversized figure lodged in several plots at once: each plot has the whole of it
r = np.random.default_rng(3); plots = [(18, 22, 74, 196), (92, 22, 214, 78), (92, 96, 150, 196), (170, 96, 282, 138), (200, 156, 282, 196), (232, 22, 282, 78)]
f = figure(r, 10, 60, E90, 3, (0, 0), 20, 3)
go("o-10-plots-pressed", [press(f + [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2], b) for b in map(np.array, plots)], 3)
go("o-10-plots-returned", [fold(f + [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2], b) for b in map(np.array, plots)], 3)
