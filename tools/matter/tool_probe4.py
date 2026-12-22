import sys; sys.path.insert(0, "tools/matter")
from tool_probe3 import *
def J(*p): return np.vstack([np.asarray(a, float) for a in p])
def rings_off():
    # five rings, closed, evenly spaced, then one upright through them all; the shoulder is inside the third ring
    I = res(J(*[ring(110, 110, r, r, -np.pi/2, 1.0) for r in (92, 74, 56, 38, 20)], [[110, 110], [110, 5], [110, 215]]), .5)
    f = lambda h: arm(h, (150, 135), 78, 62, d1=-5, d2=4, play1=.05, play2=.1)
    A, Q = learn(I, f, 6, .8)
    return fit([dict(p=A[-1], w=.4)], 260, 260), (260, 260), dict(it=6)
def page():
    # a page of even rows; the shoulder is under row nine
    P = []; r = rg(3)
    for j, y in enumerate(np.arange(20, 280, 15.)):
        x = 14.; end = 204 if j % 5 != 4 else 90
        P.append((x, y))
        while x < end:
            h = [7, 7, 7, -5, 3][r.integers(5)]; w = [2.5, 2.5, 4, 6][r.integers(4)]
            P += [(x, y - h), (x + w, y - h), (x + w, y), (x + w * 1.8, y)]; x += w * 1.8
    I = res(np.array(P), .4)
    f = lambda h: arm(h, (125, 158), 74, 66, d1=-2, d2=1.5, play1=.02, play2=.05)
    A, Q = learn(I, f, 5, .8)
    return fit([dict(p=A[-1], w=.3)], 218, 300), (218, 300), dict(it=5)
def big_small():
    I = res(J([[20, 200], [280, 20], [285, 205], [20, 200]], box(150, 150, 9, 9, turns=3), [[20, 200], [60, 30]], box(60, 30, 26, 14, turns=2), box(60, 30, 5, 5, turns=2)), .5)
    f = lambda h: arm(h, (190, 95), 66, 60, d1=-6, d2=5, play1=.05, play2=.1)
    A, Q = learn(I, f, 9, .8)
    return fit([dict(p=Q[-1], w=.25, c=BLUE), dict(p=A[-1], w=.7)], 300, 218), (300, 218), dict()
def three_reach():
    # one wide frame, crossed twice. three arms are each asked for all of it
    I = res(J(box(20, 20, 380, 100, turns=1), [[400, 120], [20, 70], [400, 70]]), .6); s = []
    for j, (b, w, c) in enumerate([((70, 85), 1.1, INK), ((215, 40), .3, RED), ((330, 100), .3, INK)]):
        A, Q = learn(I, lambda h: arm(h, b, 70, 62, d1=[-5, 4, 3][j], d2=[4, -5, -4][j], play1=.04, play2=.1), 3 + j, .7)
        s.append(dict(p=A[-1], w=w, c=c))
    return fit(s, 420, 200), (420, 200), dict()
def leftovers():
    # what the first arm could not do is given to the second, what that can't is given to the third
    I = res(errand(rg(17), 300, 218, 9, 20), .5); miss = np.ones(len(I), bool); s = []; T0 = [I]
    for j, b in enumerate([(95, 120), (215, 60), (180, 210)]):
        f = lambda h: arm(h, b, 72, 58, d1=-5, d2=4, play1=.04, play2=.1)
        e = np.flatnonzero(np.diff(np.r_[0, miss, 0])); nm = np.zeros(len(I), bool)
        for a, z in zip(e[::2], e[1::2]):
            if z - a < 12: continue
            A, Q = learn(I[a:z], f, 5, .8); s.append(dict(p=A[-1], w=[.3, .5, 1.2][j], c=[BLUE, INK, INK][j]))
            nm[a:z] = np.hypot(*(I[a:z] - Q[-1]).T) > 3
        miss = nm; print(j, miss.mean())
    return fit(s, 300, 218), (300, 218), dict(seed=17)
def pinned(seed=0, name=None):
    r = rg(seed); I = res(errand(r, 300, 218, 7, 24), .5); c = I.mean(0) + r.normal(0, 22, 2)
    f = lambda h: arm(h, c, 84, 62, d1=-6, d2=5, play1=.05, play2=.12)
    A, Q = learn(I, f, 6, .8)
    return fit([dict(p=Q[-1], w=.25, c=BLUE), dict(p=A[-1], w=.5)], 300, 218), (300, 218), dict(seed=seed)
def pinned41(): return pinned(41)
def pinned42(): return pinned(42)
def fan():
    # from one point, a ruled line to every place along the far edge, and back to the same point
    P = []
    for i in range(19): P += [(30, 150), (30 + 240 * min(1, i / 9), 20 + 180 * max(0, (i - 9) / 9))]
    I = res(np.array(P, float), .5)
    f = lambda h: arm(h, (165, 112), 88, 60, d1=-6, d2=4, play1=.03, play2=.08)
    A, Q = learn(I, f, 4, .8)
    return fit([dict(p=A[-1], w=.35)], 300, 218), (300, 218), dict()
if __name__ == "__main__":
    for f in (rings_off, page, big_small, three_reach, leftovers, pinned41, pinned42, fan): G(f, "p4-")
