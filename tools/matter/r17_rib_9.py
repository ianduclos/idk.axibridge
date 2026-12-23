"""Bars above, other bars below, the same strokes in the same order. Between the two a bar comes apart, travels and packs solid again. A narrow red one gets shut in."""
from r17_rib_kit import *
SZ = (420, 594); W = 2.; step = 2.06; y = np.arange(12, 583, .5); RED = "#C03E35"
#     from x, strokes, moves by, starts at y, last one waits, each takes, colour
G = [(12, 17, 0, 0, 0, 1, INK), (12 + 17 * step, 71, 80, 96, 236, 176, INK), (249, 8, 26, 104, 14, 92, RED), (332, 24, -40.6, 44, 120, 130, INK), (332 + 24 * step, 9, 0, 0, 0, 1, INK)]
S = []; rng = np.random.default_rng(12)
for x0, n, mv, a0, late, dur, c in G:
    k = gaussian_filter1d(rng.gamma(.32, 1, n) + .12, .8); wait = np.r_[0, np.cumsum(k)[:-1]]; wait /= max(1e-9, wait[-1])       # always later than the one before, never evenly
    for j in range(n):
        q = n - 1 - j if mv > 0 else j; d = gaussian_filter1d(ease((y - a0 - late * wait[q]) / dur), 8) if mv else 0 * y
        S.append(line(np.c_[x0 + j * step + mv * d, y], W, c))
S = L.crop(S, (10, 10, 400, 574))
if sys.argv[1] == 'save': L.save('a07-the-red-one-is-shut-in', S, 'Other bars below than above, made of the same strokes in the same order; one black bar comes apart, crosses the paper and shuts a narrow red one in.', T, SZ)
else: show(sys.argv[1], S, T, SZ, boxes=[(100, 200, 130, 95), (215, 150, 130, 95)])
