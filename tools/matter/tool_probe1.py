import sys; sys.path.insert(0, "tools/matter")
from tool_core import *
from ink import save
import traceback
T = "tool"
def go(f):
    try:
        s, size, par = f(); print(f.__name__, [len(x["p"] if isinstance(x, dict) else x) for x in s][:12]); save(T, "p1-" + f.__name__, s, size=size, seed=1, params=par)
    except FileExistsError: print("skip", f.__name__)
    except Exception: traceback.print_exc()

def ridge_ledger():
    # rule a ledger over a big closed ring and a box; each ruling must be straight
    I = [ring(120, 110, 70, 60, -1, 1.02), box(150, 40, 110, 95)] + [np.array([[20, y], [280, y + 3]]) if i % 2 == 0 else np.array([[280, y], [20, y - 2]]) for i, y in enumerate(np.linspace(35, 190, 11))]
    return draw_ridges(I, S=9.), (300, 218), dict(S=9)

def ridge_repeat():
    # the same awkward closed figure, meant to be the same each time, always in the same place
    f = np.array([[60, 50], [220, 40], [225, 100], [130, 105], [135, 170], [250, 165], [60, 190], [60, 50]], float)
    return draw_ridges([f + [i * 1.1, i * .8] for i in range(9)], S=7.), (300, 218), dict(S=7)

def ridge_inward():
    # one line: a square spiral wants to get to the centre through what it has already drawn, then out again
    P = []; 
    for i in range(9):
        a = 95 - i * 9; P += [[110 - a, 110 - a], [110 + a, 110 - a], [110 + a, 110 + a], [110 - a + 9, 110 + a]]
    P += [[110, 110], [215, 20], [10, 200], [110, 5], [110, 215]]
    return draw_ridges([np.array(P, float)], S=9.), (220, 220), dict(S=9)

def wheel_boxes():
    s = []
    for j, R in enumerate((3, 7, 13, 22)):
        s.append(wheel(box(30 + 65 * j, 60, 40, 90, turns=2), R=float(R)))
    return s, (300, 218), dict(R=[3, 7, 13, 22])

def wheel_plan():
    r = np.random.default_rng(1); P = [[30, 30]]
    for i in range(46):
        a = P[-1]; g = [30, 62, 75, 120, 160, 172, 230, 270]; h = [25, 40, 90, 101, 150, 190]
        P.append([r.choice(g), a[1]] if i % 2 else [a[0], r.choice(h)])
    P = [p for i, p in enumerate(P) if i == 0 or p != P[i-1]]
    return [wheel(np.array(P, float), R=9.)], (300, 218), dict(R=9)

def heavy_rows():
    s = []
    for j in range(7):
        P = np.array([[20 + 20 * i, 25 + 28 * j + (9 if i % 2 else 0)] for i in range(14)], float)
        s.append(heavy(P, m=8. + 14 * j, late=4 + 5 * j))
    return s, (300, 218), dict()

def heavy_figure():
    P = np.array([[60, 40], [60, 260], [160, 260], [160, 40], [60, 40], [160, 260], [60, 260], [160, 40]], float)
    return [dict(p=heavy(P, m=m, late=l), w=w) for m, l, w in ((10, 5, .25), (60, 30, .5), (200, 45, 1.3))], (218, 300), dict()

def slack_learn():
    # iterative correction: next attempt's aim = last aim + what was missed
    I = res(np.array([[50, 40], [240, 40], [240, 175], [140, 175], [140, 95], [50, 95], [50, 40]], float), .5)
    aim = I.copy(); s = []
    for k in range(9):
        q = slack(aim, 22.); s.append(dict(p=q, w=.3)); aim = aim + .7 * (I - q)
    s.append(dict(p=aim, w=.9))
    return s, (300, 218), dict(L=22)

def slack_chain():
    I = res(box(40, 30, 200, 150, turns=1.5), .5); s = [dict(p=I, w=.25)]; q = I
    for L in (9, 14, 22, 34, 52): q = slack(q, float(L)); s.append(dict(p=q, w=.25 + L / 40))
    return s, (300, 218), dict()

def arms_disagree():
    I = np.vstack([res(box(60 + 18*i, 45 + 9*i, 120 - 8*i, 120 - 18*i), .5) for i in range(6)])
    A = arm(I, (-10, 230), 170, 160, d1=-14, d2=9, play1=.03, play2=.12)
    B = arm(I, (310, 230), 170, 160, d1=6, d2=-18, play1=.05, play2=.09, elbow=-1)
    return [dict(p=A, w=.25, c=BLUE), dict(p=B, w=.25, c=RED), dict(p=(A + B) / 2, w=.8)], (300, 218), dict()

def arm_reach():
    I = np.vstack([res(np.array([[15, y], [285, y], [285, y + 7], [15, y + 7]], float), .5) for y in range(15, 205, 14)])
    return [arm(I, (150, 250), 95, 105, play1=.02, play2=.1, grow=5)], (300, 218), dict()

def pantograph():
    # tiny original, big copy, joint play; then the copy is copied small again
    r = np.random.default_rng(4); o = [[30, 30]]
    for i in range(26): o.append([30 + r.integers(0, 5) * 8, o[-1][1]] if i % 2 else [o[-1][0], 25 + r.integers(0, 5) * 8])
    o = res(np.array(o, float), .1)
    def lash(p, w):
        q = p.copy()
        for c in range(2):
            s = p[0, c]
            for i in range(len(p)):
                a = p[i, c]; s = min(max(s, a - w), a + w); q[i, c] = s
        return q
    big = lash(o - [30, 30], .9) @ np.array([[4.6, .5], [-.3, 4.2]]) + [100, 40]
    sm = lash(big - [100, 40], 9) * .2 + [40, 160]
    return [dict(p=o, w=.25), dict(p=big, w=1.), dict(p=sm, w=.25)], (300, 218), dict()

if __name__ == "__main__":
    for f in (ridge_ledger, ridge_repeat, ridge_inward, wheel_boxes, wheel_plan, heavy_rows, heavy_figure, slack_learn, slack_chain, arms_disagree, arm_reach, pantograph): go(f)
