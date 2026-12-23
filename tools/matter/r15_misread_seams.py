"""r15 misread, probe b: seam carving (Avidan and Shamir) done to strokes instead of pixels.

    s = Sheet(strokes, box)              strokes + a raster of what matters (energy); box = the part of the sheet it covers
    a = s.seam(w)                        the cheapest path from top to bottom, w mm wide (dynamic programming; it may lean `lean` mm per mm)
    s.remove(a, w)                       takes that band out: strokes are cut at its edges, the rest closes up. Returns the band's own strokes
    s.insert(a, w, bridge=True)          opens the sheet along the path; bridge: lines go straight across, else they stop
Bent from the original: a seam is a band with its own width and a smooth edge, so that no line gets pixel stairs.
A seam that runs from left to right: work on turned(strokes).
"""
import os
for k in ("OMP_NUM_THREADS", "NUMBA_NUM_THREADS"): os.environ.setdefault(k, "2")
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, numba as nb
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
import r14_lib as L
A = np.array; T = "r15-misread"; K = "#100F0F"; rg = np.random.default_rng
def look(n, S, **k): return L.look(n, S, thread=T, **k)
def save(n, S, why, **k): return L.save(n, S, why, thread=T, **k)
def load(name): d = json.loads((L.OUT / f"{name}.json").read_text()); return [dict(p=A(s["p"], float), w=s["w"], c=s["c"]) for s in d["strokes"]]
def turned(S): return [{**s, "p": s["p"][:, ::-1]} for s in S]
def shift(S, dx=0, dy=0): return [{**s, "p": s["p"] + [dx, dy]} for s in S]
def dense(p, d=.6):
    "points at most d apart, all old points kept"
    v = np.hypot(*np.diff(p, axis=0).T); n = np.maximum(1, np.ceil(v / d).astype(int))
    if (n == 1).all(): return p
    i = np.repeat(np.arange(len(n)), n); t = np.concatenate([np.arange(k) / k for k in n]); return np.vstack([p[i] + t[:, None] * (p[i + 1] - p[i]), p[-1:]])

@nb.njit(cache=True)
def _dp(C, r):
    h, w = C.shape; M = C.copy(); B = np.zeros((h, w), np.int32)
    for y in range(1, h):
        for x in range(w):
            b = 1e18; k = x
            for j in range(max(0, x - r), min(w, x + r + 1)):
                v = M[y - 1, j] + 1e-4 * abs(j - x)
                if v < b: b = v; k = j
            M[y, x] += b; B[y, x] = k
    x = int(np.argmin(M[-1])); s = np.empty(h, np.int32)
    for y in range(h - 1, -1, -1): s[y] = x; x = B[y, x]
    return s, M[-1].min()

class Sheet:
    def __init__(s, S, box, energy=None, blur=2.5, h=1.):
        "energy: None = how much the ink changes from place to place (as for photos); or a function (X, Y) -> price"
        s.S = [{**q, "p": dense(q["p"])} for q in S]; s.x0, s.y0, bw, bh = box; s.h = h; s.ny, s.nx = int(bh / h), int(bw / h); s.y = s.y0 + (np.arange(s.ny) + .5) * h
        if energy is None: s.E = s.change(blur)
        else: X, Y = np.meshgrid(s.x0 + (np.arange(s.nx) + .5) * h, s.y); s.E = energy(X, Y).astype(float)
        s.paths = []
    def ink(s):
        D = np.zeros((s.ny, s.nx))
        for q in s.S:
            i = ((q["p"] - [s.x0, s.y0]) / s.h).astype(int); m = (i >= 0).all(1) & (i[:, 0] < s.nx) & (i[:, 1] < s.ny); l = np.r_[np.hypot(*np.diff(q["p"], axis=0).T), 0]; np.add.at(D, (i[m, 1], i[m, 0]), l[m] * q["w"])
        return D / s.h ** 2
    def change(s, blur): D = gaussian_filter(s.ink(), blur); return np.hypot(*np.gradient(D)) + .02 * D
    def seam(s, w, lean=1, smooth=5., stay=1):
        k = max(1, int(round(w / s.h))); c = np.cumsum(np.c_[np.zeros(s.ny), s.E], axis=1); C = c[:, k:] - c[:, :-k]; C[:, :stay] += 1e6; C[:, C.shape[1] - stay:] += 1e6
        a, s.price = _dp(C, lean); a = gaussian_filter1d(s.x0 + a * s.h, smooth / s.h, mode="nearest"); return a
    def _cut(s, a, w):
        out = [[], [], []]; f = lambda y: np.interp(y, s.y, a)
        for q in s.S:
            p = q["p"]; u = p[:, 0] - f(p[:, 1])
            if u.max() < 0: out[0].append((q, p)); continue
            if u.min() > w: out[2].append((q, p)); continue
            cuts = []                                # exact crossings with both edges
            for e in ((0., w) if w > 0 else (0.,)):
                d = u - e; i = np.flatnonzero((d[:-1] < 0) != (d[1:] < 0)); cuts += [(j + d[j] / (d[j] - d[j + 1]), e) for j in i]
            cuts.sort(); t = [0.] + [c[0] for c in cuts] + [len(p) - 1.]
            for a0, a1 in zip(t[:-1], t[1:]):
                if a1 - a0 < 1e-6: continue
                g = lambda x: A([np.interp(x, np.arange(len(p)), p[:, 0]), np.interp(x, np.arange(len(p)), p[:, 1])]).T
                i = np.arange(int(np.floor(a0)) + 1, int(np.ceil(a1))); r = np.vstack([g([a0]), p[i], g([a1])]); m = np.interp((a0 + a1) / 2, np.arange(len(p)), u); out[0 if m < 0 else 2 if m > w else 1].append((q, r))
        return [[{**q, "p": r} for q, r in o] for o in out]
    def _grid(s, a, w):
        "energy after the band is gone (w > 0) or opened (w < 0)"
        X = s.x0 + (np.arange(s.nx if w > 0 else s.nx + int(round(-w / s.h))) + .5) * s.h; o = []
        for e, b in zip(s.E, a): o.append(np.interp(np.where(X < b, X, np.maximum(X + w, b)), s.x0 + (np.arange(s.nx) + .5) * s.h, e))
        E = A(o); return E[:, :s.nx - int(round(w / s.h))] if w > 0 else E
    def remove(s, a, w):
        l, m, r = s._cut(a, w); s.S = l + [{**q, "p": q["p"] - [w, 0]} for q in r]; s.E = s._grid(a, w); s.nx = s.E.shape[1]; s.paths.append(a); return m
    def insert(s, a, w, bridge=True):
        f = lambda y: np.interp(y, s.y, a); o = []
        for q in s.S:
            p = q["p"]; d = p[:, 0] - f(p[:, 1]); i = np.flatnonzero((d[:-1] < 0) != (d[1:] < 0)); run = [p[:1] + ([w, 0] if d[0] >= 0 else [0, 0])]; j0 = 1
            for j in i:
                t = d[j] / (d[j] - d[j + 1]); c = p[j] + t * (p[j + 1] - p[j]); on = A([w, 0.]) if d[j] >= 0 else A([0., 0.]); run += [p[j0:j + 1] + on, [c + on]]
                if not bridge: o.append({**q, "p": np.vstack(run)}); run = []
                run += [[c + [w, 0] - on]]; j0 = j + 1
            run += [p[j0:] + ([w, 0] if d[-1] >= 0 else [0, 0])]; o.append({**q, "p": np.vstack(run)})
        s.S = o; s.E = s._grid(a, -w); s.nx = s.E.shape[1]
def tidy(S, tol=.012, least=.3):
    import shapely
    o = []
    for q in S:
        if np.hypot(*np.diff(q["p"], axis=0).T).sum() < least: continue
        o.append({**q, "p": shapely.get_coordinates(shapely.simplify(shapely.linestrings(q["p"]), tol))})
    return o
def extent(S): P = np.vstack([q["p"] for q in S]); return P.min(0), P.max(0)
def collapse(s, a, w):
    "takes the band out without lifting the pen: what lay inside it is drawn along the closed seam"
    f = lambda y: np.interp(y, s.y, a)
    s.S = [{**q, "p": np.c_[q["p"][:, 0] - np.clip(q["p"][:, 0] - f(q["p"][:, 1]), 0, w), q["p"][:, 1]]} for q in s.S]; s.E = s._grid(a, w); s.nx = s.E.shape[1]; s.paths.append(a)
