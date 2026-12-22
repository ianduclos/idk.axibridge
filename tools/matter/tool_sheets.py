import sys; sys.path.insert(0, "tools/matter")
from tool_probe4 import *

def rows(r, x0, x1, ys, h=7., dens=1., short=.2):
    """Even rows of small upright marks, one unbroken line per block."""
    P = []; heights = np.array([1, 1, 1, -.7, .45, 1.6]) * h; m = r.permutation(6)[:4]
    for y in ys:
        x = x0; end = x1 if r.random() > short else x0 + (x1 - x0) * r.uniform(.3, .7); P.append((x, y))
        while x < end:
            a = heights[m[r.integers(4)]]; w = [2.5, 2.5, 4, 6][r.integers(4)] * dens * h / 7
            P += [(x, y - a), (x + w, y - a), (x + w, y), (x + w * 1.8, y)]; x += w * 1.8
    return np.array(P, float)

def spokes(c, ends): return np.array([p for e in ends for p in (c, e)], float)

def make(D, b, l1, l2, d1, d2, p1, p2, W, H, it=5, gain=.8, elbow=1, m=12):
    """D: list of (demand, tries, pen, colour). One arm does everything on the sheet."""
    f = lambda h: arm(h, b, l1, l2, d1=d1, d2=d2, play1=p1, play2=p2, elbow=elbow); s = []
    for d in D:
        I, n, w = d[:3]; A, Q = learn(res(I, .45), f, n, gain); s.append(dict(p=A[-1], w=w, c=d[3] if len(d) > 3 else INK))
        if len(d) > 4: s.append(dict(p=Q[-1], w=.25, c=d[4]))
    return fit(s, W, H, m), (W, H)

def page_struck():
    # rows; round them one heavy closed frame; one heavy line from corner to corner
    r = rg(5)
    D = [(rows(r, 24, 196, np.arange(34, 270, 13.)), 5, .28), (J(box(14, 16, 192, 262), [[206, 278]]), 4, 1.3)]
    s, z = make(D, (128, 165), 78, 68, -2, 1.5, .02, .05, 218, 300); return s, z, dict(seed=5)
def page_fan():
    r = rg(9)
    D = [(rows(r, 150, 285, np.arange(30, 200, 12.), 6), 5, .28), (spokes((20, 190), [(20 + 270 * np.sin(a), 190 - 185 * np.cos(a)) for a in np.linspace(0, 1.5, 13)]), 5, .28), (box(140, 18, 150, 185), 5, 1.2)]
    s, z = make(D, (175, 120), 92, 72, -4, 3, .02, .06, 300, 218); return s, z, dict(seed=9)
def two_columns():
    # two arms, two columns; each is also asked for the other's margin
    r = rg(12); L = rows(r, 15, 135, np.arange(25, 205, 11.), 6, short=.1); R = rows(r, 165, 285, np.arange(25, 205, 11.), 6, short=.1)
    a, _ = make([(L, 5, .28), (np.array([[15, 12], [285, 12], [285, 212]], float), 4, 1.1)], (95, 120), 66, 58, -3, 2, .02, .05, 300, 218)
    f = lambda h, b: arm(h, b, 66, 58, d1=-3, d2=2, play1=.02, play2=.05)
    s = []
    for I, b, n, w, c in [(L, (95, 90), 5, .28, INK), (R, (195, 150), 5, .28, INK), (J([[15, 12], [285, 12], [285, 212]]), (95, 90), 3, 1.1, INK), (J([[285, 216], [15, 216], [15, 12]]), (195, 150), 3, 1.1, INK)]:
        s.append(dict(p=learn(res(I, .45), lambda h: f(h, b), n, .8)[0][-1], w=w, c=c))
    return fit(s, 300, 218, 12), (300, 218), dict(seed=12)
def patience():
    # the same nine rules asked for with growing patience: the first given up at once, the last insisted on
    D = [(J([[15, y], [285, y], [285, y + 9], [15, y + 9], [15, y]]), 1 + int(i * 1.3), .3 + (i == 6) * 1.0) for i, y in enumerate(np.arange(20, 200, 19.))]
    s, z = make(D, (120, 112), 84, 70, -4, 3, .03, .08, 300, 218); return s, z, dict()
def long_scroll():
    r = rg(15)
    D = [(rows(r, 20, 440, np.arange(30, 130, 14.), 8, short=0), 3, .28), (J([[10, 78], [450, 78]]), 5, 1.4)]
    s, z = make(D, (250, 95), 120, 96, -3, 2.5, .02, .04, 450, 170, gain=.6); return s, z, dict(seed=15)
def nested():
    # one unbroken squared spiral into the shoulder itself
    P = []; k = 13
    for i in range(k):
        a = 128 - i * 10; P += [(130 - a, 130 - a), (130 + a, 130 - a), (130 + a, 130 + a), (130 - a + 10, 130 + a)]
    D = [(np.array(P, float), 4, .4)]
    s, z = make(D, (143, 139), 88, 76, -4, 3, .03, .07, 260, 260); return s, z, dict()
if __name__ == "__main__":
    for f in (page_struck, page_fan, two_columns, patience, long_scroll, nested): G(f, "s1-")
