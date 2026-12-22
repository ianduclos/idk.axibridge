"""r4 free: real river centrelines (Greenberg & Ganti) with matched points between dates."""
import csv, io, re, zipfile
from pathlib import Path
import numpy as np
from numba import njit
R = Path(__file__).resolve().parents[2]
Z = R / ".local/gesture/corpus/earth/greenberg-ganti-single-rivers/Single_Rivers.zip"

def resample(p, n=None, step=None):
    p = np.asarray(p, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    k = np.r_[True, np.diff(d) > 0]; p, d = p[k], d[k]
    if n is None: n = max(2, int(d[-1] / step) + 1)
    t = np.linspace(0, d[-1], n)
    return np.c_[np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])]

def smooth(p, s):
    from scipy.ndimage import gaussian_filter1d
    return gaussian_filter1d(p, s, axis=0, mode="nearest")

def river(name):
    z = zipfile.ZipFile(Z); out = {}
    for n in z.namelist():
        m = re.search(r"/centerline_csv/.*_(\d{4})_centerline.csv$", n)
        if m and "MACOSX" not in n and n.split("/")[1] == name:
            r = list(csv.DictReader(io.TextIOWrapper(z.open(n))))
            p = np.array([[float(q["easting"]), -float(q["northing"])] for q in r])
            out[int(m[1])] = p
    return dict(sorted(out.items()))

@njit(cache=True)
def _dtw(a, b):
    n, m = len(a), len(b)
    D = np.full((n + 1, m + 1), 1e18); D[0, 0] = 0
    S = np.zeros((n + 1, m + 1), np.int8)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            c = ((a[i-1, 0]-b[j-1, 0])**2 + (a[i-1, 1]-b[j-1, 1])**2)**.5
            x, k = D[i-1, j-1], 0
            if D[i-1, j] < x: x, k = D[i-1, j], 1
            if D[i, j-1] < x: x, k = D[i, j-1], 2
            D[i, j] = x + c; S[i, j] = k
    i, j = n, m; path = []
    while i > 0 and j > 0:
        path.append((i-1, j-1)); k = S[i, j]
        if k == 0: i -= 1; j -= 1
        elif k == 1: i -= 1
        else: j -= 1
    return path

def match(a, b):
    return np.array(_dtw(a, b))[::-1]
