"""context, Fable, round 2: answers to o's takeover (23a/24a).

swap: a material keeps its own slow path, but near a hidden body its hand (the fast detail of the line)
fades into another material's hand. No row grid, no edge: the weight is soft and the line is never cut.

    .local/gesture/.venv/bin/python tools/matter/context_f_3.py [names]
"""
import sys

import numpy as np
from scipy import ndimage as ndi

import context_f_lib as L
from context_f_lib import SIZE, mat, res_all
from context_f_probes import detail, carry, handwriting
import ink

T = "context"
M = lambda n, s, **k: mat(n, s, **k)[0]


def weight(C, fat=6.0, soft=10.0, res=3, size=SIZE):
    """0..1 image: how much a point belongs to the hidden body C."""
    d = L.dist(C, size, res)
    w = np.clip((fat - d) / soft + 0.5, 0, 1)
    return ndi.gaussian_filter(w * w * (3 - 2 * w), 1.5 * res), res


def swap(A, B, C, sig=30, fat=6.0, soft=10.0, gain=1.0, bsig=None, own=True, calm=0.0):
    """A's lines, unbroken. Away from C they are A. Near C the slow path is still A's but the hand is B's.
    own=False: A is only a path (a spiral, ruled lines) and takes `calm` of its own detail outside."""
    w_img, res = weight(C, fat, soft)
    A = [p for p in res_all(A, 0.5) if len(p) > 12]
    n = sum(len(p) for p in A)
    db = handwriting(B, n, bsig or sig) * gain
    out, a = [], 0
    for p in A:
        s = min(sig, max(3, len(p) // 5))
        g, da = detail(p, s)
        if not own:
            da = da * calm
        w = L.sample(w_img, g, res)[:, None]
        out.append(carry(g, da * (1 - w) + db[a:a + len(p)] * w))
        a += len(p)
    return out


def spiral(pitch=5.0, size=SIZE, margin=8, wob=0.0, seed=0):
    rng = np.random.default_rng(seed)
    a, b = size[0] / 2 - margin, size[1] / 2 - margin
    turns = b / pitch
    n = int(turns * 2 * np.pi * (a + b) / 2 / 0.5 / 2)
    t = np.sqrt(np.linspace(0, 1, n))
    th = t * turns * 2 * np.pi
    ph = rng.uniform(0, 6.28, 3)
    r = t * (1 + wob * (np.sin(3 * th / turns + ph[0]) + 0.5 * np.sin(7 * th / turns + ph[1])))
    return [np.c_[size[0] / 2 + a * r * np.cos(th), size[1] / 2 + b * r * np.sin(th)]]


def wander(n=1, size=SIZE, margin=12, step=0.5, turns=60, seed=0):
    """One long slow line that covers the sheet without rows: a smoothed random tour of scattered points."""
    rng = np.random.default_rng(seed)
    k = turns
    pts = np.c_[rng.uniform(margin, size[0] - margin, k), rng.uniform(margin, size[1] - margin, k)]
    order = [0]
    left = set(range(1, k))
    while left:  # nearest neighbour tour, so the line folds on itself locally
        c = pts[order[-1]]
        j = min(left, key=lambda i: np.hypot(*(pts[i] - c)))
        order.append(j)
        left.remove(j)
    p = L.resample(pts[order], step)
    return [L.smooth(p, 22)]


PROBES = {
    # a material becomes another near a thing nobody drew, keeping its own path
    "swap-a": lambda: swap(M("fill_poured", 5, cover=True), M("liquid_drift", 9011), M("contraption", 8), sig=24),
    "swap-b": lambda: swap(M("liquid_drift", 9007, cover=True), M("fill_silt", 103), M("xray", 3), sig=20, fat=9),
    "swap-c": lambda: swap(M("outsider", 3), M("liquid", 3), M("volume_laid", 3), sig=30, fat=10, soft=20),
    "swap-d": lambda: swap(M("fill_poured", 9, cover=True), M("loose", 5), M("vectors", 4, margin=25), sig=16, fat=12, soft=24, gain=1.4),
    "swap-e": lambda: swap(M("liquid", 3, margin=14), M("fill_poured", 3), M("volume", 4), sig=30, fat=14, soft=20),
    # not rows: one spiral, one wandering line
    "spiral-a": lambda: swap(spiral(4.5), M("liquid_drift", 9011), M("contraption", 8), sig=30, own=False, fat=5, soft=8),
    "spiral-b": lambda: swap(swap(spiral(5.0, wob=0.04), M("fill_silt", 103), M("xray", 3), sig=30, own=False, fat=8, soft=14),
                             M("loose", 5), M("vectors", 4, margin=25), sig=14, fat=5, soft=10),
    "wander-a": lambda: swap(wander(turns=140, seed=4), M("liquid_drift", 9007), M("contraption_signs", 5), sig=30, own=False, fat=9, soft=14),
    "wander-b": lambda: swap(swap(wander(turns=220, seed=9), M("fill_poured", 5), M("volume_laid", 3), sig=24, own=False, fat=30, soft=30),
                             M("liquid_drift", 9011), M("contraption", 8), sig=24, fat=5, soft=8),
    # swap-b pushed: other scripts, other hidden bodies, louder donors
    "swap-f": lambda: swap(M("liquid_drift", 9011, cover=True), M("outsider", 3), M("contraption", 8), sig=18, fat=6, soft=10),
    "swap-g": lambda: swap(M("liquid_drift", 9003, cover=True), M("loose", 5), M("volume", 4), sig=22, fat=12, soft=18, gain=1.6),
    "swap-h": lambda: swap(M("fill_silt", 103, cover=True), M("liquid_drift", 9007), M("contraption_signs", 5), sig=14, fat=8, soft=12, gain=1.3),
    "swap-i": lambda: swap(M("liquid_drift", 9005, cover=True), M("fill_poured", 5), M("xray_cut", 3), sig=26, fat=7, soft=30, gain=2.2),
    "swap-j": lambda: swap(swap(M("liquid_drift", 9007, cover=True), M("fill_silt", 103), M("xray", 3), sig=20, fat=9),
                           M("outsider", 3), M("vectors", 4, margin=25), sig=12, fat=6, soft=8, gain=1.5),
    "swap-k": lambda: swap(M("loose", 5), M("liquid_drift", 9011), M("contraption", 8), sig=20, fat=8, soft=12),
    # two hands and no body at all outside: the body is only where the hand changes
    "swap-ruled": lambda: swap([np.c_[[10, 290], [y, y]] for y in np.arange(12, 207, 3.2)], M("outsider", 3), M("liquid", 3, margin=25),
                               sig=30, own=False, fat=10, soft=16),
}

if __name__ == "__main__":
    for name in sys.argv[1:] or PROBES:
        s = L.onsheet(PROBES[name](), SIZE, 0)
        f = ink.save(T, f"f-r-{name}", s, SIZE, params={"probe": name})
        print(f.name, len(s))
