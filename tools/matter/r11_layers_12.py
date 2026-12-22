"""Q12. The real quarrels: each crossing where one pen stands alone sets the line growing there, the lone pen most."""
from r11_layers_grow import *
from multiprocessing import Pool
W, H = 900, 660
Z = inside(tangle_hands(W, H, [("dance_thrusting", 61, 4, -.1, -.25, .85, 1.2, 1.1), ("river_oxbow", 33, 5, .05, .05, 1.2, 1.1, -.25), ("mime_mantis", 14, 4, .35, .3, .8, .9, .5), ("matisse", 53, 3, -.3, .1, 1.1, .8, .2)]), W, H)
K = Tangle(Z); n = len(K.X); r = np.random.default_rng(27); base = r.integers(0, 2, n); T0 = noise(W, H, 130, 33)
odds = np.clip(.16 + .22 * T0.at(K.xy), .0, .6); quarrel = r.random(n) < odds; lone = np.where(quarrel, r.integers(0, 3, n), -1)
Q = [cKDTree(K.xy[lone == i]) for i in range(3)]; allq = cKDTree(K.xy[quarrel]); reach = 46
def one(i):
    coin = np.where(lone == i, 1 - base, base); R = [((letgo(q, cl, lambda z: np.ones(len(z)), [1.2]) or [close(q, cl)])[0], cl) for q, cl in K.rings(coin)]; R = [(q[:-1] if cl else q, cl) for q, cl in R]
    rate = lambda q: np.maximum(ease(1.35 - Q[i].query(q)[0] / reach * 1.2), .5 * ease(1.1 - allq.query(q)[0] / reach * 1.3))
    return grow(R, rate, 250, [4.4, 5.6, 7.][i], seed=i, most=30000)
if __name__ == "__main__":
    print("crossings", n, "quarrels", quarrel.sum(), [(lone == i).sum() for i in range(3)])
    with Pool(2) as P: S = P.map(one, range(3), chunksize=1)
    out = sum((pen(s, c, w) for s, c, w in zip(S, (BLUE, MAGENTA, GREEN), (.5, .6, .7))), [])
    put("q12-real-quarrels", trim(out, W, H, 11), (W, H), "Three pens on one tangle. Only where one pen stands alone at a crossing does the line grow and fold there, most of all the lone pen's.", (500, 250, 190, 150))
