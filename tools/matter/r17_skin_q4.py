"A covering seen only by its grain. Evenly spaced lines through a field of directions that jumps at a parting and relaxes away from it."
from r17_skin_lib import *
import sys, numba as nb
@nb.njit(cache=True)
def comb(T, M, g, sep, stop, step, least, seeds, vary=0., cap=4000):
    """Lines through angle field T [y, x] where M > 0 (regions by number; a line stays in its region). sep: distance to start, stop: share of sep at which a line ends."""
    np.random.seed(7); ny, nx = T.shape; cs = sep; cy, cx = int(ny * g / cs) + 2, int(nx * g / cs) + 2; K = 24; cnt = np.zeros((cy, cx), nb.int32); cell = np.zeros((cy, cx, K, 3)); lines = []; idn = 0
    def ang(x, y):
        fx, fy = x / g, y / g; i, j = int(fx), int(fy)
        if i < 0 or j < 0 or i >= nx - 1 or j >= ny - 1: return 0., 0
        a, b = fx - i, fy - j; r = M[int(fy + .5), int(fx + .5)]; c = s = 0.
        for dj in (0, 1):
            for di in (0, 1):
                if M[j + dj, i + di] == r: w = (a if di else 1 - a) * (b if dj else 1 - b) + 1e-9; c += w * np.cos(T[j + dj, i + di]); s += w * np.sin(T[j + dj, i + di])
        return np.arctan2(s, c), r
    def free(x, y, d, me, r):
        i, j = int(x / cs), int(y / cs)
        for b in range(max(0, j - 1), min(cy, j + 2)):
            for a in range(max(0, i - 1), min(cx, i + 2)):
                for k in range(min(cnt[b, a], K)):
                    if cell[b, a, k, 2] != me and (cell[b, a, k, 0] - x) ** 2 + (cell[b, a, k, 1] - y) ** 2 < d * d: return False
        return True
    q = [(seeds[i, 0], seeds[i, 1]) for i in range(len(seeds))]; h = 0
    while h < len(q):
        x0, y0 = q[h]; h += 1; a, r0 = ang(x0, y0)
        if r0 < 1 or not free(x0, y0, sep * .98, -1., r0): continue
        half = []; st = stop + vary * np.random.random() ** 1.5
        for sg in (-1., 1.):
            P = [(x0, y0)]; x, y = x0, y0
            for _ in range(cap):
                a, r = ang(x, y); xm, ym = x + sg * step / 2 * np.cos(a), y + sg * step / 2 * np.sin(a); a, r = ang(xm, ym)
                if r != r0: break
                x, y = x + sg * step * np.cos(a), y + sg * step * np.sin(a); a, r = ang(x, y)
                if r != r0 or not free(x, y, sep * st, -1., r0): break
                P.append((x, y))
            half.append(P)
        L_ = half[0][::-1] + half[1][1:]
        if (len(L_) - 1) * step < least: continue
        arr = np.array(L_); lines.append(arr); idn += 1
        for k in range(len(arr)):
            i, j = int(arr[k, 0] / cs), int(arr[k, 1] / cs)
            if cnt[j, i] < K: cell[j, i, cnt[j, i], 0] = arr[k, 0]; cell[j, i, cnt[j, i], 1] = arr[k, 1]; cell[j, i, cnt[j, i], 2] = idn; cnt[j, i] += 1
            if k % 3 == 0:
                a, r = ang(arr[k, 0], arr[k, 1])
                for sg in (-1., 1.): q.append((arr[k, 0] - sg * sep * 1.001 * np.sin(a), arr[k, 1] + sg * sep * 1.001 * np.cos(a)))
    return lines
def grid(size, g=1.): y, x = np.mgrid[0:size[1] + g:g, 0:size[0] + g:g]; return x, y
def t1():
    from scipy.spatial import cKDTree
    sz = (420, 594); x, y = grid(sz); s = curve((262, -30), (300, 90), (236, 210), (118, 300), (110, 410), (208, 500), (250, 640)); d, i = cKDTree(s).query(np.c_[x.ravel(), y.ravel()]); u = i / len(s)
    n = normal(s); t = np.gradient(s, axis=0); side = np.sum((np.c_[x.ravel(), y.ravel()] - s[i]) * n[i], 1) > 0; th = np.unwrap(np.arctan2(t[:, 1], t[:, 0])); th = gaussian_filter1d(th, 60)
    turn = np.radians(78) * np.sin(np.pi * np.clip((u - .1) / .82, 0, 1)) ** .8; base = np.radians(80) + (th[i] - np.radians(80)) * np.exp(-d / 150)
    T = np.where(side, base - .0 * turn, base - turn * np.exp(-(d / 75) ** 1.3)).reshape(x.shape)
    hide = shapely.Polygon(curve((60, 20), (380, 34), (392, 230), (350, 420), (372, 560), (190, 574), (40, 540), (58, 330), (26, 160), (60, 20))).buffer(0)
    op = body(s, 13 * np.exp(-((np.linspace(0, 1, len(s)) - .55) / .09) ** 2) + .01).buffer(0)
    M = np.where(side.reshape(x.shape), 1, 2) * shapely.contains_xy(hide.difference(op), x, y)
    ln = comb(T, M, 1., 1.35, .62, .5, 7., np.c_[s[::20] + n[::20] * 3][::-1]); print(len(ln))
    S = L.crop([line(p, .5, K) for p in ln], (12, 12, 396, 570)); return S, [(60, 260, 130, 110), (220, 60, 110, 90)], sz
def relax(M, fix, val, base, k):
    "Direction as something that diffuses: fixed cells hold val, the rest settles between neighbours of the same region with a weak pull k to base."
    import scipy.sparse as sp; from scipy.sparse.linalg import spsolve
    ny, nx = M.shape; I = np.arange(ny * nx).reshape(ny, nx); R, Q, V = [], [], []; dg = np.full(ny * nx, k)
    for a, b in ((I[:-1], I[1:]), (I[:, :-1], I[:, 1:])):
        a, b = a.ravel(), b.ravel(); ok = M.ravel()[a] == M.ravel()[b]; a, b = a[ok], b[ok]; R += [a, b]; Q += [b, a]; V += [-np.ones(len(a))] * 2; np.add.at(dg, a, 1); np.add.at(dg, b, 1)
    f = fix.ravel(); dg = dg + f * 1e5; m = sp.csc_matrix((np.concatenate(V + [dg]), (np.concatenate(R + [I.ravel()]), np.concatenate(Q + [I.ravel()]))), shape=(ny * nx,) * 2); from scipy.sparse.linalg import splu; lu = splu(m)
    return np.arctan2(*[lu.solve(k * fn(base).ravel() + f * 1e5 * fn(val).ravel()).reshape(ny, nx) for fn in (np.sin, np.cos)])
def parting(s, x, y, turn, wide, hide, lamb, base):
    "s: the parting; turn(u): how far the grain springs off on its right; wide(u): half-width of the opening."
    from scipy.spatial import cKDTree
    d, i = cKDTree(s).query(np.c_[x.ravel(), y.ravel()]); w = np.linspace(0, 1, len(s)); u = w[i]; n = normal(s); t = np.gradient(s, axis=0); side = np.sum((np.c_[x.ravel(), y.ravel()] - s[i]) * n[i], 1) > 0
    th = gaussian_filter1d(np.unwrap(np.arctan2(t[:, 1], t[:, 0])), 30)[i]; op = body(s, wide(w) + .01); inh = shapely.contains_xy(hide, x, y); sh = x.shape
    M = np.where(side, 1, 2).reshape(sh); d = d.reshape(sh); val = np.where(side, th, th - turn(u)).reshape(sh); fix = d < np.maximum(2., wide(u).reshape(sh) + 2); T = relax(M, fix, val, np.full(sh, base), 1 / lamb ** 2)
    return T, M * (inh & ~shapely.contains_xy(op, x, y)), op, n
def t2():
    sz = (420, 594); x, y = grid(sz); s = curve((330, -40), (330, 90), (222, 190), (112, 280), (126, 400), (262, 476), (300, 650))
    hide = shapely.Polygon(np.vstack([[(74, 26), (404, 8)], curve((404, 8), (392, 180), (330, 330), (352, 470), (300, 566)), [(66, 582)], [(20, 300)]])).buffer(0)
    T, M, op, n = parting(s, x, y, lambda u: np.radians(84) * np.sin(np.pi * np.clip((u - .12) / .8, 0, 1)) ** .7, lambda u: 19 * np.exp(-((u - .53) / .105) ** 2), hide, 110, np.radians(84))
    ln = comb(T, M, 1., 1.3, .62, .5, 7., np.c_[s[::20] + n[::20] * 3][::-1]); S = [line(p, .5, K) for p in ln]
    a, z = A([10, 418]), A([412, 236]); b = shapely.LineString([a, z]).buffer(6, cap_style="flat"); see = b.difference(hide.buffer(1.2)).union(b.intersection(op.buffer(-1.2)).intersection(hide)); S += [q for g in shapely.get_parts(see) if g.area > 20 for q in full(g, 1., K, np.arctan2(*(z - a)[::-1]))]
    S = [s for s in S if len(s['p']) > 1]; return L.crop(S, (10, 10, 400, 574)), [(70, 250, 130, 130), (220, 100, 130, 110)], sz
def t3():
    sz = (420, 594); x, y = grid(sz); s = curve((330, -40), (330, 90), (222, 190), (112, 280), (126, 400), (250, 470), (262, 650))
    hide = shapely.Polygon([(58, 30), (396, 12), (352, 590), (78, 590)])
    T, M, op, n = parting(s, x, y, lambda u: np.radians(84) * np.sin(np.pi * np.clip((u - .12) / .8, 0, 1)) ** .7, lambda u: 19 * np.exp(-((u - .53) / .105) ** 2), hide, 110, np.radians(84))
    ln = comb(T, M, 1., 1.3, .62, .5, 7., np.c_[s[::20] + n[::20] * 3][::-1], .3); g = np.random.default_rng(5)
    foot = lambda q: 566 - 74 * g.random() ** 1.6 * (.25 + .75 * np.clip((q[:, 0].mean() - 60) / 220, 0, 1)); ln = [q[q[:, 1] < foot(q)] for q in ln]; S = [line(q, .5, K) for q in ln if len(q) > 12]
    a, z = A([14, 424]), A([406, 246]); b = shapely.LineString([a, z]).buffer(6, cap_style="flat"); see = b.difference(hide.buffer(1.2)).union(b.intersection(op.buffer(-1.2)).intersection(hide)); S += [q for g in shapely.get_parts(see) if g.area > 20 for q in full(g, 1., K, np.arctan2(*(z - a)[::-1]))]
    S = [s for s in S if len(s['p']) > 1]; return L.crop(S, (10, 10, 400, 574)), [(70, 250, 130, 130), (220, 100, 130, 110)], sz
def t4():
    sz = (420, 594); x, y = grid(sz); s = curve((330, -40), (330, 90), (222, 190), (112, 280), (126, 400), (250, 470), (262, 650))
    hide = shapely.Polygon([(58, 30), (396, 12), (352, 590), (78, 590)])
    T, M, op, n = parting(s, x, y, lambda u: np.radians(84) * np.sin(np.pi * np.clip((u - .12) / .8, 0, 1)) ** .7, lambda u: 19 * np.exp(-((u - .53) / .105) ** 2), hide, 110, np.radians(84))
    ln = comb(T, M, 1., 1.3, .62, .5, 7., np.c_[s[::20] + n[::20] * 3][::-1], .3); g = np.random.default_rng(5)
    foot = lambda q: 566 - 74 * g.random() ** 1.6 * (.25 + .75 * np.clip((q[:, 0].mean() - 60) / 220, 0, 1)); ln = [q[q[:, 1] < foot(q)] for q in ln]; S = [line(q, .5, K) for q in ln if len(q) > 12]
    a, z = A([14, 424]), A([406, 246]); b = shapely.LineString([a, z]).buffer(6, cap_style="flat"); see = b.difference(hide.buffer(1.2)).union(b.intersection(op.buffer(-1.2)).intersection(hide)); S += [q for g in shapely.get_parts(see) if g.area > 20 for q in full(g, 1., K, np.arctan2(*(z - a)[::-1]))]
    d = (z - a) / np.hypot(*(z - a)); m = A([-d[1], d[0]]); S = [s for s in S if len(s['p']) > 1]; left = [s for s in S if s['w'] == 1. and s['p'][:, 0].max() < 74]; S = [s for s in S if not any(s is q for q in left)]
    bar = [dict(p=A([a + m * v + d * (g.random() ** 2.2 * 34), z + m * v]), w=1., c=K) for v in np.arange(-5.5, 5.6, .92)]; S += [q for q in outside(bar, hide.buffer(1.2)) if q['p'][:, 0].max() < 74]; return L.crop(S, (10, 10, 400, 574)), [(70, 250, 130, 130), (220, 100, 130, 110)], sz
def t5():
    sz = (420, 594); x, y = grid(sz); s = curve((330, -40), (330, 90), (222, 190), (112, 280), (126, 400), (250, 470), (262, 650))
    hide = shapely.Polygon([(58, 30), (396, 12), (352, 590), (78, 590)])
    T, M, op, n = parting(s, x, y, lambda u: np.radians(84) * np.sin(np.pi * np.clip((u - .12) / .8, 0, 1)) ** .7, lambda u: 19 * np.exp(-((u - .53) / .105) ** 2), hide, 110, np.radians(84))
    ln = comb(T, M, 1., 1.3, .62, .5, 7., np.c_[s[::20] + n[::20] * 3][::-1], .3); g = np.random.default_rng(5)
    foot = lambda q: 566 - 74 * g.random() ** 1.6 * (.25 + .75 * np.clip((q[:, 0].mean() - 60) / 220, 0, 1)); ln = [q[q[:, 1] < foot(q)] for q in ln]; S = [line(q, .5, K) for q in ln if len(q) > 12]
    a, z = A([14, 424]), A([406, 246])
    d = (z - a) / np.hypot(*(z - a)); m = A([-d[1], d[0]]); S = [s for s in S if len(s['p']) > 1];
    bar = [dict(p=A([a + m * v + d * (g.random() ** 2.2 * 34), z + m * v]), w=1., c=K) for v in np.arange(-5.5, 5.6, .92)]; S += outside(bar, hide.buffer(1.2)) + inside(inside(bar, hide), op.buffer(-1.2))
    S = [s for s in S if len(s['p']) > 1]; return L.crop(S, (10, 10, 400, 574)), [(70, 250, 130, 130), (220, 100, 130, 110)], sz
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(show("q4-" + n, r[0], T, *([r[2]] if len(r) > 2 else []), boxes=r[1]))
