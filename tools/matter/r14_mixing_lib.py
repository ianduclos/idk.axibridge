"""Round 14, mixing: transparent inks on top of each other. Ink arithmetic, charts, and simple carriers."""
from r14_lib import *
import scipy.ndimage as nd
from itertools import combinations
T = "r14-mixing"; W, H = A2; WORK = OUT / T / "work"
A = np.array
def stack(*inks, paper=RP.PAPER):
    "The colour that a stack leaves. inks: hex or (hex, passes). Same sum as real_pen.picture."
    D = np.zeros(3)
    for k in inks:
        c, n = k if isinstance(k, tuple) else (k, 1); D += RP.tired(n) * -np.log(np.maximum(RP.rgb(c), .02))
    return np.exp(-D) * RP.rgb(paper)
hexa = lambda v: "#%02X%02X%02X" % tuple(int(round(x * 255)) for x in v)
def keep(name, S, why, size=A2, boxes=(), **kw):
    "save, and close-ups of the same strokes in work/."
    f = save(name, S, why, T, size, kw)
    for i, b in enumerate(boxes): look(f"{name}-close{i}", S, T, size, b)
    return f
# ---- carriers. A shape is a signed field on a GR mm grid (mm inside, minus outside).
import numba as nb, re
from shapely.geometry import LineString
GR = .5
F = {(h[0] if h != "magenta" else "m") + t: c.upper() for h, t, c in re.findall(r"--flexoki-(red|orange|yellow|green|cyan|blue|purple|magenta)-(\d+):\s*(#[0-9A-Fa-f]{6})", (ROOT / "axibridge/static/css/flexoki.css").read_text())}
def mesh(size=A2): return np.meshgrid(np.arange(0, size[0] + GR, GR), np.arange(0, size[1] + GR, GR))
def sdf(mask, soft=1.): return nd.gaussian_filter((nd.distance_transform_edt(mask) - nd.distance_transform_edt(~mask)) * GR, soft)
def at(f, q): return nd.map_coordinates(f, [np.asarray(q)[:, 1] / GR, np.asarray(q)[:, 0] / GR], order=1, mode="nearest")
def field(size=A2, scale=90., seed=0):
    "Smooth noise, mean 0, spread 1, on the grid."
    r = np.random.default_rng(seed); X, Y = mesh(size); k = r.normal(size=(24, 2)) / scale * 1.6; ph = r.uniform(0, 7, 24); f = sum(np.cos(X * a + Y * b + p) for (a, b), p in zip(k, ph)); return ((f - f.mean()) / f.std()).astype(np.float32)
@nb.njit(cache=True)
def _wind(X, Y, p):
    o = np.zeros(X.shape, np.int32)
    for v in range(X.shape[0]):
        y = Y[v, 0]
        for i in range(len(p) - 1):
            y0, y1 = p[i, 1], p[i + 1, 1]
            if (y0 <= y) == (y1 <= y): continue
            x = p[i, 0] + (y - y0) / (y1 - y0) * (p[i + 1, 0] - p[i, 0]); s = 1 if y1 > y0 else -1
            for u in range(X.shape[1]):
                if X[v, u] < x: o[v, u] += s
                else: break
    return o
def winding(p, size=A2): X, Y = mesh(size); q = np.vstack([p, p[:1]]); return _wind(X, Y, q.astype(float))
def smooth(p, closed=True, d=.4, tight=0.):
    "A curve through points, sampled every d mm."
    from scipy.interpolate import CubicSpline
    p = A(p, float); p = np.vstack([p, p[:1]]) if closed else p; t = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T) ** .5)]
    c = CubicSpline(t, p, bc_type="periodic" if closed else "natural"); q = c(np.linspace(0, t[-1], 8000)); L = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; u = np.linspace(0, L[-1], int(L[-1] / d) + 1); return np.c_[np.interp(u, L, q[:, 0]), np.interp(u, L, q[:, 1])]
def rows(pitch, angle=0., bend=None, size=A2, d=.5, phase=0.):
    "Parallel lines over the whole sheet, `bend(q)` moves them (mm, sideways)."
    c = A(size) / 2; R = np.hypot(*size) / 2 + 30; a = np.radians(angle); u, v = A([np.cos(a), np.sin(a)]), A([-np.sin(a), np.cos(a)]); x = np.arange(-R, R, d); o = []
    for k in np.arange(-R, R, pitch):
        q = c + x[:, None] * u + (k + phase) * v; o.append(q + bend(q)[:, None] * v if bend else q)
    return o
def thin(p, tol=.015): return A(LineString(p).simplify(tol).coords)
def cut(lines, f, short=.6, edge=9., size=A2):
    "The parts of the lines where f(q) > 0, cut between samples. Also keeps `edge` mm off the paper's edge."
    o = []
    for q in lines:
        g = np.minimum(f(q) if f else 1e3, np.minimum(np.minimum(q[:, 0], size[0] - q[:, 0]), np.minimum(q[:, 1], size[1] - q[:, 1])) - edge); on = np.flatnonzero(np.diff(np.r_[0, (g > 0).astype(int), 0])); 
        for a, b in zip(on[::2], on[1::2]):
            z = q[a:b]
            if a > 0: t = g[a] / (g[a] - g[a - 1]); z = np.vstack([q[a] + t * (q[a - 1] - q[a]), z])
            if b < len(q): t = g[b - 1] / (g[b - 1] - g[b]); z = np.vstack([z, q[b - 1] + t * (q[b] - q[b - 1])])
            if len(z) > 1 and np.hypot(*np.diff(z, axis=0).T).sum() > short: o.append(z)
    return o
def pen(lines, c, w): return [dict(p=thin(q), w=w, c=F.get(c, c)) for q in lines if len(q) > 1]
def fill(shape, c, w, angle=0., pitch=None, bend=None, size=A2, inset=None, phase=0.):
    "One pass of one pen over a shape. pitch default: lines just touch."
    i = w / 2 if inset is None else inset; return pen(cut(rows(pitch or w * 1.04 + .06, angle, bend, size, phase=phase), lambda q: at(shape, q) - i, size=size), c, w)
def nib(p, angle, n, gap):
    "A comb of n pens, `gap` mm apart along `angle`, that never turns: crossing its own direction it leaves lines, along it they close up and stack."
    a = np.radians(angle); v = A([np.cos(a), np.sin(a)]); return [p + (k - (n - 1) / 2) * gap * v for k in range(n)]
@nb.njit(cache=True)
def _spare(cnt, own, xy, r, i, cap, on, k):
    Hh, Ww = cnt.shape
    for j in range(len(xy)):
        x, y = xy[j]; m = 0.; lo0 = max(0, int(y - r)); lo1 = min(Hh - 1, int(y + r)); a0 = max(0, int(x - r)); a1 = min(Ww - 1, int(x + r)); n = 0; bad = 0
        for v in range(lo0, lo1 + 1):
            for u in range(a0, a1 + 1):
                if (u + .5 - x) ** 2 + (v + .5 - y) ** 2 <= r * r:
                    n += 1; bad += cnt[v, u] - (own[v, u] == i) >= cap
        on[j] = n == 0 or bad <= k * n
        if on[j]:
            for v in range(lo0, lo1 + 1):
                for u in range(a0, a1 + 1):
                    if (u + .5 - x) ** 2 + (v + .5 - y) ** 2 <= r * r and own[v, u] != i: own[v, u] = i; cnt[v, u] += 1
def spare(S, cap=4, size=A2, k=.35, short=3., order=None, per_ink=None):
    "Lay the strokes light to dark; a pen lifts where more than share k of its tip would land on paper that already has `cap` passes. per_ink: also a cap for each colour alone."
    S = order or sorted(S, key=lambda s: -RP.rgb(s["c"]).sum()); z = 4; cnt = np.zeros((int(size[1] * z), int(size[0] * z)), np.int32); own = np.full(cnt.shape, -1, np.int32); o = []; mine = {}
    for i, s in enumerate(S):
        p = s["p"]; L = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; t = np.linspace(0, L[-1], int(L[-1] / .4) + 2); q = np.c_[np.interp(t, L, p[:, 0]), np.interp(t, L, p[:, 1])]; on = np.zeros(len(q), np.bool_)
        if per_ink:
            m, w = mine.setdefault(s["c"], (np.zeros_like(cnt), np.full(cnt.shape, -1, np.int32))); _spare(m, w, q * z, s["w"] * .52 * z, i, per_ink, on, k); on0 = on.copy(); runs = np.flatnonzero(np.diff(np.r_[0, on0.astype(int), 0]))
        else: runs = [0, len(q)]
        for a, b in zip(runs[::2], runs[1::2]):
            q2 = q[a:b]; on = np.zeros(len(q2), np.bool_)
            if len(q2) < 2: continue
            _spare(cnt, own, q2 * z, s["w"] * .52 * z, i, cap, on, k); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); o += [dict(s, p=thin(q2[x:y])) for x, y in zip(e[::2], e[1::2]) if (y - x) * .4 > short]
    return o
