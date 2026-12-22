"""rope probes, first set: four different kinds of history."""
import time
from rope import *


def spline(pts, n=400):
    from scipy.interpolate import CubicSpline
    p = np.array(pts, float); t = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    return CubicSpline(t, p)(np.linspace(0, t[-1], n))


def ledger(seed):
    """ruled strings, slack, held at the ends; a heavy rope is dragged through; pegs appear, vanish"""
    g = np.random.default_rng(seed); W = World(planar=True, mu=.5)
    ys = np.linspace(35, 185, 16); R = []
    for k, y in enumerate(ys):
        i = W.rope([(30, y), (270, y)], 'string' if k % 4 else 'wire', r=.6)
        R.append(i); 
        if k % 3 != 1: W.hold(i[0])
        if k % 3 != 2: W.hold(i[-1])
    W.peg(95, 15, 9)
    # plough down then across then up
    for x, y in [(110, 120), (185, 150), (205, 60), (150, 90)]:
        T = np.hypot(x-W.pegs[0, 0], y-W.pegs[0, 1])/60
        W.pegs[0, 3] = (x-W.pegs[0, 0])/T; W.pegs[0, 4] = (y-W.pegs[0, 1])/T
        W.go(T)
    W.pegs = W.pegs[:0]; W.free(); W.go(1.5)
    return W


def jam(seed):
    """one wire fed into a shrinking court of pegs, 2D: no over or under, it must fold"""
    g = np.random.default_rng(seed); W = World(planar=True, mu=.15, g=3000)
    i = W.rope(spline([(20, 40), (80, 60), (120, 40), (200, 70), (280, 50)]), 'wire', B=1.5e6)
    j = W.rope(spline([(20, 180), (100, 170), (180, 190), (280, 170)]), 'steel', B=3e6)
    for a in (i, j):
        W.hold(a[0]); W.hold(a[-1])
    for x, y, R in [(90, 110, 14), (190, 120, 22), (140, 80, 8), (235, 95, 6)]: W.peg(x, y, R)
    # grow: the ropes gain length
    for k in range(40):
        W.l0[i] *= 1.022; W.l0[j] *= 1.012; W.go(.12)
    W.pegs = W.pegs[:0]; W.free(i[0], j[-1]); W.go(1.0)
    return W


def dropped(seed):
    """3D: rope dropped in loops, one end dragged away until it bites, steel springs"""
    g = np.random.default_rng(seed); W = World(mu=.5)
    t = np.linspace(0, 1, 900)
    p = np.column_stack([60+150*t+26*np.cos(38*t), 110+20*np.sin(7*t)+30*np.sin(38*t), 6+60*t])
    i = W.rope(p, 'wire', B=3e5)
    W.go(1.2)
    k = W.rope([(40, 190, 8), (160, 100, 8), (260, 30, 8)], 'steel', r=1.4, m=3)
    W.go(.5)
    W.move(i[0], (30, 200, 1), 2.); W.go(2.)
    W.move(i[len(i)//2], (150, 15, 12), 2.); W.go(2.)
    W.free(); W.go(1.)
    return W


def cinch(seed):
    """3D: two ropes lying round removed things, pulled tight against each other"""
    W = World(mu=.35)
    a = W.rope(spline([(20, 60), (90, 40), (150, 110), (90, 170), (50, 120), (120, 70), (220, 90), (285, 40)]), 'string', B=2e4, r=1.)
    P = [W.peg(95, 105, 24), W.peg(200, 130, 17), W.peg(160, 60, 10)]
    b = W.rope(np.column_stack([spline([(280, 190), (190, 160), (175, 100), (240, 110), (215, 165), (120, 140), (60, 190), (15, 150)]), np.full(400, 6.)]), 'wire')
    W.go(.6)
    W.move(a[0], (10, 30, 1), 2.); W.move(a[-1], (295, 90, 1), 2.); W.move(b[0], (290, 120, 1), 2); W.move(b[-1], (15, 205, 1), 2)
    W.go(2.2)
    W.pegs = W.pegs[:0]; W.free(a[0], b[-1]); W.go(1.5)
    return W


if __name__ == '__main__':
    for f in (ledger, jam, dropped, cinch):
        t = time.time()
        try: W = f(1)
        except RuntimeError as e: print(f.__name__, e); continue
        save('rope', f'a-{f.__name__}', W.lines(), seed=1, params=dict(f=f.__name__)); print(f.__name__, len(W.x), round(time.time()-t, 1))
