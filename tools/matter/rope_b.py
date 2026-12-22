"""rope probes, second set: different in kind."""
import time
from rope import *
from rope_a import spline


def unravel(seed, size=(300, 218)):
    """one string laid as ruled rows; its end is pulled, then its middle; friction keeps the rest"""
    W = World(size, planar=False, mu=.55); p = []
    for k, y in enumerate(np.arange(30, 190, 5)):
        a = [(40, y), (240, y)]; p += a if k % 2 == 0 else a[::-1]
    i = W.rope(p, 'string', r=.6, B=2e3)
    W.move(i[-1], (285, 60, 3), 4., f=6e5); W.go(4.)
    m = i[int(len(i)*.33)]
    W.move(m, (20, 120, 2), 3., f=6e5); W.go(3.); W.free(); W.go(.8)
    return W


def wall(seed, size=(218, 300)):
    """the sheet hangs: weight points down it, invisible shelves catch rope fed from above, then go"""
    W = World(size, planar=True, mu=.02, g=3000, damp=6); W.G[1] = 2500.
    sh = [W.body([(30, 120), (110, 128)], 1.5), W.body([(105, 190), (195, 180)], 1.5), W.body([(-5, 290), (225, 290)], 2)]
    for x, st, kw in [(70, 'wire', dict(B=2e5, y=.12, r=1.)), (150, 'string', dict(r=.8))]:
        i = W.rope([(x+3*np.sin(t/40), t-1100) for t in np.arange(0, 1101, 4.)], st, **kw)
        W.w[i] = 0; W.v[i, 1] = 160
        W.ropes[-1]['m'] = STOCK[st]['m']
    for n in range(320):
        for k in (3, 4):
            i = np.where(W.rid == k)[0]; f = i[(W.w[i] == 0) & (W.x[i, 1] > 6)]
            W.w[f] = 1/W.ropes[k]['m']
        W.go(.02)
        if n == 170: W.remove(0)
        if n == 260: W.remove(1)
    i = np.where(W.w == 0)[0]; W.go(1.)
    return W


def vessel(seed, size=(218, 218)):
    """two residents keep growing in an invisible box; the box goes; they half recover"""
    W = World(size, planar=True, mu=.08, g=3000)
    box = W.body([(45, 45), (170, 45), (170, 175), (45, 175)], 2, closed=True)
    a = W.rope(spline([(60, 70), (110, 90), (155, 70)]), 'wire', B=2e6, y=.08)
    b = W.rope(spline([(60, 150), (110, 130), (155, 155)]), 'steel', r=1.6, m=3, B=2e7)
    for n in range(150):
        W.grow(np.where(W.rid == 1)[0], 1.021)
        if n < 100: W.grow(np.where(W.rid == 2)[0], 1.012)
        W.go(.05)
    W.remove(box); W.go(.8)
    return W


def cradle(seed, size=(300, 218)):
    """taut cords hooked on one another: nothing is straight except by agreement"""
    g = np.random.default_rng(seed); W = World(size, planar=True, mu=.1, g=2000, damp=8)
    y = np.linspace(20, 200, 7); 
    # interleaved U loops: each hooks the next
    L = [[(10, 20), (170, 30), (170, 60), (10, 70)], [(290, 15), (150, 42), (150, 52), (290, 100)],
         [(290, 205), (215, 72), (232, 60), (292, 130)]]
    W.rope(L[0], 'string'); W.rope([(290, 12), (140, 38), (140, 56), (290, 150)], 'string', r=1.4, m=2)
    W.rope([(100, 215), (120, 45), (155, 47), (190, 215)], 'wire')
    for k, (a, b) in enumerate([((4, 4), (6, 150)), ((296, 60), (296, 180)), ((70, 214), (150, 214))]):
        i = W.of(k); W.move(i[0], a, 2.); W.move(i[-1], b, 2.)
    W.go(2.5); W.free(W.of(0)[0]); W.free(W.of(2)[-1]); W.go(1.5)
    return W


def crowd(seed, size=(300, 218)):
    """things bent to remember angles, swept up by one heavy line"""
    W = World(size, planar=True, mu=.4); kw = dict(natural=True, r=.6, B=3e5, y=.6, creep=.02)
    st = [(30, 40)]
    for k in range(7): st += [(30+12*(k+1), 40+10*k), (30+12*(k+1), 50+10*k)]
    W.rope(st, 'wire', **kw)
    W.rope([(130, 40), (180, 40), (180, 90), (130, 90)], 'wire', closed=True, **kw)
    W.rope([(200+8*k, 40+(k % 2)*40) for k in range(10)], 'wire', **kw)
    t = np.linspace(0, 1, 500); W.rope(np.column_stack([150+100*t, 110+12*np.sin(60*t)]), 'steel', natural=True, r=.6)
    W.rope([(60, 120), (60, 150), (100, 150), (100, 120), (75, 120), (75, 138), (88, 138)], 'wire', **kw)
    h = W.rope([(15, 200), (285, 208)], 'lead', r=1.8, y=.004)
    W.move(h[len(h)//3], (120, 60), 4.); W.move(h[-1], (270, 60), 3.)
    W.go(4.); W.free(); W.go(1.)
    return W


def tabled(seed, size=(300, 218)):
    """a ruled table of cords, columns lying over rows; a frame dragged over it, some cells keep loops"""
    W = World(size, mu=.5)
    for y in np.arange(30, 191, 16): i = W.rope([(30, y), (270, y)], 'string', r=.5); W.fix(i[0])
    for x in np.arange(40, 261, 27): i = W.rope([(x, 22, 2), (x, 198, 2)], 'string', r=.5, B=3e3); W.fix(i[-1])
    W.go(.3)
    f = W.body([(60, 10), (100, 14), (96, 40), (56, 36)], 3, closed=True)
    for vx, vy, T in [(15, 35, 2.5), (45, 5, 2.), (10, -35, 1.5)]: W.push(f, vx, vy); W.go(T)
    W.remove(f); W.go(.5)
    return W


if __name__ == '__main__':
    go((unravel, wall, vessel, cradle, crowd, tabled), 'b')
