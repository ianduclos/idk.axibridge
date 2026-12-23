"""R15 DEBT, probe a: a pen is only down or up; what it failed to draw it owes.

    down = owe(D, may, inks, h, ...)    rows of a sheet, one after the other. D[j, i, c] what each spot should get (absorbance, or plain mm of ink per mm),
                                        may[p, j, i] whether pen p may be down there, inks[p, c] what pen p gives per mm. Returns down[p, j, i] and the debt left.
    S = strokes(down[p], P, colour, w)  P[j, i] the places of the samples
Sigma-delta: debt grows with the demand and shrinks with the ink. A pen lands when what it could pay is more than `h` mm, and lifts when that is gone,
so a stroke and a lift both have a least length without any rule for them. Round ends are ink too: every landing pays `cap` mm at once.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, numba as nb, shapely
import r14_lib as L
A = np.array; T = "r15-debt"; rgb = L.RP.rgb
absorb = lambda c: -np.log(np.clip(rgb(c), .03, .985) / rgb("#FFFCF0"))

@nb.njit(cache=True)
def owe(D, may, inks, h, ds, cap, e0, down_on=0., most=1e9, back=False, gap=0.):
    """down_on: share of the debt handed to the next row per mm. most: a debt above this is written off (bankrupt), in mm.
    back: every second row is drawn from the other end. gap: least lift in mm."""
    P, (J, I, C) = len(inks), D.shape; out = np.zeros((P, J, I), np.bool_); left = np.zeros((J, I, C)); pas = np.zeros((I, C)); n2 = np.zeros(P)
    for p in range(P): n2[p] = (inks[p] ** 2).sum()
    for j in range(J):
        e = e0[j].copy(); on = np.zeros(P, np.bool_); up = np.full(P, 1e9); nxt = np.zeros((I, C))
        for ii in range(I):
            i = I - 1 - ii if back and j % 2 else ii
            for c in range(C):
                e[c] += D[j, i, c] * ds + pas[i, c]; g = e[c] * down_on * ds; e[c] -= g; nxt[i, c] = g
            for p in range(P):
                x = 0.
                for c in range(C): x += e[c] * inks[p, c]
                x /= n2[p]
                if x > most:
                    for c in range(C): e[c] = 0.
                if on[p] and (x <= 0 or not may[p, j, i]): on[p] = False; up[p] = 0.
                elif not on[p] and x > h[p] and may[p, j, i] and up[p] >= gap:
                    on[p] = True
                    for c in range(C): e[c] -= cap[p] * inks[p, c]
                if on[p]:
                    for c in range(C): e[c] -= ds * inks[p, c]
                    out[p, j, i] = True
                else: up[p] += ds
            left[j, i] = e
        pas = nxt
    return out, left

def rows(box, pitch, ds=.1, slope=0.):
    x, y = np.arange(box[0], box[0] + box[2], ds), np.arange(box[1], box[1] + box[3], pitch); X, Y = np.meshgrid(x, y); return np.stack([X, Y + slope * (X - box[0])], 2)
def strokes(d, P, c, w, tol=.01):
    out = []
    for j in range(len(d)):
        k = np.flatnonzero(np.diff(np.r_[0, d[j].astype(int), 0]))
        for a, b in zip(k[::2], k[1::2]):
            q = P[j, a:max(b, a + 2)]; q = q if len(q) > 1 else P[j, a - 1:a + 1]
            out.append(dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(q), tol)), w=w, c=c))
    return out
def inside(poly, P): return shapely.contains_xy(poly, P[..., 0], P[..., 1])
def show(name, S, size=L.A2, boxes=()):
    f = L.look(name, S, T, size); fs = [f]
    from PIL import Image
    for i, b in enumerate(boxes):
        near = [s for s in S if (s["p"].max(0) > [b[0] - 4, b[1] - 4]).all() and (s["p"].min(0) < [b[0] + b[2] + 4, b[1] + b[3] + 4]).all()]
        if near: g = L.OUT / T / "work" / f"{name}-{i}.jpg"; L.paint(near, size, 14, b).save(g, quality=88); fs.append(g)
    ims = [Image.open(x) for x in fs]; ims[0].thumbnail((1500, 1500), Image.LANCZOS); a = ims[0]
    for im in ims[1:]: im.thumbnail((900, 900), Image.LANCZOS)
    W = a.width + (max(x.width for x in ims[1:]) + 10 if ims[1:] else 0); H = max(a.height, sum(x.height + 10 for x in ims[1:])); Z = Image.new("RGB", (W, H), "#888"); Z.paste(a, (0, 0)); y = 0
    for x in ims[1:]: Z.paste(x, (a.width + 10, y)); y += x.height + 10
    Z.save(L.OUT / T / "work" / f"{name}-all.jpg", quality=88)
def keep(name, S, why, size=L.A2): L.save(name, S, why, T, size)
