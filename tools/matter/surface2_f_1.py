"""surface2, Fable as maker: the eye's six bare probes. One decision each.

    .local/gesture/.venv/bin/python tools/matter/surface2_f_1.py p1 p2 ...
"""
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi
from scipy.interpolate import LinearNDInterpolator
from scipy.ndimage import gaussian_filter1d as gf

sys.path.insert(0, str(Path(__file__).parent))
import ink
from surface2_hand import resample, split, carry

W, H = 300, 218
T = "surface2"
rg = np.random.default_rng


# ------------------------------------------------------------------ the pen: something at stake
def pen(p, hard=None, lo=.16, hi=.62, step=.3):
    """One line -> strokes with a width per stretch. The pen is slow, so heavy, where the line turns tightly
    (the two-thirds law of a real hand) and where the job is hard (hard: 0..1 per point); fast and thin on the straights."""
    p = resample(p, step)
    if len(p) < 4:
        return [dict(p=p, w=lo)]
    t = np.gradient(p, axis=0); a = np.unwrap(np.arctan2(t[:, 1], t[:, 0])); k = np.abs(np.gradient(a)) / step
    slow = 1 - 1 / (1 + (gf(k, 3) * 2.2) ** .66)
    if hard is not None:
        h = np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(hard)), hard); slow = np.clip(slow + h, 0, 1)
    slow = gf(slow, 4); w = lo + (hi - lo) * slow; q = np.round((w - lo) / (hi - lo) * 7).astype(int); out = []; a0 = 0
    for i in range(1, len(p) + 1):
        if i == len(p) or q[i] != q[a0]:
            if i - a0 >= 1: out.append(dict(p=p[a0:min(i + 1, len(p))], w=float(lo + q[a0] / 7 * (hi - lo))))
            a0 = i
    return out


def smooth_noise(r, shape, sig):
    n = ndi.gaussian_filter(r.normal(size=shape), sig); return (n - n.min()) / (n.max() - n.min())


def at(img, p, cell):
    return ndi.map_coordinates(img, [p[:, 1] / cell, p[:, 0] / cell], order=1, mode="nearest")


# ------------------------------------------------------------------ acts
def act(kind="e", n=48):
    """One repeated act in a unit cell, entered at the left of the baseline and left at the right, so rows join."""
    u = np.linspace(0, 1, n)
    if kind == "e":      # a cursive loop
        x = u - .34 * np.sin(2 * np.pi * u); y = -.5 * (1 - np.cos(2 * np.pi * u))
    elif kind == "m":    # an arch
        x = u; y = -np.abs(np.sin(np.pi * u)) ** .6
    elif kind == "v":    # a tick: down fast, back up slow
        x = u + .15 * np.sin(np.pi * u); y = -np.where(u < .3, u / .3, (1 - u) / .7) ** 1.3
    else:                # a hook that doubles back
        x = u + .28 * np.sin(4 * np.pi * u) * (1 - u); y = -.9 * np.sin(np.pi * u) ** 2 * (1 + .25 * np.sin(6 * np.pi * u))
    return np.c_[x, y]


def row(a, x0, x1, y, w, h, amp=None):
    """A row of the act from x0 to x1 on baseline y: one unbroken line. amp: optional function x -> height factor."""
    k = max(1, int(round((x1 - x0) / w))); w = (x1 - x0) / k
    p = np.vstack([np.c_[x0 + (i + a[:, 0]) * w, a[:, 1] * h] for i in range(k)])
    if amp is not None: p[:, 1] *= amp(p[:, 0])
    p[:, 1] += y; return p


# ------------------------------------------------------------------ 1. written before it moved
def p1(seed=1, pins=5, slack=.8, kind="e", gravity=.004, rows=34, view=.0):
    """Rows of one act are written on a flat sheet. Then the sheet is hung from a few points brought closer together, and sags.
    Only the acts are drawn. Where the sheet folds over itself both writings show."""
    from surface2_settle import Cloth
    r = rg(seed); a, b = 1.5, 1.0
    c = Cloth([np.array([[0, 0], [a, 0], [a, b], [0, b]], float)], .034, r).close()
    c.X = np.c_[c.uv, r.normal(size=len(c.uv)) * .004]
    top = np.flatnonzero(c.uv[:, 1] > b - .02); xs = np.sort(r.uniform(.05, a - .05, pins)); p = [int(top[np.argmin(np.abs(c.uv[top, 0] - x))]) for x in xs]
    c.X[p, 0] = a / 2 + (c.X[p, 0] - a / 2) * slack; c.X[p, 2] += r.normal(size=len(p)) * .05
    c.settle(5000, bend=.25, seam=0, g=(0, -gravity, 0), pin=p, damp=.985)
    f = LinearNDInterpolator(c.uv, c.X[c.w] if hasattr(c, "w") else c.X)
    out = []; m = .03
    for y in np.linspace(m, b - m, rows):
        q = row(act(kind), m, a - m, y, (a - 2 * m) / 52, (b - 2 * m) / rows * .8); q = resample(q, .004); X = f(q)
        ok = np.isfinite(X).all(1); X = X[ok]
        if len(X) > 4: out.append(np.c_[X[:, 0] + view * X[:, 2], -X[:, 1]])
    P = np.vstack(out); lo, hi = P.min(0), P.max(0); k = min((W - 24) / (hi[0] - lo[0]), (H - 24) / (hi[1] - lo[1])); cen = (lo + hi) / 2
    return [s for q in out for s in pen((q - cen) * k + [W / 2, H / 2])]


# ------------------------------------------------------------------ 2. the act tires
def misread(p, k=.5, c=.55, lean=.0):
    """A copy made by a hand with weight: it chases the model, overshoots the corners, and is fitted back into the cell."""
    n = len(p); q = np.empty_like(p); x = p[0].copy(); v = (p[1] - p[0]).copy()
    for i in range(n):
        v = v * (1 - c) + k * (p[i] - x); x = x + v; q[i] = x
    q[:, 0] += lean * (q[:, 1] - q[:, 1].mean())
    # it must still start and end on the baseline, one cell apart, or the row would not join
    u = np.linspace(0, 1, n)[:, None]; q = q - (q[0] * (1 - u) + (q[-1] - [1, 0]) * u)
    d = q[:, 0] - u[:, 0]; q[:, 0] = u[:, 0] + d * min(1., .75 / max(np.ptp(d), 1e-6))     # it may not leave its cell (first try did: f-p2)
    s = np.ptp(p[:, 1]) / max(np.ptp(q[:, 1]), 1e-6); q[:, 1] *= min(s, 1.25); return q


def p2(seed=1, nx=30, ny=22, kind="e", k=.5, c=.5, lean=.015):
    """One act, repeated from edge to edge. Each is copied from the one before it and from the one above, never from the first."""
    m = 12; w = (W - 2 * m) / nx; h = (H - 2 * m) / ny; G = {}; out = []
    for j in range(ny):
        line = []
        for i in range(nx):
            if i == 0 and j == 0: a = act(kind, 64)
            elif j == 0: a = misread(G[i - 1, 0], k, c, lean)
            elif i == 0: a = misread(G[0, j - 1], k, c, lean)
            else: a = misread((G[i - 1, j] + G[i, j - 1]) / 2, k, c, lean)
            G[i, j] = a; line.append(np.c_[m + (i + a[:, 0]) * w, m + (j + .85) * h + a[:, 1] * h * .8])
        out += pen(np.vstack(line))
    return out


# ------------------------------------------------------------------ 3. late and early
def uneven_rows(r, rows=30, kind="e", m=10):
    """A surface whose line is never regular: every act a little wider or taller than the last, by a slow field."""
    amp = smooth_noise(r, (H // 4 + 2, W // 4 + 2), 6); out = []; a = act(kind, 40); h = (H - 2 * m) / rows
    for j in range(rows):
        y = m + (j + .9) * h; x = m; line = []
        while x < W - m:
            f = at(amp, np.array([[x, y]]), 4.)[0]; w = h * (.55 + 1.3 * f)
            line.append(np.c_[x + a[:, 0] * w, y + a[:, 1] * h * (.55 + .5 * at(amp, np.array([[x + 40, y]]), 4.)[0])]); x += w
        out.append(resample(np.vstack(line), .25))
    return out


def p3(seed=1, rows=30, kind="e", late=.035):
    """The same surface twice. The second pen is towed by the first on a string: nearly everywhere the string is stiff and the
    two lines are one. In one unmarked place it is slack, and the second arrives late and cuts the corners."""
    r = rg(seed); S = uneven_rows(r, rows, kind); c = np.array([r.uniform(.3, .7) * W, r.uniform(.35, .65) * H]); R = r.uniform(34, 50)
    lump = smooth_noise(r, (H // 4 + 2, W // 4 + 2), 5); out = []
    for p in S:
        d = np.hypot(*(p - c).T) + 30 * (at(lump, p, 4.) - .5); g = np.clip((R - d) / 22 + .5, 0, 1); g = g * g * (3 - 2 * g)
        k = 1. * (late / 1.) ** g; q = np.empty_like(p); x = p[0].copy()
        for i in range(len(p)):
            x = x + k[i] * (p[i] - x); q[i] = x
        out += pen(p)
        # where the second lies on the first it adds nothing; it is drawn only where it has come away
        away = np.hypot(*(q - p).T) > .12; e = np.r_[False, away, False]
        for a0, b0 in zip(np.flatnonzero(~e[:-1] & e[1:]), np.flatnonzero(e[:-1] & ~e[1:])):
            if b0 - a0 > 3: out += pen(q[max(0, a0 - 2):b0 + 2])
    return out


# ------------------------------------------------------------------ 4. something stood here
def p4(seed=1, rows=40, things=3, memory=.86, kind="m"):
    """Rows of acts step round things. Each thing is taken away part of the way down; the rows below keep stepping round the
    place, a little less each time. Nothing marks the things."""
    r = rg(seed); m = 10; h = (H - 2 * m) / rows; a = act(kind, 30); X = np.linspace(m, W - m, 1200); out = []
    Th = [(r.uniform(.15, .85) * W, r.uniform(.12, .6) * H, r.uniform(16, 34), r.uniform(.2, 1.1)) for _ in range(things)]  # x, y, radius, share of its height it stays for
    gaps = [None] * things
    for j in range(rows):
        y = m + (j + .9) * h; rho = np.ones(len(X))
        for i, (cx, cy, R, stay) in enumerate(Th):
            gone = y > cy - R + 2 * R * stay
            if not gone and abs(y - cy) < R: gaps[i] = [cx, np.sqrt(R * R - (y - cy) ** 2)]
            elif gaps[i] is not None:
                gaps[i][1] *= memory; gaps[i][0] += (W / 2 - cx) * .004
                if gaps[i][1] < .6: gaps[i] = None
            if gaps[i] is not None:
                gx, gw = gaps[i]; d = np.abs(X - gx) - gw; rho *= np.clip(d / 1.5, 0, 1); rho += (d > 0) * 1.6 * (gw / 20) * np.exp(-np.clip(d, 0, None) / (6 + gw * .5))
        s = np.r_[0, np.cumsum((rho[1:] + rho[:-1]) / 2)]; s = s / s[-1]                    # material coordinate 0..1 along the row
        k = int(round((W - 2 * m) / (h * 1.05))); u = (np.arange(k)[:, None] + a[:, 0][None]).ravel() / k
        x = np.interp(u, s + np.arange(len(s)) * 1e-9, X); yy = y + np.tile(a[:, 1], k) * h * .82
        dx = np.gradient(x); wide = np.repeat(np.add.reduceat(dx, np.arange(0, len(x), len(a))), len(a))   # a squeezed act is a hard one
        hard = np.clip(1 - wide / (h * 1.05), 0, 1) * .8
        # the row lifts off the paper where it jumps the place
        jump = np.gradient(x) > 1.2; e = np.r_[False, ~jump, False]; P = np.c_[x, yy]
        for a0, b0 in zip(np.flatnonzero(~e[:-1] & e[1:]), np.flatnonzero(e[:-1] & ~e[1:])):
            if b0 - a0 > 3: out += pen(P[a0:b0], hard[a0:b0])
    return out


# ------------------------------------------------------------------ 5. one line, one breath
def p5(seed=1, rows=26, kind="e", miss=.3):
    """The whole surface in one stroke. It hurries, and passes over places without writing them; at the end of the sheet it
    goes back for each, by the shortest way, and the going back is drawn too."""
    r = rg(seed); m = 12; h = (H - 2 * m) / rows; w = h * 1.1; nx = int((W - 2 * m) / w); a = act(kind, 36)
    att = smooth_noise(r, (rows, nx), 2.2); cut = np.quantile(att, miss); missed = att < cut
    cell = lambda i, j: np.c_[m + (i + a[:, 0]) * w, m + (j + .9) * h + a[:, 1] * h * .8]
    back = lambda i, j: np.c_[m + (i + 1 - a[:, 0]) * w, m + (j + .9) * h + a[:, 1] * h * .8]
    P, hard = [], []; runs = []
    for j in range(rows):
        order = range(nx) if j % 2 == 0 else range(nx - 1, -1, -1); run = None
        for i in order:
            if missed[j, i]:
                if run is None: run = [j, i, i]
                run[2] = i
            else:
                if run is not None: runs.append(run); run = None
                q = cell(i, j) if j % 2 == 0 else back(i, j); P.append(q); hard.append(np.zeros(len(q)))
        if run is not None: runs.append(run)
    pos = P[-1][-1]
    while runs:                                    # back for what was missed, nearest first
        d = [min(np.hypot(*(np.array([m + (i0 + .5) * w, m + (j + .5) * h]) - pos)), np.hypot(*(np.array([m + (i1 + .5) * w, m + (j + .5) * h]) - pos))) for j, i0, i1 in runs]
        j, i0, i1 = runs.pop(int(np.argmin(d))); ends = sorted([i0, i1]); c0 = np.array([m + ends[0] * w, m + (j + .9) * h])
        fwd = np.hypot(*(c0 - pos)) < np.hypot(*(c0 + [(ends[1] - ends[0] + 1) * w, 0] - pos))
        idx = range(ends[0], ends[1] + 1) if fwd else range(ends[1], ends[0] - 1, -1)
        for i in idx:
            q = cell(i, j) if fwd else back(i, j); P.append(q); hard.append(np.full(len(q), .55))   # written with care this time
        pos = P[-1][-1]
    return pen(np.vstack(P), np.concatenate(hard))


# ------------------------------------------------------------------ 6. perfectly regular, and afraid
def p6(seed=1, nx=34, ny=26, way="clench"):
    """Every mark identical, every gap identical. clench: each mark is small in its cell, gone over four times, and pulled back
    before its end. flinch: each mark leans away from the next one and stops short of the baseline it started from."""
    m = 14; w = (W - 2 * m) / nx; h = (H - 2 * m) / ny; r = rg(seed); u = np.linspace(0, 1, 40)
    if way == "clench":
        one = np.c_[.5 + .13 * (u - .5), -.18 - .42 * u]                               # a short upright stroke
        tr = .012 * np.sin(u * 38) * (u > .5)                                           # the same tremor in all of them, worst at the top
        g = np.vstack([np.c_[one[:, 0] + tr + .012 * k, one[:, 1]][::(1 if k % 2 == 0 else -1)] for k in range(4)])
        g = np.vstack([g, np.c_[one[-1, 0] - .1 * u[:10], one[-1, 1] + .22 * u[:10]]])  # and it is snatched away
        hard = np.r_[np.full(160, .8), np.zeros(10)]
    else:
        g = np.c_[.2 + .5 * u - .22 * u ** 3, -.62 * np.sin(np.pi * u ** .7) ** 1.5 - .1 * u]
        hard = np.clip(1.2 - 2.5 * u, 0, 1)
    out = []
    for j in range(ny):
        for i in range(nx):
            out += pen(np.c_[m + (i + g[:, 0]) * w, m + (j + 1 + g[:, 1]) * h], hard, step=.12)
    return out


PROBES = dict(p1=p1, p2=p2, p3=p3, p4=p4, p5=p5, p6=p6)

if __name__ == "__main__":
    for arg in sys.argv[1:]:
        name, *kv = arg.split(","); kw = {}
        for q in kv:
            k, v = q.split("="); kw[k] = v if not v.replace(".", "").replace("-", "").isdigit() else (float(v) if "." in v else int(v))
        S = PROBES[name](**kw); n = "f-" + name + "".join(f"-{k}{v}" for k, v in kw.items())
        print(ink.save(T, n, S, (W, H), seed=kw.get("seed", 1), params=dict(probe=name, **kw)).name, len(S), flush=True)
