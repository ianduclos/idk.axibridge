"""Retelling. Each row tells the row above to a listener who remembers all earlier tellings.
What the listener could have guessed is skipped (the pen goes straight to the next thing);
what it could not is told larger. Said often enough, a surprise becomes a habit and is
skipped too, and the corners left by the skipping are the next surprises."""
import sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter1d as G, uniform_filter1d as U
from ink import save
from vectors_bored import run, T7, S7
EDGE = np.array([-1.1, -.35, -.06, .06, .35, 1.1])

@njit(cache=True)
def hear(sym, c, keep, alpha):
    out = np.zeros(len(sym)); a = b = 3
    for i in range(len(sym)):
        r = c[a, b]; s = sym[i]; out[i] = -np.log2((r[s] + alpha) / (r.sum() + 7 * alpha)); r *= keep; r[s] += 1; a, b = b, s
    return out

def resample(p, ds):
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; t = np.linspace(0, d[-1], max(8, int(d[-1] / ds))); return np.c_[np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])]

def level(p, width, tall=None):
    e = p[-1] - p[0]; a = -np.arctan2(e[1], e[0]); R = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); p = (p - p[0]) @ R; p[:, 0] -= p[:, 0].min(); p[:, 0] *= width / np.ptp(p[:, 0]); p[:, 1] -= np.median(p[:, 1])
    if tall and np.abs(p[:, 1]).max() > tall: p[:, 1] = tall * np.tanh(p[:, 1] / tall)
    return p

def retell(p, c, skip=.4, more=.5, ds=.5, win=7, scope=10, keep=.985, alpha=.12):
    q = resample(p, ds); d = np.diff(q, axis=0); a = np.unwrap(np.arctan2(d[:, 1], d[:, 0])); t = np.diff(a); b = np.r_[0, hear(np.searchsorted(EDGE, t), c, keep, alpha), 0]; b = U(b, win)
    base = G(q, scope, axis=0, mode="nearest"); u = (np.argsort(np.argsort(b)) / len(b)); q2 = base + (q - base) * (1 + more * G(np.clip((u - skip) / (1 - skip), 0, 1) ** 2, 3))[:, None]
    k = u >= skip; k[[0, -1]] = 1; return q2[k], b.mean()

def seedline(seed, n=260, width=240, **kw):
    kw = {**dict(want=1.3, gain=4, tau=60, W=2000, H=2000, space=.2), **kw}; return run(seed, n=n, **kw)[:, :2]

def telling(p, rows, width, y0, y1, tall=14, x0=30, memory=True, **kw):
    p = level(p, width, tall); L = [p + [x0, y0]]; c = np.zeros((7, 7, 7))
    for r in range(1, rows):
        if not memory: c[:] = 0
        p, _ = retell(p, c, **kw); p = level(p, width, tall); L.append(p + [x0, y0 + (y1 - y0) * r / (rows - 1)])
    return L
if __name__ == "__main__":
    save("vectors", "d1-retold", telling(seedline(1), 16, 240, 22, 200), seed=1, pen=.32)
    save("vectors", "d2-retold-long", telling(seedline(2, 700), 22, 170, 22, 280, x0=24, skip=.25, more=.7), size=(218, 300), seed=2, pen=.32)
    save("vectors", "d3-retold-square", telling(seedline(3, 420, turns=np.array([-1.5708, -.05, 0, .05, 1.5708]), steps=np.array([3., 2, 3, 2, 3]), want=1), 18, 170, 24, 276, x0=24, skip=.3, more=.6), size=(218, 300), seed=3, pen=.32)
    save("vectors", "d4-retold-loud", telling(seedline(4, 500), 12, 236, 30, 190, tall=40, x0=32, skip=.2, more=1.1, scope=22), seed=4, pen=.32)
