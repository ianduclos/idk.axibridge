"""loose: shared sources and operations."""
import sys, json, csv; sys.path.insert(0, "tools/matter")
from pathlib import Path
import numpy as np
from ink import save, draw, ROOT
C = Path(".local/gesture/corpus")

def rs(p, ds=.4):
    p = np.asarray(p, float); d = np.hypot(*np.diff(p, axis=0).T); p = p[np.r_[True, d > 1e-9]]
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; n = max(2, int(round(s[-1] / ds)) + 1)
    t = np.linspace(0, s[-1], n); return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]

def fit(ps, box):
    """put a list of lines into box (x0,y0,x1,y1), one scale"""
    a = np.vstack(ps); lo, hi = a.min(0), a.max(0); x0, y0, x1, y1 = box
    k = min((x1 - x0) / max(hi[0] - lo[0], 1e-9), (y1 - y0) / max(hi[1] - lo[1], 1e-9))
    return [(p - (lo + hi) / 2) * k + [(x0 + x1) / 2, (y0 + y1) / 2] for p in ps]

def steps(p): return np.diff(p, axis=0)
def lay(d, start): return np.vstack([start, start + np.cumsum(d, 0)])

def sort_steps(p, wins, sense=1, phase=None):
    """sort the steps by direction inside consecutive windows. wins: int or list of lengths.
    phase: direction where the sort begins; None = the window's own chord, so it bulges off its chord."""
    d = steps(p); n = len(d); o = np.empty_like(d); i = j = 0
    if np.isscalar(wins): wins = [int(wins)] * (n // int(wins) + 1)
    for w in wins:
        if i >= n: break
        q = d[i:i + w]; a = np.arctan2(q[:, 1], q[:, 0]); s = sense if np.isscalar(sense) else sense[j % len(sense)]
        c = q.sum(0); ph = np.arctan2(c[1], c[0]) + np.pi if phase is None else phase
        k = np.argsort(s * ((a - ph) % (2 * np.pi)), kind="stable"); o[i:i + w] = q[k]; i += w; j += 1
    if i < n: o[i:] = d[i:]
    return lay(o, p[0])

def zz(name, strokes, **k):
    f = save("loose", name, strokes, **k); print(f); return f

def logged(thread, name):
    j = json.loads((ROOT / thread / "all" / f"{name}.json").read_text())
    return [np.array(s["p"]) for s in j["strokes"]], j["size"]
