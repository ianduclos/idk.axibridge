"""Second probes. Cuts that have a shape; the sheet's own edge turns a line over to the
back; attracting papers; and drawings I placed by hand, with and without the wrong paper."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from scipy.interpolate import CubicSpline
from ink import save
from wild_core import *
S = (300, 218)

def rim(P, q):
    """go over the edge: the line carries on, seen through the sheet, handedness turned"""
    q = np.asarray(q, float)
    for a, b in zip(q, np.roll(q, -1, 0)):
        u = (b - a) / np.hypot(*(b - a)); L = 2 * np.outer(u, u) - np.eye(2)
        P.glue(np.array([a, b]), np.c_[L, a - L @ a])

def wob(r, L, n=60, rough=.12):
    """a cut with a torn shape, unit: length L along x"""
    x = np.linspace(0, 1, n); y = sum(rough / j ** 1.1 * r.normal() * np.sin(np.pi * j * x + r.uniform(0, 6)) for j in range(1, 14))
    y -= y[0] + (y[-1] - y[0]) * x
    return np.c_[x, y] * L

def hand(pts, ds=.5, closed=False):
    """my own points; a point given with a third value 1 is a corner"""
    out = []; run_ = [pts[0][:2]]
    def flush(q):
        q = np.array(q, float)
        t = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T) ** .5)]
        f = CubicSpline(t, q) if len(q) > 2 else (lambda u: np.c_[np.interp(u, t, q[:, 0]), np.interp(u, t, q[:, 1])])
        u = np.linspace(0, t[-1], 60 * len(q)); p = f(u); s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        v = np.linspace(0, s[-1], max(2, int(s[-1] / ds))); return np.c_[np.interp(v, s, p[:, 0]), np.interp(v, s, p[:, 1])]
    for a in pts[1:]:
        run_.append(a[:2])
        if len(a) > 2: out.append(flush(run_)); run_ = [a[:2]]
    if len(run_) > 1: out.append(flush(run_))
    p = np.concatenate([out[0]] + [o[1:] for o in out[1:]]); return p

def lay(paper, p, w, size=S, **k): return run(paper, p[0], np.diff(p, axis=0), size, w=w, **k)

if __name__ == "__main__":
    # 1 a comb meets a torn cut whose partner is small and turned
    r = np.random.default_rng(11); P = Paper()
    sh = ap(sim(np.array([[0, 0], [1, 0.]]), np.array([[120, 15], [150, 205.]])), wob(r, 1, 80, .16))
    P.glue(sh, sim(sh[[0, -1]], np.array([[262, 150], [205, 92.]])))
    rim(P, [[6, 8], [293, 5], [290, 212], [9, 209]])
    o = []
    for y in np.linspace(24, 196, 19): o += run(P, (12, y), straight(620, .03), S, w=.45)
    save("wild", "b01-torn-cut", o, S, 11)

    # 2 one heavy gesture over the edge of an odd sheet, through cuts of unequal size
    for sd, n in ((12, 4), (13, 6)):
        r = np.random.default_rng(sd); P = Paper()
        for _ in range(n):
            a = r.uniform([40, 30], [260, 190]); th = r.uniform(0, 6.28); L = r.uniform(50, 110)
            sh = ap(sim(np.array([[0, 0], [1, 0.]]), seg(*a, L, th)), wob(r, 1, 40, .1))
            b = seg(*r.uniform([40, 30], [260, 190]), L / r.uniform(1.6, 3.6), r.uniform(0, 6.28))
            P.glue(sh, sim(sh[[0, -1]], b, r.random() < .4))
        rim(P, [[12, 20], [285, 8], [291, 206], [25, 198]])
        s = np.arange(9000) * .4; k = .035 * np.sin(s / 31) + .03 * np.sin(s / 9.7) + .006
        k += np.where((s % 170) < .4, 2.4 / .4, 0)
        save("wild", f"b0{sd-10}-over-the-edge", run(P, (150, 100), turtle(k, .4, .3), S, w=1.6, maxjump=300), S, sd)

    # 4 attracting paper: straight lines only, on a sheet that keeps folding their course into a few tracks
    r = np.random.default_rng(14); P = Paper()
    for _ in range(3):
        a = seg(*r.uniform([60, 50], [240, 170]), r.uniform(70, 130), r.uniform(0, 3.14))
        b = seg(*r.uniform([60, 50], [240, 170]), r.uniform(70, 130), r.uniform(0, 6.28)); P.glue(a, sim(a, b))
    rim(P, [[10, 10], [288, 16], [280, 207], [18, 200]])
    o = []
    for a in np.linspace(0, .5, 5): o += run(P, (40, 60), straight(2600, a), S, w=.45, smin=.05, smax=8)
    save("wild", "b04-attracting", o, S, 14)

    # 5 by hand. No program decided any of this.
    H = [
     (2.2, [(38,176),(44,120),(63,71),(98,49),(131,66),(128,101),(101,118,1),(214,111),(243,96),(251,63),(230,44),(207,58),(209,90),(222,141),(219,186)]),
     (.5, [(18,60),(52,57),(96,61,1),(97,82,1),(118,83,1),(119,61,1),(171,58),(205,59)]),
     (.5, [(205,64),(170,63.5),(124,66,1),(123,88,1),(92,87,1),(92,66,1),(54,62),(18,66)]),
     (.9, [(140,192),(143,170),(151,149),(148,131),(156,122),(168,127),(166,143),(158,158),(163,176),(180,190),(204,196),(236,193),(268,199)]),
     (.35, [(219,186),(224,189),(228,183),(233,190),(238,182),(243,191),(249,180),(254,192),(261,178),(266,194),(275,176)]),
     (.35, [(101,118),(96,124),(104,129),(95,135),(105,141),(96,146),(103,152),(98,158),(99,205)]),
     (.5, [(251,63),(262,40),(281,22)]),
     (.5, [(30,196,1),(98,205,1),(136,199)]),
    ]
    raw = [{"p": hand(q), "w": w} for w, q in H]
    save("wild", "b05-by-hand", raw, S, None)
    # 6 the same hand, laid on a wrong paper
    P = Paper()
    a = np.array([[112, 30], [106, 74], [115, 128], [104, 160.]]); P.glue(a, sim(a[[0, -1]], np.array([[196, 176], [262, 120.]])))
    a = np.array([[190, 40], [186, 122.]]); P.glue(a, sim(a, np.array([[62, 150], [34, 104.]]), True))
    o = []
    for w, q in H: o += lay(P, hand(q), w)
    save("wild", "b06-by-hand-wrong-paper", o, S, None)
