import sys; sys.path.insert(0, "tools/matter")
from tool_probe1 import *
def G(f, prefix="p2-"):
    try:
        s, size, par = f(); print(f.__name__, len(s)); save(T, prefix + f.__name__, s, size=size, seed=par.get("seed", 1), params=par)
    except FileExistsError: print("skip", f.__name__)
    except Exception: traceback.print_exc()
rg = np.random.default_rng
def aim_generations():
    I = res(errand(rg(3), 300, 218, 6, 40), .5); s = [dict(p=I, w=.25, c=BLUE)]; a = I
    for g, L in enumerate((20, 12, 7)):
        A, Q = learn(a, lambda h: slack(h, float(L)), 7, .7); a = A[-1]; s.append(dict(p=a, w=(.25, .4, 1.1)[g]))
    return fit(s, 300, 218), (300, 218), dict(seed=3)
def aim_sprung():
    I = res(errand(rg(5), 218, 300, 6, 40), .5)
    A, Q = learn(I, lambda h: sprung(h, .06, .3), 9, .6, ahead=14)
    return fit([dict(p=Q[-1], w=.25, c=BLUE), dict(p=A[-1], w=.6)], 218, 300), (218, 300), dict(seed=5)
def aim_arm():
    I = res(errand(rg(8), 300, 218, 7, 40), .5)
    f = lambda h: arm(h, (150, 330), 170, 175, d1=-16, d2=11, play1=.05, play2=.16)
    A, Q = learn(I, f, 14, .8)
    return fit([dict(p=Q[0], w=.25, c=RED), dict(p=Q[-1], w=.25, c=BLUE), dict(p=A[-1], w=.8)], 300, 218), (300, 218), dict(seed=8)
def aim_all_tries():
    I = res(box(50, 50, 120, 180), .5)
    A, Q = learn(I, lambda h: sprung(h, .05, .2), 12, .9, ahead=22)
    return fit([dict(p=a, w=.25 if i < 12 else 1.2) for i, a in enumerate(A)], 218, 300), (218, 300), dict()
def two_shoulders():
    # one form, reached from left shoulder and right shoulder, joints wearing out
    I = res(errand(rg(11), 300, 218, 9, 24), .5)
    A = arm(I, (-20, 250), 175, 180, play1=.02, play2=.08, grow=4); B = arm(I, (320, -30), 175, 180, play1=.02, play2=.08, grow=4)
    return [dict(p=A, w=.9), dict(p=B, w=.25)], (300, 218), dict(seed=11)
def ledger_reach():
    s = []; r = rg(2)
    P = []
    for i, y in enumerate(np.arange(20, 280, 9)):
        P += [(14, y), (204, y), (204, y + 4.5)] if i % 2 == 0 else [(204, y), (14, y), (14, y + 4.5)]
        if i in (7, 15, 22): P += [(60, y), (60, y - 40), (120, y - 40), (120, y), (60, y)]
    I = res(np.array(P, float), .5)
    return [dict(p=arm(I, (109, 150), 70, 72, play1=.02, play2=.06, grow=6, d2=-6), w=.35)], (218, 300), dict()
def ridge_errand():
    I = errand(rg(6), 300, 218, 14, 20)
    return draw_ridges([dict(p=I, S=22., r=2.2, lean=.01, reach=9., w=.45)]), (300, 218), dict(seed=6)
def ridge_strong():
    # a boundary hard enough that some rulings never get in
    I = [dict(p=ring(120, 105, 62, 58, 1, 1.0), w=1.1)] + [dict(p=np.array([[150 + 150*np.cos(a), 105 + 110*np.sin(a)], [150 - 150*np.cos(a), 109 - 110*np.sin(a)]]), S=60., r=2., reach=18., lean=.004, w=.3) for a in np.linspace(.2, 3.0, 13)]
    return draw_ridges(I), (300, 218), dict(S=60)
def heavy_document():
    s = []; r = rg(4); y = 22
    f = [(0, 0), (0, 9), (6, 9), (6, 0), (11, 0), (11, 9)]
    for j in range(11):
        P = [(18, y)]; x = 18
        while x < 270: 
            P += [(x + a, y + b) for a, b in f]; x += 17
        s.append(dict(p=heavy(np.array(P, float), m=6 + 3.5 * j, late=3 + 2 * j, tol=1.2, still=.8), w=.35)); y += 16.5
    return s, (300, 218), dict()
if __name__ == "__main__":
    for f in (aim_generations, aim_sprung, aim_arm, aim_all_tries, two_shoulders, ledger_reach, ridge_errand, ridge_strong, heavy_document): G(f)
