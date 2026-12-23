"""One note. Plates with free edges, all driven at one pitch; each answers with the standing figure its own outline allows. Dust stays where nothing moves."""
from r18_skin_wax import *
from r18_skin_cells import cells
def sheet(first, size, nc=8):
    from PIL import Image, ImageDraw
    k_ = .62; w, h = int(size[0] * k_) + 8, int(size[1] * k_) + 8; Z = Image.new("RGB", (7 * w, 3 * h), "#888")
    for k in range(21):
        im = Image.new("RGB", (w - 8, h - 8), "#FFFCF0"); d = ImageDraw.Draw(im)
        for n, g in enumerate(cells(first + k, size, nc)):
            for q in shapely.get_parts(g.intersection(shapely.box(9, 9, size[0] - 9, size[1] - 9)).buffer(-2.5)):
                if q.geom_type != "Polygon" or q.is_empty: continue
                d.polygon([(a * k_, b * k_) for a, b in q.exterior.coords], fill="#343331"); c = q.representative_point(); d.text((c.x * k_, c.y * k_), str(n), fill="white")
        d.text((5, 5), str(first + k), fill="red"); Z.paste(im, (k % 7 * w, k // 7 * h))
    o = L8.OUT / T8 / "work" / f"cells-{first}.png"; Z.save(o); print(o)
if __name__ == "__main__" and sys.argv[1] == "cells": sheet(int(sys.argv[2]), (420., 594.))
def ring(g, hit, wave, size, h=2., damp=.03):
    "Free-edged plate, struck at the point of it nearest to hit: standing displacement on the Mat grid (0.5 mm), scaled to rms 1."
    x0, y0, x1, y1 = g.bounds; X, Y = np.meshgrid(np.arange(x0 - h, x1 + 2 * h, h), np.arange(y0 - h, y1 + 2 * h, h)); m = shapely.contains_xy(g, X, Y); num = np.full(m.shape, -1); n = int(m.sum()); num[m] = np.arange(n); k2 = (2 * np.pi / wave) ** 2 * h * h; diag = np.zeros(n, complex); R, C = [], []
    for ax in (0, 1):
        a, b = (num[:-1], num[1:]) if ax == 0 else (num[:, :-1], num[:, 1:]); q = (a >= 0) & (b >= 0); i, j = a[q], b[q]; np.add.at(diag, i, 1); np.add.at(diag, j, 1); R += [i, j]; C += [j, i]
    r, c = np.concatenate(R), np.concatenate(C); M_ = coo_matrix((np.r_[-np.ones(len(r)), diag - k2 * (1 + 1j * damp)], (np.r_[r, np.arange(n)], np.r_[c, np.arange(n)])), shape=(n, n)).tocsc(); p = np.c_[X[m], Y[m]]; s = np.argmin(np.hypot(*(p - A(hit, float)).T)); f = np.exp(-(np.hypot(*(p - p[s]).T) / 9) ** 2).astype(complex); u = spsolve(M_, f); u = (u * np.exp(-1j * np.angle((u ** 2).sum()) / 2)).real; u /= np.sqrt((u ** 2).mean()); Z = np.zeros(m.shape); Z[m] = u
    from scipy.ndimage import distance_transform_edt as E_
    idx = E_(~m, return_distances=False, return_indices=True); return X[0], Y[:, 0], Z[tuple(idx)], h
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
N2 = ("#E0B7A6", "#355A5E")
def note(plates, size, hit, wave=120., C=N2, w=(1.5, .3), sd=0, broad=.42, fine_=.13, boxes=()):
    M = Mat(size, 9.); x, y = M.x, M.y; S = []; pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); mid, fine, low = M.fract(26, 11 + sd, 4), M.fract(4, 21 + sd, 3), M.fract(110, 1 + sd, 3)
    U = np.zeros_like(x); on = np.zeros_like(x)
    for g in plates:
        X, Y, Z, h = ring(g, hit, wave, size); m = M.inside(g) > .5; U[m] = map_coordinates(Z, [(y[m] - Y[0]) / h, (x[m] - X[0]) / h], order=1, mode="nearest"); on[m] = 1
    gy, gx = np.gradient(gaussian_filter(U, 3)); al_ = np.arctan2(gy, gx) + np.pi / 2; rest = 1 + .35 * low + .25 * mid; u = np.abs(U) / np.clip(rest, .35, 1.8); al = unary_union(plates).intersection(pa)
    for k, (t, a, l, turn) in enumerate(((1.0 * np.exp(-(u / broad) ** 1.6) * (.80 + .15 * fine), al_ + .35 * mid, (5, 30), .35), (1.0 * np.exp(-(u / fine_) ** 1.3) * (.75 + .3 * fine) + .10 * np.exp(-(u / broad) ** 2), al_ + .8 * M.noise(6, 33 + sd), (1.5, 11), .7))): S += clip(lay(np.clip(t, 0, 1) * on * (t > .06), a, w[k], C[k], 400000, l, turn, 60 + k + sd), al.buffer(-w[k] * .4))
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .15), size, boxes
def n1():
    z = (420., 594.); g = [q.buffer(-3) for q in cells(60, z, 8)]; return note(g, z, (185, 225), boxes=((60, 60), (170, 330), (220, 190)))
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__" and sys.argv[1] != "cells": [go(n) for n in sys.argv[1:]]
