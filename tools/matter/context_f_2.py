"""context, Fable, round 1 answers: yield (against o's race) and stumble (against o's undrawn ground),
and the live probes (comb, press, ripple, stencil) pushed onto other pairs.

    .local/gesture/.venv/bin/python tools/matter/context_f_2.py [names]
"""
import sys

import numpy as np
from scipy import ndimage as ndi

import context_f_lib as L
from context_f_lib import SIZE, mat, res_all
from context_f_probes import comb, press, ripple, stencil, gather, belief
import ink

T = "context"
M = lambda n, s, **k: mat(n, s, **k)[0]


def yield_(layers, room=2.2, res=4, passes=3, size=SIZE):
    """Layers arrive in order. Nobody stops and nobody is cut: a later line that meets an earlier one
    is bent aside and runs along it. The first to arrive stays as it was drawn."""
    out = list(res_all(layers[0], 0.5))
    for B in layers[1:]:
        d = ndi.gaussian_filter(L.dist(out, size, res), 1.0)
        gx, gy = L.grad(d, res)
        new = []
        for p in res_all(B, 0.5):
            q = p.copy()
            for _ in range(passes):
                dd = L.sample(d, q, res)
                g = np.c_[L.sample(gx, q, res), L.sample(gy, q, res)]
                g /= np.maximum(np.hypot(*g.T), 1e-6)[:, None]
                q = q + g * np.clip(room - dd, 0, None)[:, None]
            new.append(L.smooth(q, 1.0))
        out += new
    return out


def stumble(A, B, kick=5.0, recover=14.0, res=4, size=SIZE):
    """A is the ground and is never drawn. B walks over it. Each time B's pen crosses a line of A
    it is dragged a little way along that line, and takes a while to get back."""
    a = ndi.gaussian_filter(L.raster(A, size, res, 0.5), 1.2)
    a /= a.max()
    ang, _ = L.orient(A, size, 2, 1.2)
    out = []
    k = np.exp(-np.arange(int(recover * 6)) / (recover * 2))  # points are 0.5 mm apart
    for p in res_all(B, 0.5):
        if len(p) < 6:
            continue
        hit = L.sample(a, p, res)
        th = L.sample(ang, p, 2)
        v = np.c_[np.cos(th), np.sin(th)]
        t = np.gradient(p, axis=0)
        v *= np.where((v * t).sum(1) < 0, -1, 1)[:, None]
        # the part of the hidden line's direction that is across B's own travel
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        f = v * hit[:, None]
        off = np.c_[np.convolve(f[:, 0], k)[:len(p)], np.convolve(f[:, 1], k)[:len(p)]]
        out.append(p + off * kick / 6)
    return out


def ruled(step=2.0, size=SIZE, margin=10, slope=0.0):
    ys = np.arange(margin, size[1] - margin + 1e-6, step)
    x = np.array([margin, size[0] - margin], float)
    return [np.c_[x, [y, y + slope * (x[1] - x[0])]] for y in ys]


PROBES = {
    # against o-14 / o-11: the race, without anyone stopping
    "yield-a": lambda: yield_([M("contraption", 8), M("fill_poured", 3, cover=True)]),
    "yield-b": lambda: yield_([M("liquid", 3, margin=25), M("liquid_drift", 9011, cover=True)], room=3.0),
    "yield-c": lambda: yield_([M("vectors", 4, margin=25), M("xray_cut", 3), M("fill_poured", 7, cover=True)]),
    # against o-01: the undrawn ground
    "stumble-ruled": lambda: stumble(M("contraption", 8), ruled(2.0)),
    "stumble-a": lambda: stumble(M("xray", 3), M("liquid_drift", 9007, cover=True)),
    "stumble-b": lambda: stumble(M("nottext", 7), M("fill_poured", 5, cover=True), kick=7),
    "stumble-c": lambda: stumble(M("volume_laid", 3), M("outsider", 3), kick=9, recover=25),
    # the live ones, other bodies
    "comb-b": lambda: comb(M("liquid_drift", 9011, cover=True), M("xray", 3), n=2200, reach=10),
    "comb-c": lambda: comb(M("nottext", 7, cover=True), M("volume", 4), n=1800, reach=18),
    "comb-d": lambda: comb(M("fill_silt", 103, cover=True), M("contraption_signs", 5), n=2000, reach=12),
    "press-b": lambda: press(M("fill_poured", 5, cover=True), M("xray", 3), blur=3.0),
    "press-c": lambda: press(M("nottext", 2), M("vectors", 4, margin=25), blur=7.0),
    "ripple-b": lambda: ripple(M("fill_poured", 9, cover=True), M("contraption_signs", 5), lam=5, amp=1.2, reach=18),
    "stencil-b": lambda: stencil(M("nottext", 7, cover=True), M("liquid", 3, margin=25), fat=6.0),
    "stencil-c": lambda: stencil(M("liquid_drift", 9011, cover=True), M("contraption", 8), fat=2.5),
}

if __name__ == "__main__":
    for name in sys.argv[1:] or PROBES:
        s = L.onsheet(PROBES[name](), SIZE, 0)
        f = ink.save(T, f"f-q-{name}", s, SIZE, params={"probe": name})
        print(f.name, len(s))
