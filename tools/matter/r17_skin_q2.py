"""A membrane, ink inside, two leaks. The cloth: thread i at v, sheet x = v + push(v, y). Solved on the thread grid, where fast-along and slow-across are the two axes."""
from r17_skin_lib import *
import sys, scipy.sparse as sp
from scipy.sparse.linalg import spsolve
from scipy.ndimage import map_coordinates
import shapely.affinity as F
SZ = (420, 594)
def seep(dom, walls, src, h=1., along_=30., across=1., k=1e-3, drift=0.):
    "Steady seepage on a grid [y, v]: dom may be entered, src is ink fed in, drift carries down. walls: label map, no passage where the label changes (0 = label free)."
    ny, nx = dom.shape; I = np.arange(ny * nx).reshape(ny, nx); D = sp.lil_matrix; rows_, cols_, val = [], [], []; diag = np.full(ny * nx, k)
    for a, b, wa, wb, c in ((I[:-1], I[1:], walls[:-1], walls[1:], along_), (I[:, :-1], I[:, 1:], walls[:, :-1], walls[:, 1:], across)):
        da = dom.ravel()[a.ravel()] & dom.ravel()[b.ravel()] & (wa.ravel() == wb.ravel()); a, b = a.ravel()[da], b.ravel()[da]; d = drift if c == along_ else 0.
        rows_ += [a, b]; cols_ += [b, a]; val += [np.full(len(a), -c), np.full(len(a), -c - d)]; np.add.at(diag, a, c + d); np.add.at(diag, b, c)
    M = sp.csc_matrix((np.concatenate(val + [diag]), (np.concatenate(rows_ + [I.ravel()]), np.concatenate(cols_ + [I.ravel()]))), shape=(ny * nx,) * 2)
    return spsolve(M, src.ravel().astype(float)).reshape(ny, nx)
class Cloth:
    def __init__(s, lumps, size=SZ, h=1.): s.l, s.size, s.h = lumps, size, h; s.v, s.y = np.arange(-60, size[0] + 60, h), np.arange(0, size[1], h); s.V, s.Y = np.meshgrid(s.v, s.y); s.X = s.x(s.V, s.Y)
    def x(s, v, y):
        o = np.array(v, float)
        for cx, cy, wx, wy, a in s.l: z = (v - cx) / wx; o = o + a * z * np.exp(-z * z / 2 - ((y - cy) / wy) ** 2 / 2)
        return o
    def mask(s, g): shapely.prepare(g); return shapely.contains_xy(g, s.X, s.Y)
    def draw(s, c, w, col, pitch, off=0., least=None, spread=.5, slow=25., seed=0, tail=.0, lo=9, box=None):
        "c: 0..1 how much ink; a thread is there while c is over its own patience."
        g = np.random.default_rng(seed); out = []; vs = np.arange(-50, s.size[0] + 50, pitch) + off; y = np.arange(lo, s.size[1] - lo, .4); least = least or 1.25 * w
        x = s.x(vs[:, None], y[None]); near = np.gradient(x, axis=0); rank = A([(bin(i & -i).count("0") - 1 if i else 8) for i in range(len(vs))]).clip(0, 4)
        for i, v in enumerate(vs):
            u = map_coordinates(c, [y / s.h, np.full(len(y), (v - s.v[0]) / s.h)], order=1, mode="nearest"); z = gaussian_filter1d(g.normal(size=len(y)), slow / .4) * np.sqrt(slow / .4 * 3.5)
            on = (u > .02 + spread * g.random() ** 1.4 * (1 - rank[i] / 6) + .05 * z * min(1, 1)) & (u > .03) & (near[i] * 2 ** min(rank[i], 3) > least) & (x[i] > lo) & (x[i] < s.size[0] - lo)
            if tail: on |= (u > .02) & (np.sin(y / (1.2 + 9 * u) + 9 * g.random()) > 1 - tail * u)
            e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); out += [line(np.c_[x[i][a:b], y[a:b]], w, col) for a, b in zip(e[::2], e[1::2]) if b - a > 4]
        return out
def lg(u, dec): return np.clip(1 + np.log10(np.maximum(u / u.max(), 1e-12)) / dec, 0, 1)
def t1():
    C = Cloth([(170, 210, 70, 120, 34), (300, 430, 45, 70, -22), (90, 470, 60, 80, 18)])
    p = curve((470, -30), (330, 90), (170, 190), (180, 330), (300, 420), (330, 520)); u = along(p) / along(p)[-1]
    from scipy.interpolate import PchipInterpolator as PI
    r = PI([0, .2, .42, .62, .8, .93, 1], [40, 46, 112, 48, 26, 40, 8])(u); m = body(p, r)
    leak = unary_union([shapely.Point(118, 306).buffer(17), shapely.Point(226, 352).buffer(4)]); bar = F.rotate(shapely.box(20, 468, 236, 486), 5)
    dom = ~C.mask(bar); inside_ = C.mask(m); lab = np.where(C.mask(leak), 0, np.where(inside_, 1, 2)); L2 = lab.copy()
    # walls act between 1 and 2 only: give the leak both neighbours
    lab = np.where(lab == 0, -1, lab)
    s0 = C.mask(shapely.Point(250, 110).buffer(26)); U = seep2(dom, lab, s0, 25, 1., .0007, 1.2); W = seep2(dom, lab, C.mask(shapely.Point(150, 230).buffer(30)), 40, .8, .00012, 1.)
    print("U", np.percentile(np.log10(U[inside_] / U.max() + 1e-12), [1, 25, 50, 75]), "W out", np.percentile(np.log10(W[~inside_ & dom] / W.max() + 1e-12), [50, 90, 99]))
    S = C.draw(lg(W, 2.6), .5, RED, 1.5, .4, seed=2, spread=.75) + C.draw(lg(U, 1.7), .7, K, 1., seed=1, spread=.8)
    return S, [(70, 270, 120, 90), (60, 440, 120, 70), (260, 380, 100, 90)], SZ
def seep2(dom, lab, src, a, c, k, d):
    "As seep, but -1 is open to every side."
    ny, nx = dom.shape; I = np.arange(ny * nx).reshape(ny, nx); R, Q, V = [], [], []; diag = np.full(ny * nx, k)
    for ia, ib, co, dr in ((I[:-1], I[1:], a, d), (I[:, :-1], I[:, 1:], c, 0.)):
        ia, ib = ia.ravel(), ib.ravel(); la, lb = lab.ravel()[ia], lab.ravel()[ib]; ok = dom.ravel()[ia] & dom.ravel()[ib] & ((la == lb) | (la < 0) | (lb < 0)); ia, ib = ia[ok], ib[ok]
        R += [ia, ib]; Q += [ib, ia]; V += [np.full(len(ia), -co), np.full(len(ia), -co - dr)]; np.add.at(diag, ia, co + dr); np.add.at(diag, ib, co)
    M = sp.csc_matrix((np.concatenate(V + [diag]), (np.concatenate(R + [I.ravel()]), np.concatenate(Q + [I.ravel()]))), shape=(ny * nx,) * 2); return np.maximum(spsolve(M, (src * dom).ravel().astype(float)).reshape(ny, nx), 0)
def t2():
    from scipy.interpolate import PchipInterpolator as PI
    C = Cloth([(120, 150, 80, 130, 30), (290, 330, 60, 90, -26), (200, 520, 70, 70, 16)])
    p = curve((60, 40), (210, 95), (345, 60), (372, 190), (250, 250), (110, 262), (80, 372), (200, 430), (330, 400)); u = along(p) / along(p)[-1]
    r = gaussian_filter1d(PI([0, .1, .22, .36, .5, .62, .76, .9, 1], [6, 34, 58, 22, 52, 34, 15, 40, 5])(u), 30); m = body(p, r)
    leak = unary_union([shapely.Point(238, 303).buffer(9)]); bar = F.rotate(shapely.box(150, 520, 392, 531), -4)
    dom = ~C.mask(bar); ins = C.mask(m); lab = np.where(C.mask(leak), -1, np.where(ins, 1, 2))
    U = seep2(dom, lab, ins, 12, .5, .0006, 1.6); W = seep2(dom, lab, ins & C.mask(shapely.Point(268, 250).buffer(40)), 60, .25, .00005, 1.4)
    print([np.percentile(np.log10(U[ins] / U.max()), q).round(2) for q in (5, 25, 50, 75, 95)], [np.percentile(np.log10(W[~ins & dom] / W.max() + 1e-12), q).round(2) for q in (50, 75, 90, 99)])
    S = C.draw(lg(W, 2.), .4, RED, 1.6, .4, seed=2, spread=.7) + C.draw(lg(U, 1.25), .7, K, .8, least=.76, seed=1, spread=.95, slow=12)
    return S, [(200, 270, 110, 90), (40, 380, 120, 80), (180, 480, 110, 70)], SZ
def t3():
    C = Cloth([(150, 230, 90, 140, 30), (330, 140, 60, 120, -24), (470, 260, 60, 90, 14)], L.A2)
    soft = curve((-70, 250), (30, 236), (96, 330), (190, 372), (262, 300), (246, 190), (300, 118), (372, 150)); stiff = A([(372, 150), (398, 262), (446, 254), (451, 281), (478, 277), (470, 232), (512, 225), (524, 292), (670, 268)])
    up = shapely.Polygon(np.vstack([soft, stiff, [(700, -50), (-100, -50)]])).buffer(0); print(up.geom_type, up.is_valid)
    leak = shapely.Point(222, 352).buffer(7); dom = C.Y < 419; ins = C.mask(up); lab = np.where(C.mask(leak), -1, np.where(ins, 1, 2)); room = A([1.])
    src = ins * (np.exp(-((C.X - 215) / 150) ** 2) + .8 * np.exp(-((C.X - 490) / 60) ** 2) + .12)
    U = seep2(dom, lab, src, 40, .4, .0012, 1.3); W = seep2(dom, lab, ins & C.mask(shapely.Point(215, 250).buffer(30)), 60, .15, .0001, 1.2)
    print([np.percentile(np.log10(U[ins] / U.max()), q).round(2) for q in (5, 25, 50, 75, 95)])
    S = C.draw(lg(W, 1.7) * (lab != 1), .4, RED, 1.4, .35, seed=2, spread=.8) + C.draw(lg(U, 1.7) * (lab == 1), .5, K, .7, least=.62, seed=1, spread=1., slow=30)
    return S, [(200, 290, 110, 90), (380, 200, 120, 100), (230, 90, 110, 80)]
def t4():
    C = Cloth([(150, 210, 100, 150, 44), (350, 120, 70, 130, -36), (500, 300, 60, 120, 22)], L.A2)
    soft = curve((-60, 60), (26, 120), (70, 270), (176, 376), (296, 306), (268, 176), (300, 74), (396, 92)); stiff = A([(396, 92), (424, 318), (486, 306), (478, 246), (512, 239), (519, 300), (680, 268)])
    up = shapely.Polygon(np.vstack([soft, stiff, [(700, -50), (-100, -50)]])).buffer(0)
    leak = shapely.Point(239, 358).buffer(4.5); dom = C.Y < 419; ins = C.mask(up); lab = np.where(C.mask(leak), -1, np.where(ins, 1, 2))
    src = ins * (np.exp(-((C.X - 190) / 95) ** 2) + .5 * np.exp(-((C.X - 465) / 50) ** 2) + .25 * np.exp(-((C.X - 340) / 60) ** 2) + .004)
    U = seep2(dom, lab, src, 60, .3, .0010, 1.7); W = seep2(dom, lab, ins & C.mask(shapely.Point(236, 300).buffer(30)), 60, .02, .00005, 1.2)
    print([np.percentile(np.log10(U[ins] / U.max()), q).round(2) for q in (5, 25, 50, 75, 95)])
    ink = np.clip(lg(U, 2.0) * 1.75 - .28, 0, 1); red = np.clip(lg(W / W[lab == 2].max(), 1.4) * 1.5, 0, 1)
    S = C.draw(red * (lab != 1), .4, RED, 1.2, .3, seed=2, spread=.9) + C.draw(ink * (lab == 1), .7, K, .8, least=.66, seed=3, spread=1., slow=30)
    return S, [(200, 290, 110, 90), (400, 220, 120, 100), (240, 60, 110, 80)]
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(show("q2-" + n, r[0], T, *( [r[2]] if len(r) > 2 else []), boxes=r[1]))
