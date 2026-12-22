"""rope probes, third set: one line laid as a page, then its length is asked for."""
from rope import *
from rope_doc import *
from rope_a import spline


def transfer(seed, size=(300, 218)):
    """ruled rows are drawn out through a mouth and packed into a box that is then taken away"""
    W = World(size, mu=.45); p = []
    for k, y in enumerate(np.arange(24, 196, 5.5)):
        a = [(24, y), (165, y)]; p += a if k % 2 == 0 else a[::-1]
    p += [(185, 195), (198, 150), (216, 148)]
    i = W.rope(p, 'wire', r=.7, B=8e4, y=.15)
    bx = W.body([(212, 145), (212, 60), (278, 60), (278, 185), (212, 185), (212, 151)], 1.5)
    W.glass(210, 58, 280, 187, 1.2); W.mumap[60:186, 213:277] = .05
    W.roller(208, 148, 5, 0, 170, 6e5); W.go(9.)
    W.rolls = W.rolls[:0]; W.remove(bx); W.go(.6)
    return W


def page(seed, size=(218, 300)):
    """a page of figures in one line; three pulls, far apart in time"""
    g = np.random.default_rng(seed); W = World(size, mu=.5); p, c = doc(g, (25, 25, 193, 275), 5)
    i = W.rope(lift(p, .7), 'wire', r=.7, B=6e4, y=.1, natural=True)
    n = len(i)
    for f in g.uniform(.1, .9, 3):
        a = W.x[i[int(f*n)]]; to = np.clip(a[:2]+g.normal(0, 90, 2), 12, np.array(size)-12)
        T = np.hypot(*(to-a[:2]))/45; W.move(i[int(f*n)], (*to, 2.5), T, 8e5); W.go(T); W.free()
    W.go(.6); return W


def swell(seed, size=(300, 218)):
    """a steel ring in a field of ruled cords; something grows inside the ring"""
    W = World(size, planar=True, mu=.35, g=3000); t = np.linspace(0, 2*np.pi, 60)
    ring = W.rope(np.column_stack([130+13*np.cos(t), 104+13*np.sin(t)])[:-1], 'steel', r=1.3, B=6e6, m=2, closed=True)
    W.rope(spline([(123, 104), (130, 98), (137, 106)]), 'wire', B=2e5, y=.1)
    for y in np.arange(20, 200, 7.):
        if abs(y-104) > 16: W.rope([(20, y), (280, y)], 'string', r=.6)
        else: W.rope([(20, y), (112, y)], 'string', r=.6); W.rope([(148, y), (280, y)], 'string', r=.6)
    for n in range(130):
        W.grow(np.where(W.rid == 1)[0], 1.03); W.grow(np.where(W.rid == 0)[0], 1.010); W.go(.04)
    W.go(.5); return W


def press(seed, size=(300, 218)):
    """the page is pushed in from one side by a wall, under glass, and the wall withdrawn"""
    g = np.random.default_rng(seed); W = World(size, mu=.3); p, c = doc(g, (110, 20, 285, 198), 4, kinds='rows cols stairs zig saw spiral graph rule'.split())
    W.rope(lift(p, .7), 'wire', r=.7, B=2e5, y=.12, natural=True); W.ceil[:] = 1.3
    b = W.body([(100, 10), (92, 80), (104, 120), (92, 210)], 2); far = W.body([(294, 0), (294, 218)], 2)
    W.push(b, 32, 0); W.go(3.); W.push(b, -30, 0); W.go(1.); W.remove(b); W.go(.4)
    return W


def twostock(seed, size=(300, 218)):
    """one line, string for the first part and wire after; pulled over nails from the string end"""
    W = World(size, mu=.5); p = []
    for k, x in enumerate(np.arange(60, 262, 6)):
        a = [(x, 40), (x, 175)]; p += a if k % 2 == 0 else a[::-1]
    i = W.rope(p, 'string', r=.7); n = len(i); h = i[int(.45*n):]; W.B[h] = 3e5; W.yl[h] = .06; W.creep[h] = .03; W.w[h] = .5
    j = i[int(.22*n)]; W.move(j, (30, 200, 3), 3, 9e5); W.go(3); W.free()
    j = i[int(.7*n)]; W.move(j, (285, 20, 3), 3, 2e6); W.go(3); W.move(j, (150, 12, 3), 2, 2e6); W.go(2); W.free()
    W.go(.6); return W


if __name__ == '__main__': go((transfer, page, swell, press, twostock), 'c')
