"""Fill: shared pieces. An act is an open polyline from (0,0) to (1,0), repeated along rows."""
import sys, traceback; sys.path.insert(0, "tools/matter")
import numpy as np
from numba import njit
from ink import save, sheet, INK
from tool_core import res, heavy, sprung, slack, arm, learn, clean
BLUE, RED, OLIVE, ORANGE = "#205EA6", "#AF3029", "#66800B", "#BC5215"
T = "fill"; A = np.array; rg = np.random.default_rng

def go(f, name=None, seed=None):
    n = name or f.__name__
    try:
        s, size, par = f(); s = [d if isinstance(d, dict) else dict(p=d) for d in s]; s = [{**d, "p": clean(d["p"], .03)} for d in s if len(d["p"]) > 1]
        save(T, n, s, size=size, seed=par.get("seed", seed), params=par)
        print(n, len(s), round(sum(np.hypot(*np.diff(d["p"], axis=0).T).sum() for d in s) / 1000, 1), "m")
    except FileExistsError: print("exists", n)
    except Exception: print("FAIL", n); traceback.print_exc()

ACTS = dict(
    key=A([[0, 0], [0, -1], [.55, -1], [.55, 0], [1, 0]]),
    step=A([[0, 0], [.15, -1], [.5, -1], [.3, -.45], [.75, -.45], [.75, 0], [1, 0]]),
    crook=A([[0, 0], [.1, -.9], [.6, -1.05], [.7, -.5], [.2, -.4], [.35, .3], [.8, .25], [1, 0]]),
    chair=A([[0, 0], [.05, -1.2], [.2, -1.2], [.2, -.5], [.75, -.5], [.75, .2], [.6, .2], [.6, -.2], [1, 0]]),
    latch=A([[0, 0], [.5, 0], [.5, -.8], [.1, -.8], [.1, -.35], [.85, -.35], [.85, -1.1], [1, -1.1], [1, 0]]))

@njit(cache=True)
def heavyf(P, M, L, Z, dt=.25, still=.4, c=.05, nmax=400000, give=400):
    """heavy() with mass M, lateness L and tolerance Z given per target."""
    K = 200; H = np.zeros((K, 4)); p = P[0].copy(); u = np.zeros(2); out = np.empty((nmax, 2)); n = 0; i = 1
    for j in range(K): H[j, :2] = p
    since = 0
    while i < len(P) and n < nmax:
        m = M[i]; late = min(K - 2, int(L[i]))
        s = H[(n - late) % K]; e = P[i] - s[:2]; l = np.sqrt((e**2).sum()) + 1e-9; a = 1. / m
        g = e / l * min(np.sqrt(2 * a * l) * .9, 6.) - s[2:]; G = np.sqrt((g**2).sum()) + 1e-9
        u += dt * (g / G * a * min(1., G * 4) - c * u / m); p = p + dt * u
        H[(n + 1) % K, :2] = p; H[(n + 1) % K, 2:] = u; out[n] = p; n += 1; since += 1
        q = P[i] - p
        if (np.sqrt((q**2).sum()) < Z[i] and np.sqrt((u**2).sum()) < still) or since > give: i += 1; since = 0
    return out[:n].copy()

def nz(seed, n=5, k=3.):
    """A smooth nameless field over the unit square, about -1..1."""
    r = rg(seed); K = r.normal(0, k, (n, 2)); f = r.uniform(0, 6.3, n)
    return lambda x, y: sum(np.sin(a * x + b * y + c) for (a, b), c in zip(K, f)) / n * 1.6

def look(*names, cell=1000):
    from PIL import Image
    from ink import ROOT
    ims = [Image.open(ROOT / T / "all" / f"{n}.jpg") for n in names]
    for i in ims: i.thumbnail((cell, cell))
    W = sum(i.width for i in ims) + 20 * len(ims); im = Image.new("RGB", (W, max(i.height for i in ims)), "#888"); x = 0
    for i in ims: im.paste(i, (x, 0)); x += i.width + 20
    im.save("/private/tmp/claude-501/s/217450134826/scratchpad/look.jpg", quality=88)

def even(p, n):
    p = np.asarray(p, float); s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))] + np.arange(len(p)) * 1e-9; u = np.linspace(0, s[-1], n)
    return np.c_[np.interp(u, s, p[:, 0]), np.interp(u, s, p[:, 1])]

def pin(p, n):
    t = np.linspace(0, 1, n)[:, None]; return p - t * (p[-1] - [1, 0]) - (1 - t) * p[0]

def kin(act0, nx, ny, w=.16, z=.3, left=.5, gain=.8, cap=1.4, n=90, tool=None):
    """Grid of marks. Each averages what came out at its left with what the hand had to do above. act0(i,j) -> the act it was meant to be."""
    Q, E = {}, {}
    for j in range(ny):
        for i in range(nx):
            a0 = act0(i, j); ww, zz = (w(i, j), z) if callable(w) else (w, z)
            f = tool or (lambda p: sprung(np.ascontiguousarray(p), ww, zz))
            I = left * Q.get((j, i - 1), a0) + (1 - left) * E.get((j - 1, i), a0)
            e = I + gain * (I - f(I)); q = pin(f(e), n); e = pin(e, n)
            c = cap(i, j) if callable(cap) else cap; m = max(1, abs(e - a0).max() / c); E[j, i] = a0 + (e - a0) / m; Q[j, i] = q
    return Q, E

def rake(p, off, lag=.02, a0=0., tilt=.9):
    d = np.gradient(p, axis=0); a = a0; th = np.zeros(len(p))
    for i, b in enumerate(np.arctan2(d[:, 1], d[:, 0])): a += lag * np.sin(b - a); th[i] = a + tilt
    return [p + np.c_[np.cos(th), np.sin(th)] * o for o in off]

def sdbox(x, y, cx, cy, w, h, a=0.):
    X = (x - cx) * np.cos(a) + (y - cy) * np.sin(a); Y = -(x - cx) * np.sin(a) + (y - cy) * np.cos(a)
    dx, dy = abs(X) - w, abs(Y) - h; return np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0)

def cut(p, inside):
    """Pieces of p where inside(x,y) holds."""
    p = res(p, .4); m = inside(p[:, 0], p[:, 1]); k = np.flatnonzero(np.diff(m.astype(int))) + 1
    return [q for q, a in zip(np.split(p, k), np.split(m, k)) if a[0] and len(q) > 3]
