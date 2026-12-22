"""Q10. Where the pens disagree, the line gets longer."""
from r11_layers_grow import *
from multiprocessing import Pool
W, H = 680, 880
Z = inside(tangle_hands(W, H, [("river_oxbow", 14, 4, -.35, -.15, 1.2, .9, .8), ("dance_thrusting", 44, 4, .15, .1, 1.2, 1.2, .3), ("matisse", 31, 3, -.2, .45, 1., .8, -.3)]), W, H)
K = Tangle(Z); L = noise(W, H, 110, 25); loose = lambda q: ease(.36 + .7 * L.at(q)); base = np.random.default_rng(8).integers(0, 2, len(K.X))
def one(i):
    R = [((letgo(q, cl, lambda z: np.ones(len(z)), [1.2]) or [close(q, cl)])[0], cl) for q, cl in K.rings(coins(K, base, loose, 120 + i))]; R = [(q[:-1] if cl else q, cl) for q, cl in R]
    return grow(R, lambda q: ease(loose(q) * 1.6 - .5), 230, [5.2, 6., 7.5][i], seed=i)
if __name__ == "__main__":
    print("crossings", len(K.X))
    with Pool(2) as P: S = P.map(one, range(3), chunksize=1)
    out = sum((pen(s, c, w) for s, c, w in zip(S, (INK, RED, YELLOW), (.45, .6, .8))), []); print([sum(map(len, s)) for s in S])
    put("q10-longer-where-they-disagree", trim(out, W, H, 11), (W, H), "Three pens on one tangle. Agreed lines stay as they were drawn; where the pens disagree the line grows and has to fold to find room, never crossing its own pen.", (200, 300, 180, 160))
