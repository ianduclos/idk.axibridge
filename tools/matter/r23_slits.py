"""Slits as the ground of Melting ground. Black rows over three coloured sheets of rows; a hidden body pushes every sheet its own way (melt), and the black
closes, opens to slits, or gives out altogether so that the melting colour comes to the front. One width per pen, colour only where the black leaves room.
    r23_slits.py [save] s1 s2 s3"""
import sys, time
import numpy as np
import under_gen3 as U
import r12_lib as R12
import r18_lib as L8
from r12_lib import shift
A = np.array; T23 = "r23-slits"; INK = "#17161D"
def runs(q, on, w, c, least=3):
    e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); return [dict(p=q[a:b], w=w, c=c) for a, b in zip(e[::2], e[1::2]) if b - a > least]
def smooth(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)
def sheet(size, seed, open_, inks, p=4.8, an=0., storm=9., deep=5., drift=1.2, body=None, part=3, soft=(9, 26), nibs=(.7, .5), black_melt=.35, veil=None):
    "open_(q): 0 the black is closed, 1 it is gone. inks: three colours, light to dark. part: coloured rows to one black row."
    W, H = size; k = seed * 101; w = [U.weather(k + i, W, H, b) for i, b in enumerate((45, 32, 70))]; Z = body or U.chimera(k + 7, W, H, 3, 1.); n = U.side(an); M = U.melt(Z, W, H, soft[0], 2.5, soft[1], lambda q: .55 + .5 * w[1].at(q))
    base = lambda pitch: U.bend(U.lines(W + 160, H + 160, pitch, an, m=-90, d=.8), lambda q: (storm * w[0].at(q))[:, None] * n + (storm * .4 * w[2].at(q))[:, None] * n[::-1]); S = []
    for i, c in enumerate(inks):
        sg = (1., -.6, .3)[i]
        for q in base(p / part):
            v = q + ((sg * deep * M(q)) + drift * w[(i + 1) % 3].at(q) + i * p / part / 3)[:, None] * n; o = open_(v); on = o > .10
            if veil: on &= veil(v, i)
            S += runs(v, on, nibs[1], c)
    m = int(np.ceil(p / (nibs[0] * .90)))
    for q0 in base(p):
        q = q0 + (black_melt * deep * M(q0))[:, None] * n; o = open_(q); wide = p * (1 - np.clip(o, 0, 1))
        for j in range(m):
            f = j / (m - 1) - .5; need = nibs[0] * (.35 + 1.0 * 2 * abs(f) * (m - 1) / 2 * .90); S += runs(shift(q, f * np.clip(wide - nibs[0], 0, None)), wide > need, nibs[0], INK)
    S = [s for s in S if np.isfinite(s["p"]).all()]; return L8.crop(S, (9, 9, W - 18, H - 18))
def lands(size, seed, hands, wide=(46, 40, 40), soft=70):
    "Each ink has its own country, borders fade by breaking into dashes; where two meet they mix. hands: one Gesture hand per ink, its lead."
    W, H = size; F_ = [R12.near(R12.hand(n, k, 2., (.03 * W, .05 * H, .94 * W, .9 * H)), wide[i], soft) for i, (n, k) in enumerate(hands)]; r = np.random.default_rng(seed)
    def on(v, i): L = np.r_[0, np.cumsum(np.hypot(*np.diff(v, axis=0).T))]; cell = np.floor(L / 9. + r.random()).astype(int); return F_[i](v) > r.random(cell.max() + 2)[cell] * .92 + .04
    return on
def s1():
    "One road opens the black: slits widen toward it, and along its middle the black is gone. A second body, never opened, only pushes the rows."
    z = (594., 420.); W, H = z; R = U.hand("matisse", 11, 1.5, (.08 * W, .06 * H, .84 * W, .88 * H)); hz = U.haze(R, W, H, 40, 11); w = U.weather(77, W, H, 60); return sheet(z, 3, lambda q: smooth(hz.at(q) * 1.7 - .22 + .16 * w.at(q)), ("#F2C230", "#E0402E", "#1F62B5"), an=.06, veil=lands(z, 1, (("marden", 5), ("hokusai", 7), ("river_oxbow", 3)))), z
def s2():
    "Standing: closed at one end, all colour at the other; the black gives out row by row on the way."
    z = (420., 594.); W, H = z; w = U.weather(31, W, H, 70); return sheet(z, 8, lambda q: smooth(.52 + 1.05 * ((q[:, 1] - H * .52) / H + .35 * (q[:, 0] - W / 2) / W) + .30 * w.at(q)), ("#F39AB8", "#12A08F", "#5B35A0"), an=1.25, storm=14., deep=6., veil=lands(z, 2, (("dance_thrusting", 9), ("matisse", 4), ("mime_mantis", 9)), (70, 50, 40), 90)), z
def s3(seed=100164, k=12, an=-.18, inks=("#F0CC2E", "#E5502E", "#2460B0"), hands=(("river_oxbow", 9), ("matisse", 14), ("dance_thrusting", 21)), body=None, t=None):
    "The curves of the waxed divisions as shutters: each area opens the same black by another amount, with a hard edge."
    import shapely; from r23_curves_div import grow
    z, C, st, ar = grow(seed); t = t or {0: 1., 1: .62, 2: .34, 3: .0}
    for g in C: shapely.prepare(g)
    def o(q):
        v = np.zeros(len(q)); P = shapely.points(q)
        for i, g in enumerate(C): v[shapely.contains(g, P)] = t[st[i]]
        return v
    return sheet(z, k, o, inks, an=an, storm=11., deep=5., veil=lands(z, 3, hands, (60, 46, 46), 80)), z
def s4():
    "The same on a standing division, steep rows, colder inks."
    return s3(100155, 21, 1.02, ("#F58A5B", "#1C9AA0", "#8A2C6E"), (("marden", 12), ("hokusai", 3), ("matisse", 9)))
if __name__ == "__main__":
    for n in [a for a in sys.argv[1:] if a != "save"]:
        t = time.time(); S, z = globals()[n](); L8.look(n, S, T23, z); print(n, round(time.time() - t), "s")
