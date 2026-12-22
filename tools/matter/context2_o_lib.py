"""context2, Opus. Carried from `exceptions`: a line is laid on a land; while it is outside, the pen stands at the
nearest point of the land and moves as that point moves. Here the land may be any region or any drawing."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from scipy.ndimage import distance_transform_edt as edt, gaussian_filter, gaussian_filter1d as gf, label, binary_fill_holes, binary_dilation, binary_erosion
from scipy.spatial import cKDTree
import context_o_lib as C
import context_f_lib as F
import ink
C.CACHE = ink.ROOT / "context2/cache-o"; F.CACHE = ink.ROOT / "context2/cache-o"      # the first half's folders are frozen
A = np.array; rg = np.random.default_rng; res = C.res; arc = C.arc; length = C.length; split = C.split


def mat(name, seed, size=(300, 218), step=.3, **k):
    """An older generator's drawing fitted on the sheet, as evenly stepped lines."""
    return [res(p, step) for p in F.mat(name, seed, size=size, **k)[0] if F.length(p) > 1]


def go(name, S, size=(300, 218), seed=None, pen=.3, **par):
    S = [d if isinstance(d, dict) else dict(p=d, w=pen) for d in S]; S = [d for d in S if len(d["p"]) > 1]
    ink.save("context2", "o-" + name, S, size=size, seed=seed, params=par, pen=pen)
    print(name, len(S), "lines", round(length([d["p"] for d in S]) / 1000, 1), "m", flush=True)


def nearest(G):
    """Nearest point of a drawing G for any points: index into its points and distance."""
    P = np.vstack(G); t = cKDTree(P); return P, t


def region_of(S, size, close=3., grow=0., step=.25):
    """The body a drawing would have if it were solid."""
    W, H = size; g = C.raster(S, W, H, step); d = edt(~g) * step; m = d < close; m = binary_fill_holes(m); m = edt(m) * step > close - grow; return m


def land(mask, step=.25):
    """For a solid land: nearest point of it, for any points."""
    d, (iy, ix) = edt(~mask, return_indices=True)
    def f(p):
        i = np.clip(np.rint(p / step).astype(int), 0, A(mask.shape)[::-1] - 1); out = ~mask[i[:, 1], i[:, 0]]
        q = np.c_[ix[i[:, 1], i[:, 0]], iy[i[:, 1], i[:, 0]]] * step; return np.where(out[:, None], q, p), out, d[i[:, 1], i[:, 0]] * step
    return f


def serve(S, f, patience=None, jump=6., answer=1, queue=0.):
    """Serve every line on a land. The first `answer` refusals of a line are traced, later ones lift the pen.
    A traced point that leaps more than `jump` lifts too (None: it is drawn, straight across)."""
    out = []
    for p in S:
        q, o, d = f(p); c = np.flatnonzero(np.diff(o.astype(int))) + 1; n = 0
        keep = np.ones(len(p), bool)
        for a in np.split(np.arange(len(p)), c):
            if o[a[0]]:
                n += 1
                if n > answer: keep[a] = False
        cut = np.zeros(len(p), bool)
        if jump is not None: cut[1:] = np.hypot(*np.diff(q, axis=0).T) > jump
        lab = np.cumsum(cut); i0 = 0
        for k in np.split(np.arange(len(p)), np.flatnonzero(cut)):
            for z in split(q[k], keep[k]):
                z = z[np.r_[True, np.hypot(*np.diff(z, axis=0).T) > 1e-6]]
                if len(z) > 1: out.append(z)
    return out


def cling(S, G, catch=3., free=5., jump=None, soft=0.):
    """While a line is within `catch` of the drawing G, the pen stands on G at the nearest point and moves as that point moves;
    it is let go again beyond `free`. G is never drawn."""
    P, t = nearest(G); out = []; stats = 0
    for p in S:
        d, i = t.query(p); on = np.zeros(len(p), bool); s = False
        for k in range(len(p)):
            s = d[k] < (free if s else catch); on[k] = s
        q = np.where(on[:, None], P[i], p); stats += on.mean()
        if soft: 
            q = gf(q, soft, axis=0, mode="nearest")
        q = q[np.r_[True, np.hypot(*np.diff(q, axis=0).T) > 1e-6]]
        if len(q) < 2: continue
        if jump is None: out.append(q)
        else: out += [z for z in np.split(q, np.flatnonzero(np.hypot(*np.diff(q, axis=0).T) > jump) + 1) if len(z) > 1]
    return out
