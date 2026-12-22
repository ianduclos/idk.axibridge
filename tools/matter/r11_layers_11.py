"""Q11. The dissenter starts as a small loop in the crossing and grows, but may not cross the agreed line. One pen doesn't know the rule."""
from r11_layers_grow import *
from multiprocessing import Pool
W, H = 900, 640
Z = inside(tangle_hands(W, H, [("matisse", 41, 4, -.15, -.2, .9, 1.3, .5), ("marden", 17, 4, .15, -.1, 1.1, 1.1, -.4), ("river_oxbow", 23, 4, -.2, .2, 1.3, .9, .2)]), W, H, 12)
K = Tangle(Z); base = np.random.default_rng(9).integers(0, 2, len(K.X)); r = np.random.default_rng(16)
B0 = [((letgo(q, cl, lambda z: np.ones(len(z)), [1.6]) or [close(q, cl)])[0]) for q, cl in K.rings(base)]
edge = [np.c_[np.arange(0, W), np.full(W, 13.)], np.c_[np.arange(0, W), np.full(W, H - 13.)], np.c_[np.full(H, 13.), np.arange(0, H)], np.c_[np.full(H, W - 13.), np.arange(0, H)]]; wall = np.vstack([res(p, 1.) for p in B0 + edge])
def ring(c, a=1.6): t = np.linspace(0, 2 * np.pi, 15)[:-1]; return c + a * np.c_[np.cos(t), np.sin(t)]
tr = cKDTree(wall); near = np.hypot(*((K.xy - [W * .3, H * .5]) / [1.3, 1]).T); ok = [k for k in np.argsort(near + r.uniform(0, 260, len(near))) if tr.query(K.xy[k])[0] > 1. and (K.xy[k] > 25).all() and (K.xy[k] < [W - 25, H - 25]).all()]
seeds = [];
for k in ok:
    if all(np.hypot(*(K.xy[k] - K.xy[j])) > 45 for j in seeds): seeds.append(k)
    if len(seeds) == 15: break
def job(i):
    if i == 0: return grow([(ring(K.xy[k], 2.2), True) for k in seeds], lambda q: np.ones(len(q)), 520, 4.8, step=2., seed=3, most=30000, wall=wall)
    return grow([(ring(A([W * .74, H * .4]), 6), True), (ring(A([W * .2, H * .86]), 6), True)], lambda q: np.ones(len(q)), 560, 9., step=3., seed=5, most=7000)
if __name__ == "__main__":
    print("crossings", len(K.X), "seeds", len(seeds))
    with Pool(2) as P: a, y = P.map(job, (0, 1), chunksize=1)
    out = pen(B0, INK, .7) + sum((pen([p], (RED, BLUE)[[0, 1, 1, 0, 1, 0, 0, 1][i % 8]], .5) for i, p in enumerate(a)), []) + pen(y, YELLOW, .8); print(len(a), sum(map(len, a)), sum(map(len, y)))
    put("q11-dissenter-kept-in", trim(out, W, H, 11), (W, H), "The black line is what the pens agreed on. In some crossings a dissenter begins as a tiny loop and grows, but may cross nobody. Gold doesn't know the rule.", (180, 220, 190, 150))
