"""Turn 1: many unlike lines on one wrong paper."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from shapely import LineString
from ink import save
from wild_core import *
from wild_b import rim, wob, hand, lay
BLUE, RED, OCH, GRN = "#205EA6", "#AF3029", "#AD8301", "#66800B"

def clean(o, tol=.03, minlen=.6):
    out = []
    for s in o:
        l = LineString(s["p"])
        if l.length < minlen: continue
        out.append({**s, "p": np.array(l.simplify(tol).coords)})
    return out

def prog(r, L, ds=.4, moods=None, wild=1.):
    """a line's own idea of itself: unlike behaviours one after another"""
    k = []; n = int(L / ds)
    while len(k) < n:
        m = r.choice(moods or ["sweep", "straight", "corner", "coil", "tremor", "step", "sway"]); sg = r.choice([-1, 1])
        q = int(r.uniform(30, 140) / ds)
        if m == "sweep": k += list(sg * np.linspace(.002, r.uniform(.02, .06), q))
        elif m == "straight": k += [0.] * int(q * 1.3)
        elif m == "corner": k += [sg * r.uniform(1.2, 2.6) / ds] + [sg * -.004] * int(q * .7)
        elif m == "coil": k += list(np.full(int(r.uniform(2, 6) * 2 * np.pi / .28 / ds), sg * .28) + .02)
        elif m == "tremor":
            x = np.arange(q) * ds; k += list(.5 * np.sin(x * r.uniform(.7, 1.3)) * np.sin(x * .31 + 1) + .3 * r.normal(size=q))
        elif m == "step": 
            a = np.zeros(q); j = int(r.uniform(5, 14) / ds); a[::j] = np.pi / 2 / ds * np.resize([1, -1, -1, 1], len(a[::j])); k += list(a)
        else: k += list(.05 * np.sin(np.arange(q) * ds / r.uniform(5, 14)))
    return np.array(k[:n])

def ribbon(paper, start, h, k, offs, w, S, ds=.4, **kw):
    """parallel lines with one mind; each still meets the cuts alone"""
    st = turtle(k, ds, h); p = np.r_[[start], np.array(start) + np.cumsum(st, 0)]
    # round corners just enough for offsets to hold
    t = np.gradient(p, axis=0); t /= np.hypot(*t.T)[:, None] + 1e-9; nrm = np.c_[-t[:, 1], t[:, 0]]
    o = []
    for d in offs:
        q = p + nrm * d; o += run(paper, q[0], np.diff(q, axis=0), S, w=w, **kw)
    return o

def cut(r, P, c, L, th, c2, L2, th2, mirror=False, rough=.1):
    u = np.array([[0, 0], [1, 0.]]); sh = ap(sim(u, seg(*c, L, th)), wob(r, 1, 50, rough))
    P.glue(sh, sim(sh[[0, -1]], seg(*c2, L2, th2), mirror)); return sh

def grid(P, S, box, xs, ys, tilt, w, c, **k):
    x0, y0, x1, y1 = box; o = []; ct = np.array([(x0 + x1) / 2, (y0 + y1) / 2]); R = np.array([[np.cos(tilt), -np.sin(tilt)], [np.sin(tilt), np.cos(tilt)]])
    def ln(a, b):
        a, b = ((np.array(v) - ct) @ R.T + ct for v in (a, b)); n = int(np.hypot(*(b - a)) / .7); return run(P, a, np.tile((b - a) / n, (n, 1)), S, w=w, c=c, **k)
    for y in ys: o += ln((x0, y0 + y * (y1 - y0)), (x1, y0 + y * (y1 - y0)))
    for x in xs: o += ln((x0 + x * (x1 - x0), y0), (x0 + x * (x1 - x0), y1))
    return o

if __name__ == "__main__":
    # 1 a ruled document on wrong paper, one heavy line through it
    S = (218, 300); r = np.random.default_rng(21); P = Paper()
    cut(r, P, (95, 95), 105, 1.2, (160, 215), 62, 2.5); cut(r, P, (60, 200), 90, -.3, (165, 60), 50, 1.9, True)
    rim(P, [[10, 14], [206, 8], [210, 288], [16, 292]])
    ys = np.r_[0, np.cumsum(r.choice([1, 1, 1, 1, 2, 4], 24))]; xs = np.r_[0, np.cumsum(r.choice([1, 3, 5], 6))]
    o = grid(P, S, (28, 40, 192, 262), xs / xs[-1], ys / ys[-1], -.03, .35, BLUE)
    o += run(P, (40, 260), turtle(prog(r, 900, moods=["sweep", "straight", "sway", "corner"]), .4, -1.1), S, w=1.9, maxjump=40)
    save("wild", "c01-document", clean(o), S, 21)

    # 2 a ribbon of six unevenly spaced lines that can be parted by a cut
    S = (300, 218); r = np.random.default_rng(22); P = Paper()
    cut(r, P, (110, 80), 60, 1.4, (215, 150), 95, .3); cut(r, P, (200, 60), 50, .6, (70, 165), 80, 2.2, True)
    rim(P, [[9, 14], [290, 7], [293, 207], [15, 211]])
    k = prog(r, 1500, moods=["sweep", "straight", "sway"])
    o = ribbon(P, (22, 60), .1, k, [0, 1.6, 3.2, 8, 9.6, 16], .5, S, maxjump=60)
    save("wild", "c02-ribbon", clean(o), S, 22)

    # 3 three unlike lines, one paper, plus one that does not know about it
    r = np.random.default_rng(23); P = Paper()
    cut(r, P, (90, 100), 120, 1.45, (225, 95), 48, 1.9); cut(r, P, (170, 170), 90, .1, (150, 40), 60, 3.3, True)
    rim(P, [[8, 10], [291, 16], [285, 209], [13, 204]])
    o = run(P, (30, 50), turtle(prog(r, 1100, moods=["sweep", "corner", "sway"]), .4, .4), S, w=2.4, maxjump=60)
    o += run(P, (30, 170), turtle(prog(r, 1600, moods=["coil", "straight", "tremor", "step"]), .4, -.2), S, w=.5, c=BLUE, maxjump=90)
    o += lay(Paper(), hand([(14, 120), (90, 112), (170, 124), (288, 109)]), .9, S, c=RED)
    save("wild", "c03-three-and-one", clean(o), S, 23)

    # 4 mirrors: nothing is broken; one contiguous line turns over at walls nobody drew
    r = np.random.default_rng(24); P = Paper()
    for a, b in (((60, 20), (105, 120)), ((210, 80), (170, 200)), ((120, 60), (240, 45)), ((30, 160), (110, 185))):
        a, b = np.array(a, float), np.array(b, float); u = (b - a) / np.hypot(*(b - a)); L = 2 * np.outer(u, u) - np.eye(2); M = np.c_[L, a - L @ a]; P.glue(np.array([a, b]), M)
    rim(P, [[8, 10], [291, 16], [285, 209], [13, 204]])
    save("wild", "c04-walls", clean(run(P, (150, 130), turtle(prog(r, 3200, moods=["sweep", "straight", "sway", "tremor"]), .4, 2), S, w=1., maxjump=900)), S, 24)

    # 5 faults: many small slips, straight rules only
    S = (218, 300); r = np.random.default_rng(25); P = Paper()
    for i in range(9):
        c = r.uniform([30, 40], [190, 260]); th = r.normal(1.57, .5); L = r.uniform(50, 160)
        cut(r, P, c, L, th, c + r.normal(0, 7, 2), L * r.uniform(.8, 1.25), th + r.normal(0, .12), rough=.05)
    o = []
    y = 24
    while y < 280: o += run(P, (14, y), straight(190, r.normal(0, .004), .5), S, w=.45); y += r.choice([3, 3, 5, 9, 14])
    save("wild", "c05-faults", clean(o), S, 25)
