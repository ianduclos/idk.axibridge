"""Doors, as a process: sheet(seed) makes a whole sheet. Nothing is scored or rejected
except a door that crosses itself."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from shapely import LineString
from ink import save
from wild_core import *
from wild_b import rim, wob, hand, lay
from wild_c import clean, prog, grid, BLUE, RED, OCH, GRN
from wild_d import place

def door(r, size, rough=0):
    """one long line with unlike parts and a corner or two; size = longest extent"""
    for _ in range(400):
        k = []; h = r.uniform(0, 6.28)
        for j in range(r.integers(3, 6)):
            q = int(r.uniform(25, 90)); m = r.choice(["arc", "arc", "tight", "line", "sway"]); sg = r.choice([-1, 1])
            if m == "arc": k += list(np.full(q, sg * r.uniform(.008, .03)))
            elif m == "tight": k += list(sg * np.linspace(.01, r.uniform(.05, .1), q // 2))
            elif m == "line": k += [0.] * q
            else: k += list(.05 * np.sin(np.arange(q) / r.uniform(6, 14)))
            if r.random() < .4: k[-1] += r.choice([-1, 1]) * r.uniform(1.2, 2.4)
        p = np.cumsum(turtle(k, 1., h), 0); s = size / max(np.ptp(p, 0)); p = p * s
        if rough:
            t = np.gradient(p, axis=0); t /= np.hypot(*t.T)[:, None] + 1e-9
            a = np.convolve(np.cumsum(r.normal(size=len(p))), [.5, .5], "same"); a -= np.linspace(a[0], a[-1], len(p))
            env = np.clip(np.sin(np.linspace(0, r.uniform(5, 9), len(p)) + r.uniform(0, 6)), 0, 1)
            p = p + np.c_[-t[:, 1], t[:, 0]] * (a * env * rough)[:, None]
        l = LineString(p)
        if l.is_simple and min(np.ptp(p, 0)) > .25 * size: return p
    return p

def ribbon(paper, start, h, k, offs, w, S, ds=.4, c=None, **kw):
    """offs: numbers, or functions of length for strands that wander between the others"""
    p = np.r_[[start], np.array(start) + np.cumsum(turtle(k, ds, h), 0)]
    t = np.gradient(p, axis=0); t /= np.hypot(*t.T)[:, None] + 1e-9; n = np.c_[-t[:, 1], t[:, 0]]; s = np.arange(len(p)) * ds
    o = []
    for i, d in enumerate(offs):
        q = p + n * (d(s) if callable(d) else np.full(len(s), float(d)))[:, None]
        o += run(paper, q[0], np.diff(q, axis=0), S, w=w[i % len(w)] if isinstance(w, (list, tuple)) else w, c=c, **kw)
    return o

def strands(r):
    a = [0.]
    for _ in range(r.integers(1, 6)): a.append(a[-1] + r.choice([1.4, 1.8, 1.8, 5, 9, 14]))
    if r.random() < .4:
        A, f = a[-1], r.uniform(4, 11); a.append(lambda s: A * (.5 + .5 * np.sin(s / f)))
    return a

def sheet(seed):
    r = np.random.default_rng(seed)
    S = [(300, 218), (218, 300), (260, 260), (300, 150)][r.choice(4, p=[.4, .3, .2, .1])]; W, H = S; m = min(S)
    P = Paper(); o = []; heavy = r.uniform(1.6, 3.4)
    for i in range(r.choice([2, 2, 3])):
        A = door(r, m * r.uniform(.5, .95), r.choice([0, 0, .35])); c = (A.min(0) + A.max(0)) / 2
        A = A - c + [W * r.uniform(.25, .75), H * r.uniform(.3, .7)]
        sc = np.exp(r.uniform(np.log(.25), np.log(.75)))
        M = place(A, (W * r.uniform(.15, .85), H * r.uniform(.15, .85)), sc, r.uniform(0, 6.28), r.random() < .5)
        B = P.glue(A, M); w = heavy * r.choice([1, 1, .5]); hid = r.choice(3, p=[.45, .4, .15])
        if hid != 2: o.append({"p": A, "w": w})
        if hid != 1: o.append({"p": B, "w": max(w * sc, .3)})
    j = lambda: r.uniform(5, 14)
    rim(P, [[j(), j()], [W - j(), j()], [W - j(), H - j()], [j(), H - j()]])
    for i in range(r.choice([1, 2])):
        e = r.integers(4); t = r.uniform(.25, .75)
        st, h = [((16, H * t), 0), ((W * t, 16), 1.57), ((W - 16, H * t), 3.14), ((W * t, H - 16), 4.71)][e]
        mood = [["sweep", "sway", "straight"], ["sweep", "straight", "corner"], ["sway", "tremor", "straight"]][r.integers(3)]
        o += ribbon(P, st, h + r.normal(0, .3), prog(r, r.uniform(700, 1900), moods=mood), strands(r) if i == 0 else [0, r.choice([1.5, 4])][: r.integers(1, 3)],
                    r.uniform(.4, .7) if i == 0 else r.uniform(.6, 1.2), S, c=None if i == 0 else BLUE, maxjump=int(r.integers(20, 60)))
    return clean(o), S

if __name__ == "__main__":
    for s in range(41, 49):
        o, S = sheet(s); save("wild", f"e{s}-doors", o, S, s)
