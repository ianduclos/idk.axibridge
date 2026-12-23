"""b, question 3: lie about what matters. Plain sloping rows, all alike; two things are declared important, and they are not drawn. The pen never lifts at a seam."""
from r15_misread_seams import *
def rows(W, H, slope, pitch, pens, x0=0, y0=0):
    o = []; n = 0
    for k, y in enumerate(np.arange(-W * abs(slope) - pitch, H + W * abs(slope), pitch)):
        c, w = pens[k % len(pens)]; x = np.arange(0, W + .1, .5); p = np.c_[x, y + slope * x]; m = (p[:, 1] >= 0) & (p[:, 1] <= H)
        if m.sum() > 4: o.append(dict(p=p[m] + [x0, y0], w=w, c=c))
    return o
def blob(X, Y, cx, cy, rx, ry, a): c, s = np.cos(a), np.sin(a); u, v = (X - cx) * c + (Y - cy) * s, -(X - cx) * s + (Y - cy) * c; return 1 / (1 + np.exp(((np.abs(u / rx) ** 3 + np.abs(v / ry) ** 3) - 1) * 6))
def hidden(W0=900, n=15, w=23.2, slope=.3, pitch=3.1, mode="run", pens=(("#2F6DB0", .7),) * 5 + (("#D14D41", 2.),), noise=.12, seed=2):
    H = 376; r = rg(seed).normal(size=(H, W0)); r = gaussian_filter(r, 14); r /= r.std()
    E = lambda X, Y: 3 * blob(X, Y, 300, 150, 120, 80, .3) + 3 * blob(X, Y, 640, 265, 70, 130, .9) + 1 + noise * r[np.clip(Y.astype(int), 0, H - 1), np.clip(X.astype(int), 0, W0 - 1)]
    s = Sheet(rows(W0, H, slope, pitch, pens), (0, 0, W0, H), E); waste = []
    for i in range(n):
        a = s.seam(w, lean=2, smooth=7, stay=8)
        if mode == "run": collapse(s, a, w)
        else: waste.append((a, s.remove(a, w)))
        k = np.exp(-((s.x0 + np.arange(s.nx)[None] + .5 - a[:, None]) / 9) ** 2); s.E = s.E + 1.6 * k          # a closed seam costs more to touch again
    lo, hi = extent(s.S); print(lo, hi); return shift(s.S, *(A([594, 420]) / 2 - (lo + hi) / 2)), waste, s
if __name__ == "__main__":
    S, _, s = hidden(); S = tidy(S); look("b3", S); look("b3-c", S, box=(200, 120, 130, 91))
