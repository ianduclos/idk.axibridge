"""b, Q4: a piece is a window with everything in it. The sheet falls into cells along its own folds; each cell is filled with the most similar window of the same sheet, moved and turned,
but never one from its own neighbourhood. Matching is on ink per pen and on the direction of the lines (FFT over all places, 24 turns)."""
from r15_debt_bits import *
from sklearn.cluster import KMeans
from skimage.measure import find_contours
from scipy.ndimage import gaussian_filter as blur, zoom
from scipy.signal import fftconvolve as conv
def dense(S, st=.3):
    X, H, K = [], [], []; pens = list(dict.fromkeys((s["c"], s["w"]) for s in S))
    for s in S:
        p = s["p"]; r = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; n = max(2, int(r[-1] / st) + 1); t = np.linspace(0, r[-1], n); q = np.stack([np.interp(t, r, p[:, 0]), np.interp(t, r, p[:, 1])], 1); d = np.gradient(q, axis=0); X.append(q); H.append(np.arctan2(d[:, 1], d[:, 0])); K.append(np.full(n, pens.index((s["c"], s["w"]))))
    who = np.repeat(np.arange(len(X)), [len(x) for x in X]); return np.vstack(X), np.concatenate(H), np.concatenate(K), who, pens
def features(X, H, K, pens, size, g=2., st=.3):
    W, Hh = int(size[0] / g), int(size[1] / g); ix = np.clip((X / g).astype(int), 0, [W - 1, Hh - 1]); f = lambda w: blur(np.bincount(ix[:, 1] * W + ix[:, 0], w, W * Hh).reshape(Hh, W), 1.2) * st / g ** 2
    ink = [1 - np.exp(-1.6 * f((K == k) * pens[k][1])) for k in range(len(pens))]; a, b, n = f(np.cos(2 * H)), f(np.sin(2 * H)), f(np.ones(len(X))); m = 1 - np.exp(-3 * n); return np.stack(ink), (a + 1j * b) / np.maximum(n, 1e-3) * m, m
def b4(f, cells=30, away=60., g=2., turns=24, seed=2, wt=.7, only=None, book=None):
    "f: a sheet, or (strokes, size). book: another sheet to take the windows from; then only darkness and direction are compared."
    S, size = load(f) if isinstance(f, str) else f; X, H, K, who, pens = dense(S); ink, z, m = features(X, H, K, pens, size, g); hh, ww = m.shape; yy, xx = np.mgrid[:hh, :ww]; body = m > .25
    F = np.concatenate([np.stack([xx, yy], 0)[:, body] * g / 55., ink[:, body] * 1.6, np.stack([z.real, z.imag])[:, body] * wt]).T; lab = np.full(m.shape, -1); lab[body] = KMeans(cells, n_init=2, random_state=seed).fit_predict(F)
    out = []; used = []; sum_ = lambda q: 1 - np.exp(-.5 * q.sum(0))[None]; C = np.concatenate([ink * 1.5, m[None]]) if book is None else sum_(ink) * 3
    T_, zT, (ht, wt_) = C, z, m.shape
    if book is not None: X, H, K, who, pens = dense(book[0]); ink, z, m = features(X, H, K, pens, book[1], g); hh, ww = m.shape; C = sum_(ink) * 3; C *= np.quantile(T_[T_ > .3], .5) / np.quantile(C[C > .3], .5)
    ys, xs = np.mgrid[:hh, :ww]; C2 = (C ** 2).sum(0) + abs(z) ** 2 * wt
    for c in range(cells):
        M = lab == c
        M = blur(M.astype(float), 1.6) > .5
        if M.sum() < 25: continue
        cy, cx = yy[M].mean(), xx[M].mean(); best = (1e18,); R = int(np.hypot(yy[M] - cy, xx[M] - cx).max()) + 2
        if R > 75: R = 75
        o = np.arange(-R, R + 1); v, u = np.meshgrid(o, o, indexing="ij")
        for k in range(turns):
            t = 2 * np.pi * k / turns; co, si = np.cos(t), np.sin(t)  # a source offset (u, v) lands at rot(t)(u, v)
            iu, iv = np.round(cx + co * u - si * v).astype(int), np.round(cy + si * u + co * v).astype(int); ok = (iu >= 0) & (iu < wt_) & (iv >= 0) & (iv < ht); iu, iv = iu.clip(0, wt_ - 1), iv.clip(0, ht - 1); mk = (M[iv, iu] & ok).astype(float)
            e = conv(C2, mk[::-1, ::-1], "same")
            for q, q0 in zip(C, T_): e -= 2 * conv(q, (q0[iv, iu] * mk)[::-1, ::-1], "same")
            zt = zT[iv, iu] * np.exp(-2j * t) * mk; e -= 2 * wt * (conv(z.real, zt.real[::-1, ::-1], "same") + conv(z.imag, zt.imag[::-1, ::-1], "same"))
            
            if book is None: e[np.hypot(xx - cx, yy - cy) * g < away] = 1e18
            if only is not None: e[~only(xs * g, ys * g)] = 1e18
            j = np.unravel_index(e.argmin(), e.shape)
            if e[j] < best[0]: best = (e[j], t, A([j[1], j[0]]) + .5)
        _, t, src = best; dst = A([cx, cy]) + .5; used.append((np.round(dst * g), np.round(src * g), round(np.degrees(t))))
        ct = max(find_contours(np.pad(blur(M.astype(float), 1.), 1), .5), key=len)[:, ::-1] - 1 + .5; poly = shapely.Polygon(ct * g).simplify(.6)
        R_ = A([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])  # row vectors: x -> x @ R_ turns by t
        P2 = shapely.Polygon((shapely.get_coordinates(poly.exterior) - dst * g) @ R_.T + src * g).buffer(0); shapely.prepare(P2); b = P2.bounds
        i = np.flatnonzero((X[:, 0] > b[0]) & (X[:, 0] < b[2]) & (X[:, 1] > b[1]) & (X[:, 1] < b[3])); i = i[shapely.contains_xy(P2, X[i])]
        cut = np.flatnonzero((np.diff(i) != 1) | (np.diff(who[i]) != 0)) + 1
        for r in np.split(i, cut):
            if len(r) > 4: out.append(dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings((X[r] - src * g) @ R_ + dst * g), .012)), w=pens[K[r[0]]][1], c=pens[K[r[0]]][0]))
    print(len(used), "cells"); return L.crop(out, (8, 8, size[0] - 16, size[1] - 16)), size
if __name__ == "__main__":
    f, cells, away, tag = sys.argv[1:5]
    R, z = b4(f, int(cells), float(away)); show("b4-" + tag, R, z, [(140, 190, 120, 85), (330, 220, 120, 85)])
