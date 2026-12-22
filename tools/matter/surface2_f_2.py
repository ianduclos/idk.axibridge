"""surface2, Fable as maker, round 2: requests 7 to 11.

The sheet was not flat while it was written. It is flat now. Three things come from where it was:
  who was nearest (the act is copied from there, even if that is far away now),
  how bent the paper was (a copy made on bent paper is a misreading),
  how far off the table it was (no ground: the hand has to reach across, and crams when it lands).
Nothing of the sheet is drawn.

    .local/gesture/.venv/bin/python tools/matter/surface2_f_2.py name,key=value,... ...
"""
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi
from scipy.interpolate import LinearNDInterpolator

sys.path.insert(0, str(Path(__file__).parent))
import ink
from surface2_f_1 import act, pen, smooth_noise, at, W, H, T, rg

OVER = 8.


# ------------------------------------------------------------------ where the sheet was
class Fold:
    """One straight fold: everything beyond the line lay turned over on the rest."""
    def __init__(s, r, crease=7.):
        s.c = np.array([r.uniform(.35, .65) * W, r.uniform(.35, .65) * H]); a = r.uniform(.25, 1.3) * r.choice([-1, 1]); s.n = np.array([np.cos(a), np.sin(a)]); s.w = crease
    def d(s, P): return (np.atleast_2d(P) - s.c) @ s.n
    def pos(s, P):
        P = np.atleast_2d(P); d = s.d(P); Q = np.where(d[:, None] > 0, P - 2 * d[:, None] * s.n, P); return np.c_[Q, np.where(d > 0, 1.2, 0.)]
    def bend(s, P): return np.exp(-(s.d(P) / s.w) ** 2)
    def lift(s, P): return np.zeros(len(np.atleast_2d(P)))
    def face(s, P): return np.where(s.d(P) > 0, -1., 1.)


class Crumple:
    """The sheet as stiff cloth, its edge pushed in and a few places pinched together, then left to settle."""
    def __init__(s, r, amount=.1, pinches=4, hh=.036):
        from surface2_settle import Cloth
        a, b = 1.5, 1.5 * (H + 2 * OVER) / (W + 2 * OVER); s.k = (W + 2 * OVER) / a
        c = Cloth([np.array([[0, 0], [a, 0], [a, b], [0, b]], float)], hh, r).close(); uv = c.uv; n = len(uv)
        z = smooth_noise(r, (40, 60), 5); z = ndi.map_coordinates(z, [uv[:, 1] / b * 39, uv[:, 0] / a * 59], order=1) - .5
        X = np.c_[uv, z * .25 * (amount / .1) ** .5]; cen = np.array([a / 2, b / 2]); e = c.edge[0]; pin = list(e)
        X[e, :2] = cen + (uv[e] - cen) * (1 - amount)
        inner = np.flatnonzero((np.abs(uv[:, 0] - a / 2) < a * .42) & (np.abs(uv[:, 1] - b / 2) < b * .4))
        for _ in range(pinches):                                   # two places of the sheet brought nearly together
            i = int(r.choice(inner)); dd = np.hypot(*(uv[inner] - uv[i]).T); far = inner[(dd > .25) & (dd < .7)]
            if not len(far): continue
            j = int(r.choice(far)); m = (uv[i] + uv[j]) / 2; t = .6 + amount * 4
            X[i, :2] = uv[i] + (m - uv[i]) * min(t, .97); X[j, :2] = uv[j] + (m - uv[j]) * min(t, .97); X[i, 2] += .03; pin += [i, j]
        X2 = np.zeros((c.nv, 3)); X2[c.w] = X; c.X = X2; c.settle(3500, bend=.2, seam=0, pin=c.w[np.array(pin)], damp=.985)
        X = c.X[c.w]; i, j = c.E.T; S = np.zeros((c.nv, 3)); N = np.zeros(c.nv); np.add.at(S, i, c.X[j]); np.add.at(S, j, c.X[i]); np.add.at(N, i, 1); np.add.at(N, j, 1)
        bd = np.linalg.norm(c.X - S / np.maximum(N, 1)[:, None], axis=1)[c.w] / hh; bd[e] = 0; bd = bd / np.quantile(bd, .93)
        zz = np.abs(X[:, 2] - np.median(X[:, 2])); zz = zz / max(np.quantile(zz, .97), 1e-6)
        F = uv * s.k - OVER; s.fp = LinearNDInterpolator(F, X * s.k); s.fb = LinearNDInterpolator(F, np.clip((bd - .3) / .7, 0, 1)); s.fl = LinearNDInterpolator(F, np.clip((zz - .3) / .7, 0, 1))
    def _c(s, P): P = np.atleast_2d(P).astype(float).copy(); P[:, 0] = np.clip(P[:, 0], -OVER + .5, W + OVER - .5); P[:, 1] = np.clip(P[:, 1], -OVER + .5, H + OVER - .5); return P
    def pos(s, P): return np.nan_to_num(s.fp(s._c(P)))
    def bend(s, P): return np.nan_to_num(s.fb(s._c(P)))
    def lift(s, P): return np.nan_to_num(s.fl(s._c(P)))
    def face(s, P):
        P = s._c(P); a = s.pos(P + [1, 0]) - s.pos(P - [1, 0]); b = s.pos(P + [0, 1]) - s.pos(P - [0, 1]); return np.sign(np.cross(a, b)[:, 2] + 1e-9)


class Flat:
    def pos(s, P): P = np.atleast_2d(P); return np.c_[P, np.zeros(len(P))]
    def bend(s, P): return np.zeros(len(np.atleast_2d(P)))
    lift = bend
    def face(s, P): return np.ones(len(np.atleast_2d(P)))


# ------------------------------------------------------------------ the copy
def misread(p, s, k0=.4, c0=.5, wild=0.):
    """A copy by a hand with weight. s = 0: exact. s = 1: it chases the model and overshoots. wild lets it leave its cell."""
    if s < 1e-3: return p.copy()
    k = 1 - s * (1 - k0); c = 1 - s * (1 - c0); n = len(p); q = np.empty_like(p); x = p[0].copy(); v = (p[1] - p[0]).copy()
    for i in range(n):
        v = v * (1 - c) + k * (p[i] - x); x = x + v; q[i] = x
    u = np.linspace(0, 1, n)[:, None]; q = q - (q[0] * (1 - u) + (q[-1] - [1, 0]) * u)
    d = q[:, 0] - u[:, 0]; q[:, 0] = u[:, 0] + d * min(1., (.75 + wild * s) / max(np.ptp(d), 1e-6))
    q[:, 1] *= min(np.ptp(p[:, 1]) / max(np.ptp(q[:, 1]), 1e-6), 1.2 + wild * s); return q


def clip(strokes, m=0.):
    out = []
    for st in strokes:
        p = st["p"]; ok = (p[:, 0] >= m) & (p[:, 0] <= W - m) & (p[:, 1] >= m) & (p[:, 1] <= H - m); e = np.r_[False, ok, False]
        for a, b in zip(np.flatnonzero(~e[:-1] & e[1:]), np.flatnonzero(e[:-1] & ~e[1:])):
            if b - a > 1: out.append(dict(p=p[a:b], w=st["w"]))
    return out


def written(seed=1, where="crumple", amount=.1, rows=40, kind="e", reach=0., heal=0., wild=0., k0=.4, c0=.5, hard=1., pinches=4, look=0):
    r = rg(seed); sp = Fold(r, crease=3.5 * (H / rows)) if where == "fold" else Flat() if where == "flat" else Crumple(r, amount, pinches)
    h = (H + 2 * OVER) / rows; w = h * 1.12; habit = act(kind, 48); home = habit.copy(); C3, G, F = [], [], []; out = []; nfar = 0
    for j in range(rows):
        y = -OVER + (j + .92) * h; x = -OVER - r.uniform(0, w); line, hd = [], []; cram = 0.
        while x < W + OVER:
            c0_ = np.array([[x + w / 2, y - h / 2]]); a = float(sp.lift(c0_)[0]) * (reach > 0); st = 1 + reach * a
            if st > 1.25: ww = w * st; hf = st ** -.9; cram = min(1., cram + .5 * (st - 1))
            else: ww = w * (1 - .6 * cram); hf = 1 + .25 * cram; cram *= .55
            cen = np.array([[x + ww / 2, y - h / 2]]); p3 = sp.pos(cen)[0]; s = float(np.clip(sp.bend(cen)[0] * hard, 0, 1)); f = float(sp.face(cen)[0])
            if not G: model = habit
            else:
                A = np.array(C3[-6000:]); d = np.linalg.norm(A - p3, axis=1) * (1 + .35 * r.random(len(A))); i = int(np.argmin(d)) + max(0, len(C3) - 6000); model = G[i]
                if i < len(G) - 1.6 * (W + 2 * OVER) / w: nfar += 1
                if F[i] * f < 0: model = np.c_[1 - model[::-1, 0], model[::-1, 1]]
            q = misread(model, s, k0, c0, wild)
            if heal: q = q + heal * (habit - q); habit = habit + .04 * (q - habit)
            C3.append(p3); G.append(q); F.append(f)
            line.append(np.c_[x + q[:, 0] * ww, y + q[:, 1] * h * .8 * hf]); hd.append(np.full(len(q), min(1., .6 * cram * (st <= 1.25)))); x += ww
        out += clip(pen(np.vstack(line), np.concatenate(hd), lo=max(.1, min(.18, h * .03)), hi=max(.25, min(.7, h * .085)), step=min(.3, h * .04)))
    print("   acts", len(G), "copied from far", nfar, flush=True)
    return out


# ------------------------------------------------------------------ 11. afraid of one place
def afraid(seed=1, rows=34, kind="m", much=.5, reach=60.):
    """The same act everywhere on the same grid. Near one unmarked place each act is made smaller, quicker (lighter), and the
    pen leaves it before it is finished. The spacing never changes."""
    r = rg(seed); h = (H + 2 * OVER) / rows; w = h * 1.12; a = act(kind, 48); c = np.array([r.uniform(.25, .75) * W, r.uniform(.25, .75) * H]); out = []
    lump = smooth_noise(r, (H // 4 + 6, W // 4 + 6), 6)
    for j in range(rows):
        y = -OVER + (j + .92) * h; run = []
        for i in range(int((W + 2 * OVER) / w) + 1):
            x = -OVER + i * w; d = np.hypot(x + w / 2 - c[0], y - h / 2 - c[1]) * (1 + .6 * (at(lump, np.array([[x + OVER, y + OVER]]), 4.)[0] - .5)); f = much * np.exp(-(d / reach) ** 2)
            n = int(round(len(a) * (1 - .55 * f))); q = a[:max(n, 6)].copy(); q[:, 1] *= 1 - .5 * f; q[:, 0] = q[:, 0] * (1 - .25 * f) + .25 * f * .5
            P = np.c_[x + q[:, 0] * w, y + q[:, 1] * h * .8]
            if n < len(a) - 1 or f > .04:                      # lifted early: this act stands alone
                if run: out += pen(np.vstack(run), lo=.16, hi=max(.3, h * .08)); run = []
                out += pen(P, lo=.16 - .06 * f, hi=max(.3, h * .08) * (1 - .6 * f))
            else: run.append(P)
        if run: out += pen(np.vstack(run), lo=.16, hi=max(.3, h * .08))
    return clip(out)


PROBES = dict(written=written, afraid=afraid)

if __name__ == "__main__":
    import time
    for arg in sys.argv[1:]:
        name, *kv = arg.split(","); kw = {}; tag = None
        for q in kv:
            k, v = q.split("=")
            if k == "tag": tag = v; continue
            kw[k] = v if not v.replace(".", "").replace("-", "").isdigit() else (float(v) if "." in v else int(v))
        t0 = time.time(); S = PROBES[name](**kw)
        print(ink.save(T, "f-" + tag, S, (W, H), seed=kw.get("seed", 1), params=dict(probe=name, **kw)).name, len(S), f"{time.time() - t0:.1f}s", flush=True)
