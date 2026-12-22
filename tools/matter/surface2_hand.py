"""surface2, the piece Fable carries from `context`: it splits any line into a slow path and a fast hand (the detail, kept in the
path's own frame), and can put any amount of one line's hand onto another line's path, a different amount at every point."""
import numpy as np
from scipy.ndimage import gaussian_filter1d as gf


def resample(p, step=.5):
    p = np.asarray(p, float); d = np.hypot(*np.diff(p, axis=0).T); s = np.r_[0, np.cumsum(d)]
    if s[-1] < step: return p[[0, -1]]
    t = np.linspace(0, s[-1], max(2, int(round(s[-1] / step)) + 1)); return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]


def frame(g):
    t = np.gradient(g, axis=0); t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]; return t, np.c_[-t[:, 1], t[:, 0]]


def split(p, sig):
    """line (evenly sampled) -> its slow path, and its hand as (along, across) in the slow path's frame. sig in samples."""
    g = np.c_[gf(p[:, 0], sig, mode="nearest"), gf(p[:, 1], sig, mode="nearest")]; t, n = frame(g); e = p - g
    return g, np.c_[(e * t).sum(1), (e * n).sum(1)]


def carry(path, hand):
    """a hand written along a path."""
    t, n = frame(path); return path + t * hand[:, :1] + n * hand[:, 1:]


def swap(p, donor, w, sig=30, gain=1.):
    """p keeps its path; its hand becomes the donor's by the share w (array, 0..1, one value per point of p)."""
    g, a = split(p, sig); _, b = split(donor, sig); b = np.resize(b, a.shape) * gain; w = np.asarray(w, float).reshape(-1, 1)
    return carry(g, a * (1 - w) + b * w)
