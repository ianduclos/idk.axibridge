"""Misuse. Water into a brain with a hole in its sight; a brain that tires."""
from r13_eye_b import *
from r13_eye_d import film
def g01():
    "Reflections in water, seen with a blind patch. Nothing arrives from there, so the cells inside turn up their gain until they see something; what they make up has to fit the lines at the rim."
    S = (760., 500.); s0 = film("h2o-0402s", S, levels=(.3, .6), sig=2.5, least=40); g = (190., 330.); o = []; H = Half(1, g, 640., a=32., h=.0125, reach=6., hat=1.6, iso=.25, beta=.55); I = H.feed(s0)
    v = nd.gaussian_filter(np.random.default_rng(8).normal(size=H.ok.shape), 24); v /= v.std(); Y, X = np.mgrid[:H.ny, :H.nx]; hole = np.hypot((X - H.nx * .66) / 62, (Y - H.ny * .43) / 66) + .22 * v < 1; soft = nd.gaussian_filter(hole.astype(float), 2.)
    a = H.c.run(I * (1 - soft)[..., None] * 1.6, gain=(.55 + .95 * soft) * H.ok, steps=260, seed=4); q = H.out(a, nd.binary_dilation(hole, iterations=3), gap=1.5, least=5., lo=.22)
    def seen(p): z = H.to(p); return (nd.map_coordinates(hole.astype(float), [z[:, 1] - .5, z[:, 0] - .5], order=1) < .5) | (p[:, 0] < g[0])
    return keep([dict(p=res(p, .35), w=.45, c=INK) for p in s0], seen) + st(inside(q, S), .9, RED), S
def g02():
    "One stare, four moments. The cells that shout first grow tired and their rivals take over, so each moment denies the one before."
    S = (700., 500.); s0 = hand("trail_miner", 9, 7., (70, 40, 560, 420)); g = (300., 250.); o = st(s0, 3., INK); cols = {40: YELLOW, 95: RED, 150: BLUE, 215: INK}
    for side in (1, -1):
        H = Half(side, g, 520., a=34., h=.015, reach=6., hat=1.6, iso=.3, beta=.5); I = H.feed(s0); w = nd.gaussian_filter(I.max(-1), 9); w = ease(w / w.max() * 3.5 - .35); X = {}
        H.c.run(I * .7, gain=(.6 + .85 * w) * H.ok, steps=216, seed=6, tire=3.2, tau=11., each=lambda i, a: X.__setitem__(i, a.copy()) if i in cols else None)
        for i, c in cols.items(): o += st(inside(H.out(X[i], w > .15, gap=1.9, least=7., lo=.35), S), .4 if c == INK else .7, c)
        if side == 1: k = sorted(X); print("likeness of each moment to the one before", [round(float(np.corrcoef(X[a].ravel(), X[b].ravel())[0, 1]), 2) for a, b in zip(k, k[1:])])
    return o, S
if __name__ == "__main__":
    for n in sys.argv[1:]: t = time.time(); s, size = globals()[n](); quick(n, s, size); print(n, len(s), ink_time(s), round(time.time() - t), "s", flush=True)
