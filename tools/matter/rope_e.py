"""rope probes, fifth set: the paper moves under the rope."""
from rope_hist import *


def disc(seed, size=(300, 218)):
    """ruled columns in one line; a disc of paper turns a third of the way, then a smaller one inside turns back"""
    g = np.random.default_rng(seed); W = World(size, mu=1.2, dt=1/2500); p = []
    for k, x in enumerate(np.arange(28, 273, 6.2)): a = [(x, 24), (x, 194)]; p += a if k % 2 == 0 else a[::-1]
    i = lay(W, p, .6, natural=False, B=4e3); W.turn(172, 104, 58, 1.9); W.turn(196, 90, 24, -2.4); W.go(.4); return W


def slip(seed, size=(218, 300)):
    """a page crossed by a fault: a diagonal band of paper slides away and comes part of the way back"""
    g = np.random.default_rng(seed); W = World(size, mu=1.2, dt=1/2500); p, c = doc(g, (30, 20, 188, 280), 7, cols=(1, 2), fill=.85)
    i = lay(W, p); stockify(W, i, p, c, g, chance=.3); W.fault(109, 150, -.5, 30, 70); W.fault(109, 150, -.5, 12, -95); W.go(.4); return W


def margin(seed, size=(300, 218)):
    """a narrow page at the left edge; everything on the right was pulled out of it"""
    g = np.random.default_rng(seed); W = World(size, mu=.45, dt=1/2500); p, c = doc(g, (14, 12, 92, 206), 11, cols=(1, 2), fill=.8)
    i = lay(W, p, .55); stockify(W, i, p, c, g, chance=.3, base=.55); n = len(i)
    nails = [W.peg(170, 60, 5), W.peg(215, 150, 9), W.peg(140, 170, 3)]
    for f, to in [(.12, [(150, 30), (200, 75), (285, 40)]), (.5, [(190, 110), (240, 170), (200, 200)]), (.83, [(130, 190), (270, 185), (285, 110)])]:
        for q in to: pull(W, i[int(f*n)], q, 60, 1.2e6, keep=True)
    W.pegs = W.pegs[:0]; W.free(i[int(.5*n)]); W.go(.8); return W


def mill(seed, size=(260, 260)):
    """a page on a turning disc while its loose end is held outside: it is wound"""
    g = np.random.default_rng(seed); W = World(size, mu=1., dt=1/2500); p, c = doc(g, (45, 40, 215, 200), 6, cols=(1, 3)); p = np.vstack([p, [(230, 240), (20, 245)]])
    i = lay(W, p); stockify(W, i, p, c, g, chance=.3); W.hold(i[-1], 2e6); W.hold(i[0], 2e6); W.turn(130, 118, 62, 2.6); W.free(); W.go(.6); return W


if __name__ == '__main__': go((margin, disc, slip, mill), 'e')
