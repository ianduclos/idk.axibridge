"""Exact against fast, per case: the measures RESULTS-gspeed.md reports.

    from gspeed_compare import read_bin, measures, point_distance
"""
from __future__ import annotations

import struct

import common
import numpy as np


def read_bin(path, n_cases: int) -> list:
    """`gspeed`'s OUT_BIN: per case None (not drawn) or [(N, 2) arrays] over every layer."""
    buf, pos, out = open(path, "rb").read(), 0, []
    for _ in range(n_cases):
        status = buf[pos]
        pos += 1
        if status != 0:
            out.append(None)
            continue
        (n,) = struct.unpack_from("<Q", buf, pos)
        pos += 8
        layers, w, h, _ = common.decode_doc(buf[pos:pos + n])
        pos += n
        out.append(([np.asarray(a, float) for L in layers for a, _ in L[3]], (w, h)))
    return out


def measures(paths) -> dict:
    lens = [float(np.sum(np.hypot(*np.diff(p, axis=0).T))) for p in paths if len(p) >= 2]
    allp = np.vstack(paths) if paths else np.zeros((1, 2))
    lo, hi = allp.min(axis=0), allp.max(axis=0)
    return {"strokes": len(paths), "ink_mm": float(sum(lens)), "points": int(len(allp)),
            "bbox": [float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])]}


def _resample(paths, step=0.25):
    out = []
    for p in paths:
        if len(p) < 2:
            out.append(p)
            continue
        d = np.hypot(*np.diff(p, axis=0).T)
        s = np.concatenate([[0], np.cumsum(d)])
        if s[-1] <= 0:
            out.append(p[:1])
            continue
        t = np.linspace(0, s[-1], max(2, int(s[-1] / step) + 1))
        out.append(np.column_stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]))
    return np.vstack(out) if out else np.zeros((0, 2))


def point_distance(a, b) -> dict:
    """Ink against ink, both resampled every 0.25 mm: the median and 95th percentile of each
    point's distance to the nearest ink of the other drawing (both directions pooled), and the
    Hausdorff distance (the largest)."""
    from scipy.spatial import cKDTree
    pa, pb = _resample(a), _resample(b)
    if len(pa) == 0 or len(pb) == 0:
        return {"median": float("nan"), "p95": float("nan"), "max": float("nan")}
    da, _ = cKDTree(pb).query(pa)
    db, _ = cKDTree(pa).query(pb)
    d = np.concatenate([da, db])
    return {"median": float(np.median(d)), "p95": float(np.percentile(d, 95)), "max": float(d.max())}


def identical(a, b) -> bool:
    return a is not None and b is not None and len(a[0]) == len(b[0]) and all(
        x.shape == y.shape and x.tobytes() == y.tobytes() for x, y in zip(a[0], b[0]))
