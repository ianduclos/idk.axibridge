import sys; sys.path.insert(0, "tools/matter")
from tool_probe2 import *
def hole_windup():
    I = res(errand(rg(21), 218, 300, 7, 24), .5)
    f = lambda h: arm(h, (120, 130), 88, 60, d1=-6, d2=5, play1=.05, play2=.12)
    A, Q = learn(I, f, 9, .8)
    return fit([dict(p=Q[-1], w=.25, c=BLUE), dict(p=A[-1], w=.9)], 218, 300), (218, 300), dict(seed=21)
def two_fight():
    # both arms hold the pen; each corrects the whole error as if alone
    I = res(errand(rg(8), 300, 218, 7, 40), .5)
    f = lambda h: arm(h, (150, 330), 170, 175, d1=-16, d2=11, play1=.05, play2=.16); g = lambda h: arm(h, (150, -110), 170, 175, d1=9, d2=-18, play1=.09, play2=.08, elbow=-1)
    a = I.copy(); b = I.copy()
    for k in range(11):
        A, B = f(a), g(b); pen = .5 * (A + B); e = I - pen
        a = a + 1.0 * e; b = b + .6 * e
    return fit([dict(p=pen, w=.25, c=BLUE), dict(p=a, w=.9), dict(p=b, w=.35, c=RED)], 300, 218), (300, 218), dict(seed=8)
def ledger_aim():
    P = []
    for i, y in enumerate(np.arange(20, 280, 16)):
        P += [(14, y), (204, y), (204, y + 8)] if i % 2 == 0 else [(204, y), (14, y), (14, y + 8)]
        if i in (4, 9): P += [(60, y), (60, y - 50), (120, y - 50), (120, y), (60, y)]
    I = res(np.array(P, float), .5)
    f = lambda h: arm(h, (109, 150), 100, 72, play1=.03, play2=.08, d2=-6, d1=4)
    A, Q = learn(I, f, 5, .8)
    return fit([dict(p=A[-1], w=.45)], 218, 300), (218, 300), dict(it=5)
def relay():
    # one long level line and its comb, handed from shoulder to shoulder; none of them agrees where level is
    P = [(20, 60)]; x = 20
    for i in range(27): P += [(x, 60), (x + 7, 60), (x + 7, 84 + 5 * (i % 4)), (x + 14, 84 + 5 * (i % 4)), (x + 14, 60)]; x += 14
    P += [(400, 60), (400, 110), (20, 110), (20, 60)]
    I = res(np.array(P, float), .5); s = []
    for j, (bx, by) in enumerate([(40, 150), (150, -20), (255, 165), (370, 0)]):
        q = arm(I, (bx, by), 95, 90, d1=[-9, 7, -4, 10][j], d2=[8, -11, 12, -6][j], play1=.03, play2=.14, grow=3)
        k = np.abs(I[:, 0] - (65 + 95 * j)) < 62; e = np.flatnonzero(np.diff(np.r_[0, k, 0]))
        for a, b in zip(e[::2], e[1::2]):
            if b - a > 4: s.append(dict(p=q[a:b], w=[.9, .3, .3, .9][j], c=[INK, BLUE, INK, INK][j]))
    return fit(s, 420, 170), (420, 170), dict()
def arm_and_string():
    I = res(errand(rg(12), 300, 218, 6, 40), .5)
    f = lambda h: slack(arm(h, (300, 330), 190, 195, d1=-16, d2=11, play1=.05, play2=.12), 12.)
    A, Q = learn(I, f, 9, .7)
    return fit([dict(p=Q[-1], w=.25, c=BLUE), dict(p=A[-1], w=.6)], 300, 218), (300, 218), dict(seed=12)
def straight_tries():
    # two long straight rules and one small square, nothing else, tried eleven times
    I = res(np.array([[15, 100], [285, 100], [285, 108], [160, 108], [160, 122], [174, 122], [174, 108], [15, 108]], float), .4)
    f = lambda h: arm(h, (150, 185), 80, 82, d1=-7, d2=5, play1=.05, play2=.1)
    A, Q = learn(I, f, 11, .7)
    return fit([dict(p=a, w=.25 if i < 11 else 1.4) for i, a in enumerate(A)] + [dict(p=Q[-1], w=.3, c=RED)], 300, 218), (300, 218), dict()
def copy_of_copy():
    r = rg(30); I = res(errand(r, 90, 70, 5, 8), .3); s = []; q = I
    for j in range(12):
        s.append((j, q - q.mean(0))); q = arm(q, (45, 110), 70, 62, d1=2.5, d2=-3, play1=.02, play2=.1)
    out = []
    pos = [(45, 40, .5), (45, 95, .6), (45, 160, .8), (150, 60, 1.5), (240, 130, 1.9), (110, 165, 1.1)]
    for (j, q), (x, y, k) in zip(s[::2], pos): out.append(dict(p=q * k + [x, y], w=.25 + (k > 1) * .3 + (k > 1.8) * .7))
    return out, (300, 218), dict(seed=30)
if __name__ == "__main__":
    for f in (hole_windup, two_fight, ledger_aim, relay, arm_and_string, straight_tries, copy_of_copy): G(f, "p3-")
