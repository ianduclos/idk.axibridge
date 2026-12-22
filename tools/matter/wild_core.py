"""Wrong paper: unseen cuts, each glued to a partner cut elsewhere on the sheet."""
import numpy as np
from numba import njit

def sim(a, b, mirror=False):
    """2x3 similarity taking segment a (2x2) to b; mirror flips across b's axis."""
    za, zb = a[1] - a[0], b[1] - b[0]
    sa = complex(*za); sb = complex(*zb)
    if mirror:
        m = sb / sa.conjugate()
        L = np.array([[m.real, m.imag], [m.imag, -m.real]])
    else:
        m = sb / sa
        L = np.array([[m.real, -m.imag], [m.imag, m.real]])
    return np.c_[L, b[0] - L @ a[0]]

def ap(M, p):
    return np.asarray(p, float) @ M[:, :2].T + M[:, 2]

def inv(M):
    L = np.linalg.inv(M[:, :2])
    return np.c_[L, -L @ M[:, 2]]

class Paper:
    """glue(shape, M): cut `shape` (polyline) is glued to its image under M."""
    def __init__(s): s.seg, s.map, s.walls = [], [], []
    def glue(s, shape, M):
        shape = np.asarray(shape, float); im = ap(M, shape); k = len(s.map)
        s.map += [M, inv(M)]; s.walls += [shape, im]
        for q, i in ((shape, k), (im, k + 1)):
            for a, b in zip(q[:-1], q[1:]): s.seg.append((*a, *b, i))
        return im
    def arrays(s):
        if not s.seg: return np.zeros((1, 5)) + 1e6, np.zeros((1, 2, 3))
        return np.array(s.seg, float), np.array(s.map, float)

@njit(cache=True)
def hit(seg, x0, y0, x1, y1):
    best, bi = 2.0, -1
    dx, dy = x1 - x0, y1 - y0
    for i in range(len(seg)):
        ax, ay, bx, by = seg[i, 0], seg[i, 1], seg[i, 2], seg[i, 3]
        ex, ey = bx - ax, by - ay
        d = dx * ey - dy * ex
        if abs(d) < 1e-15: continue
        t = ((ax - x0) * ey - (ay - y0) * ex) / d
        u = ((ax - x0) * dy - (ay - y0) * dx) / d
        if 1e-9 < t <= 1 and 0 <= u <= 1 and t < best: best, bi = t, i
    return best, bi

@njit(cache=True)
def walk(seg, maps, x, y, steps, W, H, smin, smax, maxjump):
    """steps: local displacements. Returns points, stroke ids, scales. The frame (F) is
    what the cuts change; the program is never touched."""
    n = len(steps); cap = n * 2 + 4 * maxjump + 8
    P = np.empty((cap, 2)); S = np.empty(cap, np.int64); C = np.empty(cap); T = np.empty(cap)
    a, b, c, d = 1.0, 0.0, 0.0, 1.0
    k = 0; sid = 0; nj = 0
    P[0, 0] = x; P[0, 1] = y; S[0] = 0; C[0] = 1; T[0] = 0; k = 1
    for i in range(n):
        ux, uy = steps[i, 0], steps[i, 1]
        rem = 1.0
        for _ in range(12):
            nx = x + (a * ux + b * uy) * rem; ny = y + (c * ux + d * uy) * rem
            t, h = hit(seg, x, y, nx, ny)
            if h < 0:
                x, y = nx, ny; break
            x += (nx - x) * t; y += (ny - y) * t
            sc = np.sqrt(abs(a * d - b * c)) * np.sign(a * d - b * c)
            P[k, 0] = x; P[k, 1] = y; S[k] = sid; C[k] = sc; T[k] = i; k += 1
            M = maps[int(seg[h, 4])]
            x, y = M[0, 0] * x + M[0, 1] * y + M[0, 2], M[1, 0] * x + M[1, 1] * y + M[1, 2]
            a, c = M[0, 0] * a + M[0, 1] * c, M[1, 0] * a + M[1, 1] * c
            b, d = M[0, 0] * b + M[0, 1] * d, M[1, 0] * b + M[1, 1] * d
            rem *= 1 - t; sid += 1; nj += 1
            vx, vy = a * ux + b * uy, c * ux + d * uy
            q = 1e-7 / (np.sqrt(vx * vx + vy * vy) + 1e-12)
            sc = np.sqrt(abs(a * d - b * c)) * np.sign(a * d - b * c)
            P[k, 0] = x; P[k, 1] = y; S[k] = sid; C[k] = sc; T[k] = i; k += 1
            x += vx * q; y += vy * q
            if nj >= maxjump or abs(sc) < smin or abs(sc) > smax: return P[:k], S[:k], C[:k], T[:k]
        if x < 0 or y < 0 or x > W or y > H: break
        P[k, 0] = x; P[k, 1] = y; S[k] = sid; C[k] = np.sqrt(abs(a * d - b * c)) * np.sign(a * d - b * c); T[k] = i; k += 1
    return P[:k], S[:k], C[:k], T[:k]

def run(paper, start, steps, size, w=.4, c=None, smin=.03, smax=6, maxjump=400, wmin=.15, wmax=4, wpow=1., back=None):
    """back: colour of a line while it is the wrong way round (mirrored), i.e. on the back"""
    seg, maps = paper.arrays()
    P, S, C, T = walk(seg, maps, float(start[0]), float(start[1]), np.asarray(steps, float), size[0], size[1], smin, smax, maxjump)
    out = []
    for i in range(S.max() + 1):
        m = S == i
        if m.sum() < 2: continue
        s = {"p": P[m], "w": float(np.clip(w * abs(C[m][-1]) ** wpow, wmin, wmax))}
        if c: s["c"] = c
        if back and C[m][-1] < 0: s["c"] = back
        out.append(s)
    return out

def straight(L, ang, ds=1.):
    n = int(L / ds); return np.tile([np.cos(ang) * ds, np.sin(ang) * ds], (n, 1))

def turtle(k, ds, h0=0.):
    h = h0 + np.cumsum(np.asarray(k) * ds); return np.c_[np.cos(h), np.sin(h)] * ds

def seg(x, y, L, ang):
    d = np.array([np.cos(ang), np.sin(ang)]) * L / 2; return np.array([[x, y] - d, [x, y] + d])
