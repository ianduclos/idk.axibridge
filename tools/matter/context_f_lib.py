"""context (Fable's side): tools for making one material meet another.

A "material" is the output of any older *_gen.py, fitted to a common sheet.
Everything here works on lists of (N,2) arrays in mm; widths ride along as dicts.
"""
import importlib
import pickle
import sys
import warnings
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
CACHE = HERE.parents[1] / ".local/matter/out/context/cache_f"
SIZE = (300, 218)
GENS = ["contraption", "contraption_signs", "fill", "fill_poured", "fill_silt", "liquid_drift", "liquid", "loose",
        "nottext", "outsider", "vectors", "volume", "volume_laid", "xray_cut", "xray"]


def pts(s):
    return np.asarray(s["p"] if isinstance(s, dict) else s, float).reshape(-1, 2)


def raw(name, seed, **params):
    """Strokes of an older generator as (list of arrays, list of widths, size). Cached on disk."""
    key = f"{name}-{seed}-" + "-".join(f"{k}={v}" for k, v in sorted(params.items()))
    f = CACHE / (key.replace("/", "_") + ".pkl")
    if f.exists():
        return pickle.loads(f.read_bytes())
    g = importlib.import_module(name + "_gen")
    strokes, size = g.generate(seed, **params)
    P = [pts(s) for s in strokes]
    W = [float(s.get("w", 0.4)) if isinstance(s, dict) else 0.4 for s in strokes]
    keep = [i for i, p in enumerate(P) if len(p) >= 2]
    out = ([P[i] for i in keep], [W[i] for i in keep], tuple(float(v) for v in size))
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_bytes(pickle.dumps(out))
    return out


def mat(name, seed, size=SIZE, margin=10, cover=False, turn=None, **params):
    """A material fitted into the sheet. cover=True fills the sheet and bleeds off it.
    turn: None = rotate a quarter when the formats disagree, False = never."""
    P, W, sz = raw(name, seed, **params)
    if turn is None:
        turn = (sz[0] > sz[1]) != (size[0] > size[1]) and abs(sz[0] - sz[1]) > 5
    if turn:
        P = [np.c_[p[:, 1], sz[0] - p[:, 0]] for p in P]
        sz = (sz[1], sz[0])
    a = np.vstack(P)
    lo, hi = a.min(0), a.max(0)
    span = np.maximum(hi - lo, 1e-6)
    box = np.array(size, float) - 2 * margin
    k = (box / span).max() if cover else (box / span).min()
    c = (lo + hi) / 2
    P = [(p - c) * k + np.array(size) / 2 for p in P]
    return P, W


def resample(p, step=0.5):
    p = np.asarray(p, float)
    d = np.hypot(*np.diff(p, axis=0).T)
    s = np.r_[0, np.cumsum(d)]
    if s[-1] < step:
        return p[[0, -1]] if len(p) > 1 else p
    n = max(2, int(round(s[-1] / step)) + 1)
    t = np.linspace(0, s[-1], n)
    return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]


def res_all(P, step=0.5):
    return [resample(p, step) for p in P]


def length(p):
    return float(np.hypot(*np.diff(p, axis=0).T).sum())


def smooth(p, sig):
    if len(p) < 5 or sig <= 0:
        return p.copy()
    return np.c_[ndi.gaussian_filter1d(p[:, 0], sig, mode="nearest"), ndi.gaussian_filter1d(p[:, 1], sig, mode="nearest")]


def raster(P, size=SIZE, res=4, w=0.4):
    """Float image (h, w) in [0,1] of the strokes drawn with a pen w mm wide, res px per mm."""
    im = Image.new("L", (int(round(size[0] * res)), int(round(size[1] * res))), 0)
    d = ImageDraw.Draw(im)
    wid = max(1, int(round(w * res)))
    for p in P:
        if len(p) >= 2:
            d.line([tuple(v) for v in p * res], fill=255, width=wid)
    return np.asarray(im, np.float32) / 255


def dist(P, size=SIZE, res=4):
    """Distance in mm to the nearest stroke, as an image."""
    m = raster(P, size, res, w=1.0 / res) > 0.5
    return ndi.distance_transform_edt(~m) / res


def sample(img, q, res=4, order=1):
    return ndi.map_coordinates(img, [q[:, 1] * res, q[:, 0] * res], order=order, mode="nearest")


def grad(img, res=4):
    gy, gx = np.gradient(img)
    return gx * res, gy * res


def density(P, size=SIZE, res=2, blur=4.0, w=0.4):
    """Blurred ink coverage, normalised to 0..1. blur in mm."""
    d = ndi.gaussian_filter(raster(P, size, res, w), blur * res)
    return d / max(d.max(), 1e-9)


def orient(P, size=SIZE, res=2, blur=3.0):
    """Local line direction of a material as an angle image (mod pi) and a coherence image."""
    im = ndi.gaussian_filter(raster(P, size, res, 0.6), 0.8)
    gy, gx = np.gradient(im)
    s = blur * res
    jxx, jyy, jxy = (ndi.gaussian_filter(v, s) for v in (gx * gx, gy * gy, gx * gy))
    ang = 0.5 * np.arctan2(2 * jxy, jxx - jyy) + np.pi / 2
    coh = np.hypot(jxx - jyy, 2 * jxy) / (jxx + jyy + 1e-9)
    return ang, coh


def tree(P):
    """KD-tree over all points, with per-point (stroke index, point index) and unit tangents."""
    allp = np.vstack(P)
    sid = np.concatenate([np.full(len(p), i) for i, p in enumerate(P)])
    pid = np.concatenate([np.arange(len(p)) for p in P])
    tan = np.vstack([np.gradient(p, axis=0) if len(p) > 2 else np.tile(p[-1] - p[0], (len(p), 1)) for p in P])
    tan /= np.maximum(np.hypot(*tan.T), 1e-9)[:, None]
    return cKDTree(allp), allp, sid, pid, tan


def split(p, keep, minpts=2):
    """Cut a polyline into the runs where keep is True."""
    out = []
    k = np.r_[False, keep, False]
    starts = np.flatnonzero(~k[:-1] & k[1:])
    ends = np.flatnonzero(k[:-1] & ~k[1:])
    for a, b in zip(starts, ends):
        if b - a >= minpts:
            out.append(p[a:b])
    return out


def clip(P, mask, res=4, inside=True, minpts=3):
    """Keep the parts of the strokes that fall in (or out of) a boolean image."""
    out = []
    for p in P:
        v = sample(mask.astype(np.float32), p, res, order=0) > 0.5
        out += split(p, v if inside else ~v, minpts)
    return out


def onsheet(P, size=SIZE, margin=0, minpts=3):
    out = []
    for s in P:
        if isinstance(s, dict):
            p = s["p"]
            v = (p[:, 0] >= margin) & (p[:, 0] <= size[0] - margin) & (p[:, 1] >= margin) & (p[:, 1] <= size[1] - margin)
            out += [dict(s, p=q) for q in split(p, v, 2)]
            continue
        p = s
        v = (p[:, 0] >= margin) & (p[:, 0] <= size[0] - margin) & (p[:, 1] >= margin) & (p[:, 1] <= size[1] - margin)
        out += split(p, v, minpts)
    return out


def longest(P, n=1):
    i = np.argsort([-length(p) for p in P])[:n]
    return [P[j] for j in i]


def chain(P, gap=1e9):
    """Join strokes end to end in order into one path (for materials that are one hand's travel)."""
    return np.vstack(P)


def widths(p, w, lo=0.12, hi=1.2, levels=9):
    """One polyline with a width per point -> list of dict strokes with quantised widths."""
    q = np.clip(np.round((w - lo) / (hi - lo) * (levels - 1)), 0, levels - 1).astype(int)
    out = []
    a = 0
    for i in range(1, len(p) + 1):
        if i == len(p) or q[i] != q[a]:
            seg = p[a:min(i + 1, len(p))]
            if len(seg) >= 2:
                out.append({"p": seg, "w": lo + q[a] / (levels - 1) * (hi - lo)})
            a = i
    return out
