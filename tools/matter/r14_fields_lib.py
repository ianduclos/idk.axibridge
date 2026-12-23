"""R14 FIELDS: rows of lines in a few pens of one width each. What varies is never the width, only where a pen is down.

    F = Field(angle, pitch, bend)       rows of lines on the A2 sheet: F.p (rows, samples, 2), F.s mm along, F.j row number
    F.lay(colour, w, move, on)          one pen: moved sideways by `move` mm, down where on > 0 (a smooth function, so ends are exact)
    F.clock(phase, duty)                breaks: ink around every whole number of `phase`, `duty` of a beat long.
                                        duty 0 nothing, .1 dots, .5 dashes, 1 a whole line, 1.5 a line with dark dashes (dashes overlap), 2 a line laid twice
Hidden drawings (`haze`, `weather`, `chimera`, ...) come from between_f as plain functions of the place on the sheet.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, numba as nb, shapely
from between_f import haze, weather, chimera, melt, hand, old, fit, norm, tubes, Grid, Wire, ease, HANDS, POOL
import r14_lib as L
A = np.array; T = "r14-fields"

@nb.njit(cache=True)
def _runs(g, k):
    "Start and end (row, fractional sample) of every stretch with g > 0; a change of k also ends a stretch."
    out = []
    for j in range(g.shape[0]):
        a = -1.
        for i in range(g.shape[1]):
            on = g[j, i] > 0
            if on and a < 0: a = 0. if i == 0 or g[j, i - 1] > 0 else i - g[j, i] / (g[j, i] - g[j, i - 1])
            elif on and k[j, i] != k[j, i - 1]: out.append((j, a, i - .5)); a = i - .5
            elif not on and a >= 0: out.append((j, a, i - 1 + g[j, i - 1] / (g[j, i - 1] - g[j, i]))); a = -1.
        if a >= 0: out.append((j, a, g.shape[1] - 1.))
    return out

def frame(m=22, size=L.A2):
    "Distance inside a plain border of m mm (one number, or left, top, right, bottom)."
    a, b, c, d = (m,) * 4 if np.isscalar(m) else m
    return lambda q: np.minimum(np.minimum(q[..., 0] - a, size[0] - c - q[..., 0]), np.minimum(q[..., 1] - b, size[1] - d - q[..., 1]))

class Field:
    def __init__(s, angle=0., pitch=1.5, bend=None, size=L.A2, step=.3, edge=None, reach=None):
        W, H = size; R = reach or np.hypot(W, H) / 2 + 30; s.size, s.pitch, s.step, s.edge = size, pitch, step, edge or frame(22, size)
        u = A([np.cos(angle), np.sin(angle)]); n = A([-u[1], u[0]]); t = np.arange(-R, R, step); j = np.arange(-int(R / pitch), int(R / pitch) + 1)
        s.p = A([W / 2, H / 2]) + t[None, :, None] * u + (j * pitch)[:, None, None] * n; s.s, s.j = np.broadcast_to(t, s.p.shape[:2]), np.broadcast_to(j[:, None], s.p.shape[:2])
        m = s.edge(s.p).max(1) > -40; s.p, s.s, s.j = s.p[m], s.s[m], s.j[m]; c = s.edge(s.p).max(0) > -40; s.p, s.s, s.j = s.p[:, c], s.s[:, c], s.j[:, c]
        s.n = np.broadcast_to(n, s.p.shape)
        if bend is not None: s.p = s.p + bend(s.p.reshape(-1, 2)).reshape(s.p.shape); s.set_n()
    def set_n(s): t = np.gradient(s.p, axis=1); t /= np.maximum(1e-9, np.linalg.norm(t, axis=2))[..., None]; s.n = np.stack([-t[..., 1], t[..., 0]], 2)
    def at(s, f, p=None): p = s.p if p is None else p; return f(p.reshape(-1, 2)).reshape(p.shape[:2])
    def moved(s, move): return s.p if move is None else move if np.ndim(move) == 3 else s.p + s.n * np.broadcast_to(A(move, float), s.p.shape[:2])[..., None]
    def clock(s, phase, duty, most=4):
        "List of (g, k) for lay(): `most` interleaved families, so that dashes longer than a beat overlap the next one."
        phase = np.broadcast_to(phase, s.p.shape[:2]); out = []
        for r in range(most):
            k = np.round((phase - r) / most) * most + r; g = np.broadcast_to(duty, phase.shape) / 2 - np.abs(phase - k)
            if (g > 0).any(): out.append((g, k))
        return out
    def lay(s, c, w, move=None, on=None, least=.0, tol=.012):
        p = s.moved(move); e = s.edge(p) - w / 2; z = np.zeros(e.shape); out = []
        for g, k in (on if isinstance(on, list) else [(z + 1 if on is None else on, z)]):
            for j, a, b in _runs(np.minimum(g, e).astype(float), k.astype(float)):
                i = np.arange(int(a) + 1, int(np.ceil(b))); q = p[j]; x = np.r_[a, i, b]; f = np.floor(x).astype(int).clip(0, len(q) - 2); q = q[f] + (x - f)[:, None] * (q[f + 1] - q[f])
                if np.hypot(*np.diff(q, axis=0).T).sum() < least: continue
                out.append(dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(q), tol)) if len(q) > 3 else q, w=w, c=c))
        return out

def show(name, S, size=L.A2, boxes=()):
    "Whole sheet and close-ups. A close-up only gets the strokes near it (its printed numbers mean nothing)."
    L.look(name, S, T, size)
    for i, b in enumerate(boxes):
        near = [s for s in S if (s["p"].max(0) > [b[0] - 4, b[1] - 4]).all() and (s["p"].min(0) < [b[0] + b[2] + 4, b[1] + b[3] + 4]).all()]
        if near: L.paint(near, size, 14, b).save(L.OUT / T / "work" / f"{name}-{i}.jpg", quality=88)
def keep(name, S, why, size=L.A2): L.save(name, S, why, T, size)
