"""q17: the starting sheet itself, edge a-solids-6b, drawn again for A2: the same solids, the same missing edges. Ink is let in at a few points and spreads until its measure is used up;
where the contour has a gap it runs out onto the paper. Each pen starts somewhere else and stops somewhere else, so the layers never agree. The lines of a fill are the places the ink reached at the same moment."""
from r14_solids_lib import *
import edge_solids as es
from numba import njit
from fill_e import dress
def solids6(seed=6, k=1.95):
    "the seed's own drawing at A2: strokes in mm (the original code, its own random numbers)"
    rng = np.random.default_rng(seed); size = [(300, 218), (218, 300), (260, 260)][seed % 3]; px = max(size) / 1500; W0, H0 = int(size[0] / px), int(size[1] / px); n = rng.integers(3, 7); maps = []
    for i in range(n):
        r = max(size) * rng.choice([.1, .2, .3, .42]) * rng.uniform(.8, 1.2); c = [size[0] * rng.uniform(.15, .85), size[1] * rng.uniform(.15, .85), 0]; P = es.solid(rng, c, r); maps.append(P.maps(W0, H0, px, rng.normal(size=2) * .3))
    yy, xx = np.mgrid[:H0, :W0] * px; G = {}
    for i in range(n):
        for j in range(i): a = rng.uniform(0, 6.28); g = (np.cos(a) * (xx - size[0] / 2) + np.sin(a) * (yy - size[1] / 2)) * rng.choice([0, 1]) + rng.normal() * 40; G[i, j] = g; G[j, i] = -g
    lab, D, N = es.compose(maps, lambda i, j: G[i, j]); ghosts = [int(rng.integers(1, n + 1))] if n > 3 else []; return [even(p * k) for p, o in es.strokes(lab, D, N, px, jump=1.2, ghosts=ghosts)], lab
def even(p):
    "the old contour is a pixel edge simplified to straight pieces: round it again, but leave its corners"
    q = resample(p, .4)
    if len(q) < 20: return p
    shut = np.hypot(*(q[0] - q[-1])) < .5; g = np.c_[tuple(gaussian_filter1d(q[:, i], 6, mode="wrap" if shut else "nearest") for i in (0, 1))]; f = np.c_[tuple(gaussian_filter1d(q[:, i], 1, mode="wrap" if shut else "nearest") for i in (0, 1))]
    a = np.clip((np.hypot(*(g - f).T) - .22) / .3, 0, 1); a = gaussian_filter1d(np.maximum(a, 0), 2)[:, None]; r = g * (1 - a) + f * a
    if not shut: r[0], r[-1] = q[0], q[-1]
    return thin(r, .01)
@njit(cache=True)
def eikonal(wall, F, sj, si, h, sweeps=60):
    "arrival time of ink from one point, F = how slowly it goes (fast sweeping, round the walls)"
    H_, W_ = wall.shape; T = np.full((H_, W_), 1e6); T[sj, si] = 0.
    for j in range(max(0, sj - 6), min(H_, sj + 7)):          # exact near the source, else the first rings are square
        for i in range(max(0, si - 6), min(W_, si + 7)):
            if not wall[j, i]: T[j, i] = F[sj, si] * h * np.sqrt((j - sj) ** 2. + (i - si) ** 2.)
    for k in range(sweeps):
        ch = 0.; ys = range(H_) if k % 4 in (0, 1) else range(H_ - 1, -1, -1); xs0 = k % 2 == 0
        for j in ys:
            for q in range(W_):
                i = q if xs0 else W_ - 1 - q
                if wall[j, i]: continue
                a = min(T[j, i - 1] if i > 0 else 1e6, T[j, i + 1] if i < W_ - 1 else 1e6); b = min(T[j - 1, i] if j > 0 else 1e6, T[j + 1, i] if j < H_ - 1 else 1e6); f = F[j, i] * h
                t = min(a, b) + f if abs(a - b) >= f else .5 * (a + b + np.sqrt(2 * f * f - (a - b) ** 2))
                if t < T[j, i] - 1e-6: ch = max(ch, T[j, i] - t); T[j, i] = t
        if ch < 1e-3 and k > 7: break
    return T
def ink_in(st, at, seed, uneven, px=.6):
    "arrival time on the lib's grid (PX), nan where the ink never comes"
    from scipy.ndimage import zoom, binary_dilation
    hh, ww = int(H / px), int(W / px); wall = np.zeros((hh, ww), bool)
    for p in st:
        i = np.round(resample(p, .2) / px).astype(int); k = (i[:, 0] >= 0) & (i[:, 1] >= 0) & (i[:, 0] < ww) & (i[:, 1] < hh); wall[i[k, 1], i[k, 0]] = True
    wall = binary_dilation(wall, np.ones((2, 2))); m = int(9 / px); wall[:m] = wall[-m:] = True; wall[:, :m] = wall[:, -m:] = True
    y, x = np.mgrid[:hh, :ww] * px; F = np.exp(uneven * nz(seed, 6, 5.)(x / W, y / H)); return eikonal(wall, F, int(at[1] / px), int(at[0] / px), px), wall, px
def rings(T, wall, px, vals, s=1.6):
    "where the ink stood at the given moments"
    from skimage.measure import find_contours
    ok = ~wall; o = []
    for v in vals:
        for q in find_contours(T, v, mask=ok & (T < 1e5)):
            if len(q) > 8: o.append(thin(np.c_[gaussian_filter1d(q[:, 1], s, mode="nearest"), gaussian_filter1d(q[:, 0], s, mode="nearest")] * px, .015))
    return o
def rays(T, wall, px, at, n, stop, step=.5):
    "the way single drops went: from the front back to the source"
    U = np.where(T < 1e5, T, np.nan); o = []; U = np.where(np.isnan(U), 1e4, U); gy, gx = np.gradient(U); front = [q for q in rings(T, wall, px, [stop], .5)]
    for q in front:
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
        for u in np.arange(1.5, d[-1], n):
            p = A([np.interp(u, d, q[:, 0]), np.interp(u, d, q[:, 1])]); L_ = [p.copy()]
            for _ in range(2500):
                g = A([map_coordinates(gx, [[p[1] / px], [p[0] / px]], order=1)[0], map_coordinates(gy, [[p[1] / px], [p[0] / px]], order=1)[0]]); k = np.hypot(*g)
                if not np.isfinite(k) or k < 1e-6 or k > 60: break
                p = p - g / k * step; L_.append(p.copy())
                if np.hypot(*(p - at)) < 9 + 13 * (len(o) % 3): break
            if len(L_) > 6: o.append(gaussian_filter1d(np.array(L_), 1.2, axis=0, mode="nearest"))
    return o
def q17():
    st, lab = solids6(); S = []
    T, w, h = ink_in(st, (185, 318), 1, .35); S += pen(rings(T, w, h, np.arange(3, 118, 5.4), 2.), 5., "#F4C73B")
    T, w, h = ink_in(st, (330, 215), 2, .5); S += pen(rings(T, w, h, np.arange(2, 150, 3.4)), 1.5, "#EC8E86")
    T, w, h = ink_in(st, (168, 205), 3, .3); S += pen(rings(T, w, h, np.arange(2, 210, 2.6)), .5, "#2A62A8")
    T, w, h = ink_in(st, (267, 372), 4, .2); S += pen(rings(T, w, h, np.arange(1.5, 60, 1.7)), .7, "#B7352A")
    T, w, h = ink_in(st, (120, 322), 5, .45); S += pen([dress(q, ACTS["crook"], 4.4, 3.4) for q in rings(T, w, h, np.arange(4, 124, 6.2)) if len(q) > 3 and np.hypot(*np.diff(q, axis=0).T).sum() > 14], .3, K)
    T, w, h = ink_in(st, (452, 296), 8, .25); S += pen(rings(T, w, h, np.arange(3, 97, 3.6)), .7, "#2F7D5B")     # this one starts outside and gets in where it can
    return L.crop(S, (9, 9, 576, 402)) + L.crop(pen(st, .7, K), (9, 9, 576, 402))
if __name__ == "__main__": S = q17(); look("q17", S); look("q17-c", S, box=(240, 160, 120, 85))
