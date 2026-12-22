"""outsider: shared helpers. Sources, turtle coding, fitting."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from ink import save, sheet, ROOT  # noqa
T = "outsider"
S = (300, 218)

def r1(name, i=None):
    """strokes of a round-1 image (read only), e.g. 'wild/a05-reads-itself'"""
    th, n = name.split("/")
    d = json.loads((ROOT / th / "all" / f"{n}.json").read_text())
    ps = [np.array(s["p"], float) for s in d["strokes"]]
    return ps if i is None else ps[i]

def resample(p, ds=None, n=None):
    p = np.asarray(p, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    keep = np.r_[True, np.diff(d) > 1e-9]; p, d = p[keep], d[keep]
    if n is None: n = max(2, int(d[-1] / ds))
    u = np.linspace(0, d[-1], n)
    return np.c_[np.interp(u, d, p[:, 0]), np.interp(u, d, p[:, 1])]

def turns(p):
    """equal-step polyline -> (step, heading0, turn angles)"""
    v = np.diff(p, axis=0); h = np.unwrap(np.arctan2(v[:, 1], v[:, 0]))
    return np.hypot(*v.T).mean(), h[0], np.diff(h)

def unturn(ds, h0, k, start=(0, 0)):
    h = h0 + np.r_[0, np.cumsum(k)]
    return np.r_[[start], start + np.cumsum(np.c_[np.cos(h), np.sin(h)] * ds, axis=0)]

def fit(strokes, box=(12, 12, 288, 206), keep=True):
    """scale+centre a list of arrays (or dict strokes) into box"""
    ps = [s["p"] if isinstance(s, dict) else s for s in strokes]
    a = np.vstack(ps); lo, hi = a.min(0), a.max(0)
    bw, bh = box[2] - box[0], box[3] - box[1]
    k = min(bw / max(hi[0] - lo[0], 1e-9), bh / max(hi[1] - lo[1], 1e-9))
    off = np.array([box[0] + bw / 2, box[1] + bh / 2]) - (lo + hi) / 2 * k
    out = []
    for s in strokes:
        if isinstance(s, dict): out.append({**s, "p": s["p"] * k + off})
        else: out.append(s * k + off)
    return out

def smooth(p, s):
    from scipy.ndimage import gaussian_filter1d
    return np.c_[gaussian_filter1d(p[:, 0], s, mode="nearest"), gaussian_filter1d(p[:, 1], s, mode="nearest")]

def split(p, bad):
    """cut polyline where bad[i] is True; returns list of runs with >=2 pts"""
    out, cur = [], []
    for q, b in zip(p, bad):
        if b:
            if len(cur) > 1: out.append(np.array(cur))
            cur = []
        else: cur.append(q)
    if len(cur) > 1: out.append(np.array(cur))
    return out

def clipbox(strokes, box=(4, 4, 296, 214)):
    out = []
    for s in strokes:
        p = s["p"] if isinstance(s, dict) else s
        bad = (p[:, 0] < box[0]) | (p[:, 0] > box[2]) | (p[:, 1] < box[1]) | (p[:, 1] > box[3])
        out += [({**s, "p": q} if isinstance(s, dict) else q) for q in split(p, bad)]
    return out

def blob(rng, n=1024, K=7, rough=.5):
    """random closed curve as complex array, roughly unit size"""
    t = np.arange(n) / n; z = np.exp(2j * np.pi * t)
    for k in range(2, K + 1):
        for s in (1, -1):
            z = z + rough * (rng.normal() + 1j * rng.normal()) / k ** 1.5 * np.exp(2j * np.pi * s * k * t)
    return z
