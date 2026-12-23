"Steel plates, ground, touching at points; a torch at one place. Colour is how hot it got."
from r18_cover_3 import *
from r17_cover_t4 import cells
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
from shapely import affinity as AFF
def push_to(g, others, d, bite=1.6):
    "Move a plate along d until it just bites into one of the others."
    d = A(d, float) / np.hypot(*d); O = unary_union(others); lo, hi = 0., None
    for s in np.arange(0, 500, 4.):
        if AFF.translate(g, *(d * s)).distance(O) <= 0: hi = s; break
    if hi is None: return g
    lo = max(0, hi - 4.)
    for _ in range(12): m = (lo + hi) / 2; lo, hi = (lo, m) if AFF.translate(g, *(d * m)).distance(O) <= 0 else (m, hi)
    return AFF.translate(g, *(d * (hi + bite)))
def heat(M, plates, spots, loss, h=2.):
    "Steady heat in the plates (nothing in the air), lost slowly everywhere; it crosses from plate to plate only where they bite."
    k = int(h / H); x, y = M.x[k // 2::k, k // 2::k], M.y[k // 2::k, k // 2::k]; U = unary_union(plates); shapely.prepare(U); on = shapely.contains_xy(U, x, y); n = on.sum(); I = -np.ones(on.shape, int); I[on] = np.arange(n); r, c = [], []
    for dj, di in ((0, 1), (1, 0)):
        a, b = I[:I.shape[0] - dj, :I.shape[1] - di], I[dj:, di:]; w = (a >= 0) & (b >= 0); r += [a[w], b[w]]; c += [b[w], a[w]]
    r, c = np.concatenate(r), np.concatenate(c); W = sp.csr_matrix((np.ones(len(r)), (r, c)), (n, n)); q = np.zeros(n)
    for sx, sy, p in spots: d = np.hypot(x[on] - sx, y[on] - sy); q[np.argsort(d)[:14]] += p
    L_ = sp.diags(np.asarray(W.sum(1)).ravel() + (h / loss) ** 2) - W; t = spsolve(L_.tocsc(), q); F = np.zeros(on.shape); F[on] = t
    for _ in range(3): f = _gf0(F, 1.); m = _gf0(on.astype(float), 1.); F = np.where(on, F, f / np.maximum(m, 1e-6))
    return map_coordinates(F, [M.y / h - .5, M.x / h - .5], order=1, mode="nearest")
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
def grind(M, seed, step=70):
    "Directions of a disc grinder: patches, each swung round its own far point."
    c, i, o, n = cells(M, step, seed, 9, 1.); r = np.random.default_rng(seed); an, R = r.uniform(0, 2 * np.pi, n)[i], r.uniform(1.25 * step, 2.3 * step, n)[i]; return np.arctan2(o[..., 1] - R * np.sin(an), o[..., 0] - R * np.cos(an)) + np.pi / 2, c, r.uniform(-1, 1, n)[i]
def layout():
    big = thing(687, 560, 200, (478, 56)); two = push_to(thing(765, 390, 10, (-80, 112)), [big], (1, 0)); three = push_to(thing(529, 236, 100, (88, 560)), [two], (.1, -1)); four = push_to(thing(552, 236, 118, (-60, 262)), [big], (1, .02)); bar = push_to(Polygon([(104, 700), (640, 634), (640, 646), (104, 712)]), [big], (0, -1), 1.4); nail = push_to(thing(583, 34, 40, (212, 420)), [bar], (.05, 1)) if 0 else push_to(thing(583, 36, 200, (268, 120)), [four, bar, three], (0, 1))
    return [big, two, three, four, bar, nail]
def b(plan=False, size=(594, 420), PENS=(("#D2BE82", 1.5), ("#8C9698", .7), ("#84466A", .7), ("#466C8E", .7)), spots=((240, 84, 1.), (118, 262, .55)), loss=84.):
    P = layout(); M = Mat(size, 10.); T = heat(M, P, spots, loss); U = unary_union(P); shapely.prepare(U); on = shapely.contains_xy(U, M.x, M.y); de = np.min([np.abs(_edt(shapely.contains_xy(g, M.x, M.y)) * H - 0) + 1e3 * ~shapely.contains_xy(g, M.x, M.y) for g in P], 0); g1, c1, r1 = grind(M, 8, 150); g2, c2, r2 = grind(M, 27, 105)
    bar_ = shapely.contains_xy(P[4], M.x, M.y); g1 = np.where(bar_, np.arctan2(-66, 536) + .02, g1); g2 = np.where(bar_, np.arctan2(-66, 536) - .02, g2)
    lt = np.log(np.maximum(T, 1e-9) / np.quantile(T[on], .995)) / np.log(10) + .16 * M.fract(30, 7, 4) + .1 * M.noise(1., 71, across=30, angle=.6) + .05 * M.fract(3, 72, 2); print("log heat, quantiles:", np.quantile(lt[on], [.02, .1, .25, .5, .75, .9, .98]).round(2))
    q = np.interp(lt, np.quantile(lt[on], [0, .12, .4, .62, .8, .93, 1]), [0, .9, 2.1, 3., 3.9, 4.6, 5.3]) * .6 + .4 * np.interp(lt, [lt[on].min(), 0], [0, 5.3])       # 0 cold .. 5 burnt
    bump = lambda c, w: np.exp(-((q - c) / w) ** 2); ins = lambda w: on & (de > .52 * w + .2); gl = .5 + .5 * np.tanh(1.4 * M.fract(7, 61, 3))
    am = [.8 * bump(1.7, .95) + .5 * bump(2.9, .7) + .3 * bump(.4, .5), .26 + .5 * sig((1.2 - q) / .3) + .5 * sig((q - 4.6) / .25) + .3 * gl * bump(2.2, 1.), .85 * bump(3.1, .85) * (.6 + .5 * gl), .82 * bump(4.05, .85) * (.6 + .5 * gl) + .16 * bump(4.9, .6)]
    am = [np.where(bar_, x * 1.15, x * .95) * (1 - .6 * np.exp(-((M.x - 168) ** 2 + (M.y - 290) ** 2) / 30)) for x in am]; am[1] = np.where(bar_, np.maximum(am[1], .62), am[1])
    S = []
    for i, ((c, w), lg, a, k) in enumerate(zip(PENS, ((30, 120), (26, 110), (20, 90), (20, 90)), (g1, g2, g2, g1), (1, 2, 3, 4))): S += lay(am[i] * ins(w) * M.on, a, w, c, 260000, lg, .05, k)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
def streaks_(M, a): n = M.noise(1.2, 71); u = gaussian_filter1d(n, 1, axis=0); return u / u.std()
if __name__ == "__main__" and "plan" in sys.argv: P = layout(); [print(i, [round(v) for v in g.bounds]) for i, g in enumerate(P)]; L18.plain("5", [g.intersection(rect(9, 9, 585, 411)) for g in P], T8, (594, 420))

if __name__ == "__main__" and "b" in sys.argv: S, z = b(); n_ = sum(L18.RP.passes(S, z, 4, blot=0.).values()); jj, ii = np.nonzero(n_ > 10.5); print('over 10 at', sorted({(int(a / 4), int(b_ / 4)) for a, b_ in zip(ii, jj)})[:12]); look("5b", S, z, [(205, 60), (260, 250), (110, 130)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = b(); L18.save("a04-heat-through-the-points", S, "Ground steel plates touch only at points; a torch was held to one joint. The colours are how hot each part became: the heat has to squeeze through the contacts, runs down the hook and has only just reached the straight bar.", T8, z)
