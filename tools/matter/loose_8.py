from loose_ops import *
import sys
from shapely.geometry import Polygon
unit = lambda z, m: nsteps(fit([z], (0, 0, 200, 200))[0], m)
n = 14000; S = unit(rs(one("tool", "p2-ridge_errand"), .1), n); part = sys.argv[1] if __name__ == "__main__" else ""
def machine(who="Cristel", a=7000, b=8200, pen="LeftHand", paper="RightLeg", w=1600, ax=(0, 1), donor=S):
    q = borrow(unit(clip3(who, a, b, pen, paper)[:, list(ax)], n), donor, w); return rs(fit([rs(thin(q), .35)], (0, 0, 210, 210))[0], .3)
def parts(s, split, seed, gap=1.3):
    P = uncross(s, gap, rng=np.random.default_rng(seed), split=split); return [thin(p) for p in P if len(p) > 3]
if part == "a":
    s = machine(); P = parts(s, 1., 1); print(len(P)); out("h01-machine-in-parts", P, Q, .4)
    c = np.array([105, 105]); o = []
    for p in P: m = p.mean(0) - c; o.append(p + m * 1.1)
    out("h02-exploded", o, Q, .35)
    # pulled apart along one axis only, smallest parts furthest
    A = np.array([abs(Polygon(p).area) if len(p) > 3 else 0 for p in P]); r = np.argsort(np.argsort(-A)); out("h03-pulled-out-sideways", [p + [26 * i, -9 * i] for p, i in zip(P, r)], W, .35)
if part == "b":
    s = machine("Marija", 5000, 6500, "Head", "RightFoot", 1600, (1, 2)); out("h04-second-machine-uncrossed", [thin(x) for x in uncross(s, 1.4)], Q, .4)
    P = parts(s, 1., 2); o = [p + (p.mean(0) - 105) * [.0, 1.6] for p in P]; out("h05-second-machine-lifted-apart", o, V, .35)
    g = one("tool", "r1-seed01"); T = unit(g, n); s = machine("Cristel", 7000, 8200, w=2400, donor=T); out("h06-body-uncrossed", [thin(x) for x in uncross(s, 1.4)], Q, .4); P = parts(s, 1., 3); out("h07-body-in-parts", [p + (p.mean(0) - 105) * .8 for p in P], Q, .4)
if part == "c":
    # the catalogue, every device made of one line that never crosses itself
    js = [("Head", "RightHand"), ("LeftHand", "RightFoot"), ("RightHand", "Hips"), ("LeftFoot", "Head"), ("RightFoot", "LeftFoot"), ("Hips", "LeftHand")]; o = []; k = 0
    for who, a in (("Marija", 5000), ("Amber", 8000), ("Anna", 6000), ("Cristel", 7000)):
        for i, (p, q) in enumerate(js):
            m = 7000; x = unit(clip3(who, a, a + 700, p, q)[:, [0, 1]] * [1, -1], m); y = borrow(x, unit(S, m), 1300); y = rs(fit([rs(thin(y), .4)], (0, 0, 60, 60))[0], .12)
            o += [z + [(k % 6) * 72 + 0, (k // 6) * 70] for z in uncross(y, .55)]; k += 1
    out("h08-uncrossed-catalogue", [thin(z) for z in o], (420, 280), .28)
