"""Q11b. The dissenters kept in for real, threading the corridors of an uneven maze."""
from r11_layers_grow import *
from r11_layers_9 import uneven
from multiprocessing import Pool
W, H = 640, 900; r = np.random.default_rng(23); w = [noise(W, H, 150, k) for k in (41, 42)]; Z = []
for x in uneven(-15, W + 30, 9, 85): y = np.arange(-15, H * r.uniform(.45, 1.1), 2.); Z.append(np.c_[np.full(len(y), x), y])
for y in uneven(-15, H * .8, 10, 90): x = np.arange(-15, W * r.uniform(.6, 1.1), 2.); Z.append(np.c_[x, np.full(len(x), y)])
Z = inside(bend(Z, lambda q: 34 * np.c_[w[0].at(q), w[1].at(q)]) + tangle_hands(W, H, [("dance_thrusting", 52, 3, -.2, .35, 1.3, .8, .7)]), W, H, 12); K = Tangle(Z); base = np.random.default_rng(19).integers(0, 2, len(K.X))
B0 = [((letgo(q, cl, lambda z: np.ones(len(z)), [1.6]) or [close(q, cl)])[0]) for q, cl in K.rings(base)]
edge = [np.c_[np.arange(0, W), np.full(W, v)] for v in (13., H - 13.)] + [np.c_[np.full(H, v), np.arange(0, H)] for v in (13., W - 13.)]; wall = np.vstack([res(p, .8) for p in B0 + edge]); tr = cKDTree(wall)
def ring(c, a): t = np.linspace(0, 2 * np.pi, 13)[:-1]; return c + a * np.c_[np.cos(t), np.sin(t)]
g = r.uniform([20, 20], [W - 20, H - 20], (6000, 2)); g = g[tr.query(g)[0] > 4.2]; seeds = []
for c in g:
    if all(np.hypot(*(c - s)) > 62 for s in seeds) and (c[1] - .55 * c[0] < H * .62): seeds.append(c)
    if len(seeds) == 26: break
def job(i): return grow([(ring(c, 2.6), True) for c in seeds], lambda q: np.ones(len(q)), 620, 4.2, step=1.6, seed=3, most=26000, wall=wall, hard=1.3, crowd=True)
if __name__ == "__main__":
    a = job(0); print("crossings", len(K.X), "seeds", len(seeds), sum(map(len, a))); C = [(RED, BLUE, ORANGE)[k] for k in r.choice(3, len(a), p=[.45, .35, .2])]
    out = pen(B0, INK, .7) + sum((pen([p], c, .5) for p, c in zip(a, C)), [])
    put("q11b-dissenters-in-corridors", trim(out, W, H, 11), (W, H), "Black is one way of opening an uneven maze. Small loops start in its corridors and grow without crossing the black or each other, so they thread or fill as the space allows.", (60, 60, 170, 150))
