"""context, Fable: bare probes. Each is one way for a material to meet another.

    .local/gesture/.venv/bin/python tools/matter/context_f_probes.py furrow groove ...
"""
import sys

import numpy as np
from scipy import ndimage as ndi

import context_f_lib as L
from context_f_lib import SIZE, mat, res_all
import ink

T = "context"


def furrow(A, B, r=7.0):
    """B is dragged through A like a finger through sand. B itself leaves no mark."""
    tr, bp, *_ = L.tree(res_all(B, 0.7))
    out = []
    for p in res_all(A, 0.5):
        d, i = tr.query(p)
        v = p - bp[i]
        n = v / np.maximum(d, 1e-6)[:, None]
        out.append(bp[i] + n * (d + r * np.exp(-d / r))[:, None])
    return out


def gather(A, B, reach=9.0, pull=0.92):
    """A's lines are pinched onto B, cloth stitched along a seam. B leaves no mark."""
    tr, bp, *_ = L.tree(res_all(B, 0.7))
    out = []
    for p in res_all(A, 0.5):
        d, i = tr.query(p)
        k = pull * np.exp(-(d / reach) ** 2)
        out.append(p + (bp[i] - p) * k[:, None])
    return out


def groove(A, B, catch=2.2, release=9.0, seed=0):
    """B's pen catches in A's lines and rides them until pulled too far away. A is not drawn."""
    A = res_all(A, 0.5)
    tr, ap, sid, pid, tan = L.tree(A)
    out = []
    for b in res_all(B, 0.5):
        if len(b) < 8:
            continue
        q = np.empty_like(b)
        held = None  # (stroke, index, direction)
        for j in range(len(b)):
            if held is None:
                d, i = tr.query(b[j])
                head = b[min(j + 1, len(b) - 1)] - b[max(j - 1, 0)]
                if d < catch and abs(tan[i] @ head) > 0.35 * np.hypot(*head):
                    held = [sid[i], pid[i], 1 if tan[i] @ head >= 0 else -1]
            if held is not None:
                s, k, dr = held
                k += dr
                if k < 0 or k >= len(A[s]) or np.hypot(*(A[s][k] - b[j])) > release:
                    held = None
                else:
                    held[1] = k
                    q[j] = A[s][k]
                    continue
            q[j] = b[j]
        out.append(L.smooth(q, 1.2))
    return out


def detail(p, sig):
    """Split a line into its slow path and its fast detail, the detail in the slow path's own frame."""
    g = L.smooth(p, sig)
    t = np.gradient(g, axis=0)
    t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
    n = np.c_[-t[:, 1], t[:, 0]]
    e = p - g
    return g, np.c_[(e * t).sum(1), (e * n).sum(1)]


def carry(guide, det, sig=None):
    t = np.gradient(guide, axis=0)
    t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
    n = np.c_[-t[:, 1], t[:, 0]]
    return guide + t * det[:, :1] + n * det[:, 1:]


def handwriting(P, n, sig=40):
    """The detail of a material as one long signal of n samples (its strokes end to end, looped)."""
    ds = [detail(p, sig)[1] for p in res_all(P, 0.5) if len(p) > 4 * sig]
    if not ds:
        ds = [detail(p, max(4, len(p) // 6))[1] for p in res_all(P, 0.5) if len(p) > 30]
    for d in ds:  # fade the ends so the joins are silent
        k = min(len(d) // 2, 30)
        ramp = np.linspace(0, 1, k)
        d[:k] *= ramp[:, None]
        d[-k:] *= ramp[::-1, None]
    d = np.vstack(ds)
    return np.resize(d, (n, 2))


def turn(A, B, G, sig=40, order=1.0):
    """One line walks G's slow path, written in A's hand at the start and B's at the end. No seam."""
    out = []
    G = [g for g in res_all(G, 0.5) if len(g) > 3 * sig]
    n = sum(len(g) for g in G)
    da, db = handwriting(A, n, sig), handwriting(B, n, sig)
    a = 0
    for g in G:
        gs = L.smooth(g, sig)
        m = len(g)
        w = np.clip(((np.arange(a, a + m) / n) - 0.5) * order * 4 + 0.5, 0, 1)
        w = (w * w * (3 - 2 * w))[:, None]
        out.append(carry(gs, da[a:a + m] * (1 - w) + db[a:a + m] * w))
        a += m
    return out


def ribbon(A, B, width=34.0, sig=30, repeat=1.0, size=SIZE):
    """A's whole sheet is laid along B's line as a ribbon: A's x runs down B, A's y across it."""
    out = []
    for b in L.longest(res_all(B, 0.5), 3):
        g = L.smooth(b, sig)
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(g, axis=0).T))]
        t = np.gradient(g, axis=0)
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        n = np.c_[-t[:, 1], t[:, 0]]
        k = width / size[1]
        reps = max(1, int(round(s[-1] / (size[0] * k) * repeat)))
        for p in res_all(A, 0.5 / k * 0.5):
            u = p[:, 0] / size[0] * s[-1] / reps
            for r in range(reps):
                uu = u + r * s[-1] / reps
                c = np.c_[np.interp(uu, s, g[:, 0]), np.interp(uu, s, g[:, 1])]
                nn = np.c_[np.interp(uu, s, n[:, 0]), np.interp(uu, s, n[:, 1])]
                out.append(c + nn * ((p[:, 1] / size[1] - 0.5) * width)[:, None])
    return out


def belief(A, B, shift=(14, -9), rot=0.12, fat=3.0, res=4, size=SIZE):
    """A makes room for B, but where it believes B to be. B is drawn where it is."""
    c = np.array(size) / 2
    R = np.array([[np.cos(rot), -np.sin(rot)], [np.sin(rot), np.cos(rot)]])
    Bw = [(p - c) @ R.T + c + shift for p in B]
    m = L.dist(Bw, size, res) < fat
    return L.clip(res_all(A, 0.4), m, res, inside=False) + list(B)


def stencil(A, B, fat=5.0, res=4, size=SIZE):
    """A is seen only inside B's fattened body. B leaves no mark of its own."""
    m = L.dist(B, size, res) < fat
    return L.clip(res_all(A, 0.4), m, res, inside=True)


def press(A, B, blur=5.0, lo=0.12, hi=1.3):
    """A is drawn whole, but its weight is B's: heavy where B has ink, a hair where it has none."""
    d = L.density(B, SIZE, 2, blur) ** 0.8
    out = []
    for p in res_all(A, 0.6):
        out += L.widths(p, lo + (hi - lo) * L.sample(d, p, 2), lo, hi)
    return out


def ripple(A, B, lam=6.0, amp=1.5, reach=30.0, res=3):
    """A feels B as rings: each point of A is rocked along the way out from B."""
    d = ndi.gaussian_filter(L.dist(B, SIZE, res), 1.5)
    gx, gy = L.grad(d, res)
    out = []
    for p in res_all(A, 0.4):
        dd = L.sample(d, p, res)
        g = np.c_[L.sample(gx, p, res), L.sample(gy, p, res)]
        g /= np.maximum(np.hypot(*g.T), 1e-6)[:, None]
        out.append(p + g * (amp * np.sin(2 * np.pi * dd / lam) * np.exp(-dd / reach))[:, None])
    return out


def settle(A, B, piece=45.0, res=2, gap=0.6, size=SIZE, floor=8, seed=0):
    """A is cut into pieces and dropped. They come to rest on B and on each other. B is drawn."""
    rng = np.random.default_rng(seed)
    occ = L.raster(B, size, res, 0.5) > 0.3
    H, W = occ.shape
    occ[int((size[1] - floor) * res):, :] = True
    pieces = []
    for p in res_all(A, 0.5):
        n = max(1, int(round(L.length(p) / piece)))
        for c in np.array_split(np.arange(len(p)), n):
            if len(c) > 3:
                pieces.append(p[c[0]:c[-1] + 2])
    pieces.sort(key=lambda p: -p[:, 1].max())
    out = []
    for p in pieces:
        x = np.clip(np.round(p[:, 0] * res).astype(int), 0, W - 1)
        y = np.clip(np.round(p[:, 1] * res).astype(int), 0, H - 1)
        low = np.full(W, -1)
        np.maximum.at(low, x, y)
        drop = H
        for c in np.flatnonzero(low >= 0):
            col = occ[low[c] + 1:, c]
            k = np.argmax(col) if col.any() else len(col)
            drop = min(drop, k)
        drop = max(0, drop - int(gap * res))
        q = p + [0, drop / res]
        yy = np.clip(y + drop, 0, H - 1)
        occ[yy, x] = True
        occ[np.clip(yy - 1, 0, H - 1), x] = True
        out.append(q)
    return out + list(B)


def weave(A, B, gap=1.3, res=4, size=SIZE):
    """A and B pass over and under each other by turns, each lifting for the other at a crossing."""
    A, B = res_all(A, 0.4), res_all(B, 0.4)
    near = L.dist(B, size, res) < gap
    outA, cuts = [], []
    k = 0
    for p in A:
        v = L.sample(near.astype(np.float32), p, res, 0) > 0.5
        keep = np.ones(len(p), bool)
        e = np.r_[False, v, False]
        for a, b in zip(np.flatnonzero(~e[:-1] & e[1:]), np.flatnonzero(e[:-1] & ~e[1:])):
            if k % 2 == 0:
                keep[a:b] = False
            else:
                cuts.append(p[(a + b) // 2])
            k += 1
        outA += L.split(p, keep, 3)
    outB = []
    if cuts:
        from scipy.spatial import cKDTree
        tr = cKDTree(np.array(cuts))
        for p in B:
            d, _ = tr.query(p)
            outB += L.split(p, d > gap * 1.6, 3)
    else:
        outB = B
    return outA + outB


def comb(A, B, n=1400, reach=14.0, res=2, seed=0):
    """B's body is redrawn with A's grain: short runs that start on B and follow A's direction."""
    rng = np.random.default_rng(seed)
    ang, coh = L.orient(A, SIZE, res, 2.5)
    bp = np.vstack(res_all(B, 0.5))
    starts = bp[rng.choice(len(bp), min(n, len(bp)), replace=False)]
    out = []
    for s in starts:
        for sgn in (1, -1):
            p = [s]
            a0 = None
            for _ in range(int(reach / 0.6 / 2)):
                q = p[-1]
                a = L.sample(ang, q[None], res)[0]
                v = np.array([np.cos(a), np.sin(a)]) * sgn
                if a0 is not None and v @ a0 < 0:
                    v = -v
                a0 = v
                p.append(q + v * 0.6)
            out.append(np.array(p))
    return [np.vstack([out[i + 1][::-1], out[i][1:]]) for i in range(0, len(out), 2)]


# name -> (function, material A, material B, extra, what the caller draws)
M = lambda n, s, **k: mat(n, s, **k)[0]
PROBES = {
    "furrow": lambda: furrow(M("fill_poured", 5, cover=True), M("vectors", 4, margin=30)),
    "gather": lambda: gather(M("fill_poured", 7, cover=True), M("liquid", 3, margin=25)),
    "groove": lambda: groove(M("fill_poured", 5, cover=True), M("nottext", 2)),
    "turn": lambda: turn(M("liquid_drift", 9011), M("fill_silt", 103), M("outsider", 3)),
    "ribbon": lambda: ribbon(M("nottext", 7), M("vectors", 6, margin=40)),
    "belief": lambda: belief(M("fill_poured", 3, cover=True), M("contraption", 8)),
    "stencil": lambda: stencil(M("nottext", 7, cover=True), M("vectors", 4, margin=25)),
    "press": lambda: press(M("liquid_drift", 9007, cover=True), M("contraption", 8)),
    "ripple": lambda: ripple(M("liquid_drift", 9011, cover=True), M("volume", 4)),
    "settle": lambda: settle(M("nottext", 7), M("volume_laid", 3)),
    "weave": lambda: weave(M("fill_poured", 9, cover=True), M("loose", 5)),
    "comb": lambda: comb(M("fill_poured", 5, cover=True), M("contraption", 8)),
}

if __name__ == "__main__":
    for name in sys.argv[1:] or PROBES:
        s = L.onsheet(PROBES[name](), SIZE, 0)
        n = 1
        while (ink.ROOT / T / "all" / f"f-p{n:02d}-{name}.jpg").exists():
            n += 1
        f = ink.save(T, f"f-p{n:02d}-{name}", s, SIZE, params={"probe": name})
        print(f, len(s))
