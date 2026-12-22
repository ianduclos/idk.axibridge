"""rope probes, fourth set: whole histories."""
from rope_hist import *


def strung(seed, size=(300, 300)):
    """a page nailed in a few places; six hands draw it outward until it is mostly tension"""
    g = np.random.default_rng(seed); W = World(size, mu=.5, dt=1/2500); p, c = doc(g, (80, 80, 220, 220), 5)
    i = lay(W, p); n = len(i); hs = [i[int(f*n)] for f in (0, .17, .36, .52, .7, .84, .999)]
    for k in g.integers(0, n, 9): W.w[i[k]] = 0
    for h, a in zip(hs, g.permutation(7)*2*np.pi/7+g.normal(0, .2, 7)):
        W.move(h, (150+135*np.cos(a), 150+135*np.sin(a), 2), 5, 7e5)
    W.go(5.5); W.free(); W.go(.5); return W


def absent(seed, size=(300, 218)):
    """a dense page into which an unseen notched thing is pushed; a rod is laid across the hollow it leaves"""
    g = np.random.default_rng(seed); W = World(size, mu=.4, dt=1/2500)
    p, c = doc(g, (18, 16, 282, 202), 6, cols=(2, 4), fill=.85); i = lay(W, p); stockify(W, i, p, c, g); W.ceil[:] = 2.6
    shove(W, [(100, -70), (190, -75), (185, -30), (160, -28), (158, -8), (120, -5), (118, -34), (98, -36)], (22, 118), 35)
    W.ceil[:] = 1e9; h = rod(W, [(20, 180), (285, 30)]); W.go(.5); pull(W, h[0], (60, 208), 40, 5e6); W.go(.5); return W


def dragged(seed, size=(218, 300)):
    """a lead bar laid on the page and hauled by one end; the page goes with it as far as it can"""
    g = np.random.default_rng(seed); W = World(size, mu=.35, mus=.8, dt=1/2500)
    p, c = doc(g, (22, 22, 196, 278), 7, cols=(1, 3)); i = lay(W, p); stockify(W, i, p, c, g, chance=.25)
    h = rod(W, [(10, 70), (110, 60), (205, 90)], 2.2, 'lead', m=12); W.go(.5)
    pull(W, h[-1], (190, 285), 50, 2e7); pull(W, h[0], (30, 200), 40, 2e7); W.go(.6); return W


def twice(seed, size=(300, 218)):
    """two pages by two lines, one over the other; the under one is pulled out"""
    g = np.random.default_rng(seed); W = World(size, mu=.4, dt=1/2500)
    p, c = doc(g, (20, 40, 200, 200), 4, cols=(1, 2)); i = lay(W, p, .6)
    q, c2 = doc(g, (110, 20, 280, 170), 3, cols=(1, 2)); q = lift(q, 1.1, 1.375); q[:, 2] += 4
    j = W.rope(q, 'wire', r=1.1, l=1.375, m=2.5, B=3e5, y=.08, natural=True); W.go(.4)
    pull(W, i[-1], (10, 10), 45); W.hold(i[-1]); pull(W, i[len(i)//2], (292, 205), 45); W.free(); W.go(.6); return W


if __name__ == '__main__': go((strung, absent, dragged, twice), 'd')
