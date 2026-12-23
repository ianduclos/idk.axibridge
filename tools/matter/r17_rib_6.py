"""Black ribs packed solid, each made of two strokes. Where something soft is under them they part, and since there is no room, all the others must move over."""
from r17_rib_kit import *
rng = np.random.default_rng(2); W = 3.; n = 50; pitch = 5.35; y = np.arange(12., 408., .5); C1 = "#E8B13C"; C2 = "#D14D41"
# the soft thing, in rib numbers against mm: where it presses and how much
_, _, G = limb([(-10, 60, 2), (30, 84, 12), (90, 130, 34), (150, 206, 52), (200, 286, 44), (236, 340, 18), (262, 372, 4)])
x0 = np.arange(n) * pitch; shapely.prepare(G)
def d(x): q = shapely.points(np.c_[np.full(len(y), x), y]); return shapely.distance(G.boundary, q) * np.where(shapely.contains(G, q), 1, -1)
K = rng.choice([0, .35, .7, 1.1, 1.7], n, p=[.2, .2, .22, .22, .16]); K[27] = 2.6; K[26] = K[28] = 0.
O = np.array([ease((d(x) + 2) / 40) * 8.4 * k for x, k in zip(x0, K)]); O = gaussian_filter1d(O, 9, axis=1)
S = []; push = np.zeros(len(y)); L0 = 34.
for i in range(n):
    a = L0 + x0[i] + push; b = a + 2 + O[i]; S += [line(np.c_[a, y], W, INK), line(np.c_[b, y], W, INK)]; m = (a + b) / 2; push = push + O[i]
    w = b - a - W
    on = np.flatnonzero(w > .5)
    if len(on) > 60 and i != 11:
        u, v = on[0], on[-1]; q = (y >= y[u]) & (y <= y[v])
        reach = rng.choice([0, .2, .45, .8], p=[.2, .3, .3, .2]) * rng.uniform(.8, 1.2)
        for j in range(12):                                   # the red comes up from the lower end, along the far wall
            top = v - (v - u) * reach * (1 - (j / 9) ** .8) * rng.uniform(.82, 1.08) if j < 9 else v
            g = q & (y > y[max(int(top), 0)]) & (w > j * .95 + .4)
            if g.sum() > 24: S.append(line(np.c_[b - W / 2 - .45 - j * .95, y][g], 1., C2))
S = L.crop(S, (9, 9, 576, 402))
if sys.argv[1] == 'save': L.save('a05-they-have-to-move-over', S, 'Solid black ribs part where something soft lies under them; there is no room, so the straight edge on the left becomes a hip on the right.', T)
else: show(sys.argv[1], S, T, boxes=[(150, 100, 120, 90), (330, 200, 120, 90)])
