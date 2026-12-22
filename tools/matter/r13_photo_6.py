"""r13 photo, 6: a film as force, as thread, as a second opinion. Needs r13_photo_film.py run once. Only where the dark was and when; never the figure."""
from r13_photo_lib import *
from r13_photo_2 import share, key
from r13_photo_3 import pattern, cloth
import numba
HZ = 12.5
def film(k): d = np.load(WORK / f"film_{k}.npz"); return d["xt"], d["yt"], d["at"]
def floor_path(at, W, H, m=40.):
    "Where the feet were, seen from above (horizon 60 px over the frame, from the floor's edges), laid on the sheet; one point per frame, camera jitter taken out."
    x, y = [nd.gaussian_filter1d(nd.median_filter(at[:, i], 9), 3) for i in (0, 1)]; h = -60.; z = 1 / (y - h); X = (x - 358.) * z; o = []
    for v, (a, b), (p, q) in ((X, ((40 - 358) / 405., (680 - 358) / 405.), (m, W - m)), (z, (1 / 260., 1 / 408.), (m, H - m))): o.append(p + (v - a) / (b - a) * (q - p))
    return np.c_[o[0], o[1]]
@numba.njit(cache=True)
def drag(P, own, path, r, grip, first, last):
    "Push every point near the foot along with it. P is changed."
    for s in range(first, last):
        dx, dy = path[s + 1, 0] - path[s, 0], path[s + 1, 1] - path[s, 1]
        if dx * dx + dy * dy < 1e-6: continue
        cx, cy = path[s, 0], path[s, 1]
        for i in range(len(P)):
            a = P[i, 0] - cx
            if a > 3 * r or a < -3 * r: continue
            b = P[i, 1] - cy
            if b > 3 * r or b < -3 * r: continue
            g = grip * np.exp(-(a * a + b * b) / (r * r)); P[i, 0] += g * dx; P[i, 1] += g * dy
@numba.njit(cache=True)
def undrag(P, path, r, grip, first, last):
    "The exact opposite of drag: steps last..first taken back one by one (each solved by repetition)."
    for s in range(last - 1, first - 1, -1):
        dx, dy = path[s + 1, 0] - path[s, 0], path[s + 1, 1] - path[s, 1]
        if dx * dx + dy * dy < 1e-6: continue
        cx, cy = path[s, 0], path[s, 1]; R = 3 * r + 2
        for i in range(len(P)):
            X, Y = P[i, 0], P[i, 1]
            if abs(X - cx) > R or abs(Y - cy) > R: continue
            x, y = X, Y
            for _ in range(8):
                a, b = x - cx, y - cy; g = 0. if (abs(a) > 3 * r or abs(b) > 3 * r) else grip * np.exp(-(a * a + b * b) / (r * r)); x, y = X - g * dx, Y - g * dy
            P[i, 0], P[i, 1] = x, y
def rake(lines, path, r=9., grip=.8, every=60, step=1.2, snap=None, undo=False):
    """Threads lie loose on the floor and are dragged by whoever walks there. They cannot cross, only stretch and fold (as in marbled paper).
    snap: a thread stretched to more than this many times its length breaks there."""
    d = np.hypot(*np.diff(path, axis=0).T); s = np.r_[0, np.cumsum(d)]; t = np.arange(0, s[-1], 1.5); path = np.c_[np.interp(t, s, path[:, 0]), np.interp(t, s, path[:, 1])]; q = [res(p, step) for p in lines]; f = [np.arange(len(p)) * step for p in q]
    todo = list(range(0, len(path) - 1, every))
    for a in (todo[::-1] if undo else todo):
        n = np.cumsum([len(p) for p in q])[:-1]; P = np.vstack(q); (undrag(P, path, r, grip, a, min(a + every, len(path) - 1)) if undo else drag(P, None, path, r, grip, a, min(a + every, len(path) - 1))); q2, f2 = [], []
        for p, u in zip(np.split(P, n), f):
            e = np.hypot(*np.diff(p, axis=0).T); parts = [(p, u)]
            if snap:
                k = np.maximum(1e-6, np.diff(u)); bad = np.flatnonzero(nd.uniform_filter1d(e / k, 5) > snap); 
                if len(bad): cut = bad[[0]] if len(bad) < 2 else bad[np.r_[True, np.diff(bad) > 40]]; parts = [(p[i:j], u[i:j]) for i, j in zip(np.r_[0, cut + 1], np.r_[cut + 1, len(p)]) if j - i > 3]
            for p, u in parts:
                e = np.hypot(*np.diff(p, axis=0).T); L = np.r_[0, np.cumsum(e)]; 
                if L[-1] < 2 * step: continue
                m = max(3, int(L[-1] / step)); v = np.linspace(0, L[-1], m); q2.append(np.c_[np.interp(v, L, p[:, 0]), np.interp(v, L, p[:, 1])]); f2.append(np.interp(v, L, u))
        q, f = q2, f2
    return q, s[-1]
def n12_the_floor_afterwards():
    "Threads laid across an empty stage. Then the film runs for forty minutes and whoever is in it walks on them. Only the threads are drawn."
    _, _, at = film("a"); W, H = 760., 520.; p = floor_path(at, W, H); x = np.linspace(10, W - 10, 600); q, L = rake([np.c_[x, np.full(600, y)] for y in np.arange(10, H - 8, 4.)], p, r=10., grip=.75); print("walked", round(L / 1000, 1), "m on the sheet", len(q)); return full(ink(q, .35), (W, H), 1.8), (W, H)
def seats(xt, H, rows, pool=1): n = len(xt) // rows; m = xt[:n * rows].reshape(rows, n, -1).mean(1); return m / np.maximum(1e-6, m.sum(1, keepdims=True))
def crew(k, W, H, n, floor, slow, step=.5, wide=3.):
    xt, _, _ = film(k); m = seats(xt, H, int(W / step)); m = nd.gaussian_filter1d(m, wide, axis=1); m = nd.zoom(m[:, 20:700], (1, int(H / step) / 680), order=1).T; m = m / m.sum(0) * m.shape[0] ; return traffic(np.maximum(m, 0), n, step, floor, slow)
def n13_everybody_follows():
    "Forty minutes from left to right. Every line is a place on the stage that would rather be where the dancer is; two performers of one score, two crews."
    W, H = 900., 460.; return ink(spare(crew("a", W, H, 90, .5, 2.5)), .4, INK) + ink(spare(crew("b", W, H, 90, .5, 2.5)), .4, RED), (W, H)
def n14_one_score_two_people():
    "Two pens drawing chance. Each row is seven seconds; they agree except in the space between two people who danced the same score three days apart."
    W, H, p, c = 560., 700., 2., 2.; R, N = int((H - 20) / p), int((W - 20) / c); r = np.random.default_rng(14); k = key(R, N, r, .72); X = np.arange(N) / N; s = []
    for f in "ab": x = film(f)[2][:, 0]; x = nd.median_filter(x, 25); x = x[np.linspace(0, len(x) - 1, R).astype(int)] ; s.append(X[None] < np.clip((x - 60) / 600, 0, 1)[:, None])
    return ink(share(k ^ s[0], c, p, 1., (10, 10)), .8, ORANGE) + ink(share(k ^ s[1], c, p, 1., (10, 10)), .8, BLUE), (W, H)
def n15_cloth_of_forty_minutes():
    "Warp: places on a stage. Weft: moments. The loom knows only eleven sorts of place, so when someone stands in one, all places of that sort are lifted; nothing else binds the cloth."
    xt, _, _ = film("a"); W, H = 560., 760.; nx, ny = 230, 330; m = seats(xt, H, ny); m = nd.gaussian_filter1d(nd.gaussian_filter1d(m, 9, axis=1), 1.2, axis=0); g = nd.zoom(m[:, 130:690], (1, nx / 560), order=1); g = np.clip(g / np.percentile(g, 97), 0, 1) ** .6
    a, b, t = pattern(g, 11, 26); up = t[b][:, a] > .22; print("lifted", up.mean()); wa, we = cloth(up, W, H, slack=lambda L: .0011 * L ** 1.65); return full(ink(wa, .5, INK) + ink(we, .5, GREEN), (W, H), 4.), (W, H)
if __name__ == "__main__": run(globals())
