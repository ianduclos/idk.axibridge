"""Two half cortices and the map between them and the paper: w = log(z + a), z = place seen from the gaze point, a sets the fovea.
Lines go in as lines (position and direction, no picture in between) and come out as lines."""
from r13_eye_cortex import *
class Half:
    def __init__(s, side, gaze, reach_mm, a=28., h=.0125, n=16, pad=14, **kw):
        s.side, s.g, s.a, s.h, s.n, s.pad = side, A(gaze, float), a, h, n, pad; s.nx = int(np.log((reach_mm + a) / a) / h) + 2 * pad; s.ny = int(np.pi / h) + 2 * pad; s.nx, s.ny = sf.next_fast_len(s.nx, real=True), sf.next_fast_len(s.ny, real=True)
        s.c = Cortex(s.nx, s.ny, n, **kw); Y, X = np.mgrid[:s.ny, :s.nx]; q = s.back(np.c_[X.ravel() + .5, Y.ravel() + .5]); s.q = q; s.ok = (((q[:, 0] - s.g[0]) * side > -.5) & (np.hypot(*(q - s.g).T) < reach_mm)).reshape(s.ny, s.nx)
        s.ecc = np.hypot(*(q - s.g).T).reshape(s.ny, s.nx)
    def to(s, p): z = (p[:, 0] - s.g[0]) * s.side + 1j * (p[:, 1] - s.g[1]); w = np.log(z + s.a); return np.c_[(w.real - np.log(s.a)) / s.h + s.pad, (w.imag + np.pi / 2) / s.h + s.pad]
    def back(s, q): w = (q[:, 0] - s.pad) * s.h + np.log(s.a) + 1j * ((q[:, 1] - s.pad) * s.h - np.pi / 2); z = np.exp(w) - s.a; return np.c_[z.real * s.side + s.g[0], z.imag + s.g[1]]
    def feed(s, strokes, sig=1., weight=1.):
        "Lines -> input: how much line of each angle there is in each cell."
        I = np.zeros((s.ny, s.nx, s.n), np.float32)
        for p in strokes:
            p = res(p, .5); p = p[(p[:, 0] - s.g[0]) * s.side >= 0]
            if len(p) < 3: continue
            q = s.to(p); d = np.diff(q, axis=0); L = np.hypot(*d.T); ok = (L < 4) & (L > 0); m = (q[1:] + q[:-1])[ok] / 2; f = (np.arctan2(d[ok, 1], d[ok, 0]) % np.pi) / np.pi * s.n; i, j, k = m[:, 1].astype(int), m[:, 0].astype(int), f.astype(int); u = f - k
            g = (i >= 0) & (j >= 0) & (i < s.ny) & (j < s.nx); i, j, k, u, l = i[g], j[g], k[g], u[g], L[ok][g]; np.add.at(I, (i, j, k % s.n), l * (1 - u)); np.add.at(I, (i, j, (k + 1) % s.n), l * u)
        I = nd.gaussian_filter(np.minimum(I, 2.), (sig, sig, .6), mode=("constant", "constant", "wrap")); return I / max(1e-6, np.percentile(I.max(-1)[I.max(-1) > 1e-3], 90) if (I > 1e-3).any() else 1) * weight
    def out(s, a, ok=None, **kw):
        m = s.ok if ok is None else ok & s.ok; q, E = lines(a * m[..., None], 1., **kw); return [s.back(p) for p in q]
