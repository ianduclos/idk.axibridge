"""r13 photo, 3: a loom that is too small. The photograph has to be woven, and the loom can only tell a few places and a few moments apart."""
from r13_photo_lib import *
def pattern(g, kx, ky, seed=0, rounds=30):
    "g[pick, end]. Sort ends into kx sorts and picks into ky sorts so that the plaid of sorts is as close to g as it can be. Returns end sort, pick sort, tone table."
    r = np.random.default_rng(seed); best = None
    for _ in range(4):
        ny, nx = g.shape; a = (np.arange(nx) * kx // nx + r.integers(0, 2, nx)) % kx; b = (np.arange(ny) * ky // ny + r.integers(0, 2, ny)) % ky
        for _ in range(rounds):
            I = np.eye(kx)[a]; J = np.eye(ky)[b]; t = J.T @ g @ I / np.maximum(1, np.outer(J.sum(0), I.sum(0)))
            a = (((g[:, :, None] - (J @ t)[:, None, :]) ** 2).sum(0)).argmin(1); I = np.eye(kx)[a]; t = J.T @ g @ I / np.maximum(1, np.outer(J.sum(0), I.sum(0))); b = (((g[:, :, None] - (t @ I.T).T[None]) ** 2).sum(1)).argmin(1)
            for k in range(kx):
                if not (a == k).any(): a[r.integers(nx)] = k
            for k in range(ky):
                if not (b == k).any(): b[r.integers(ny)] = k
        I, J = np.eye(kx)[a], np.eye(ky)[b]; t = J.T @ g @ I / np.outer(J.sum(0), I.sum(0)); e = ((g - t[b][:, a]) ** 2).mean()
        if best is None or e < best[0]: best = (e, a, b, t)
    return best[1:]
def satin(a, b, t, n=8, move=3):
    "Every sort of end gets n shafts of its own; tone is how many of n picks the warp stays up. Returns up[pick, end] and the shaft each end hangs on."
    lv = np.clip(np.round(t * n), 1, n - 1).astype(int); ny, nx = len(b), len(a); i, j = np.meshgrid(np.arange(nx), np.arange(ny)); ph = (j * move + i) % n; return ph < lv[b][:, a], a * n + np.arange(nx) % n
def floats(up, w, h, at=(0, 0), trim=.18, slack=None, seed=0):
    "The cloth as its two sets of threads, each drawn only where it lies on top. slack(mm) -> how far a float of that length hangs out of line."
    r = np.random.default_rng(seed); wa, we = [], []
    for o, m, vert in ((wa, up.T, 1), (we, ~up, 0)):
        L, P = (h, w) if vert else (w, h)
        for i, v in enumerate(m):
            e = np.flatnonzero(np.diff(np.r_[0, v.astype(int), 0]))
            for a, b in zip(e[::2], e[1::2]):
                x0, x1, y = (a + trim) * L, (b - trim) * L, (i + .5) * P; s = slack(x1 - x0) if slack else 0.
                if s > .15: u = np.linspace(0, 1, max(8, int((x1 - x0) / 1.))); q = np.c_[x0 + (x1 - x0) * u, y + s * r.normal(0, 1) * np.sin(np.pi * u) + s * .5 * r.normal(0, 1) * np.sin(2 * np.pi * u)]
                else: q = A([[x0, y], [x1, y]])
                o.append((q[:, ::-1] if vert else q) + at)
    return wa, we
def cloth(up, W, H, m=10., slack=None, trim=.18): return floats(up, (W - 2 * m) / up.shape[1], (H - 2 * m) / up.shape[0], (m, m), trim, slack)
def tone(a, nx, ny, lo=.02, hi=.98): g = lay(a, nx, ny, 1.); p, q = np.percentile(g, [2, 98]); return lo + (hi - lo) * np.clip((g - p) / (q - p), 0, 1)
def n06_nine_sorts_of_place():
    "A pump hall woven on a loom that knows only nine sorts of column and nine sorts of row. Everything the hall has, it has everywhere else too."
    W, H = 640., 500.; nx, ny = 384, 288; g = 1 - tone(photo("bc-17"), nx, ny); a, b, t = pattern(g, 9, 9); up, sh = satin(a, b, t); print("shafts", len(set(sh)), "different columns in the cloth", len(np.unique(up, axis=1).T)); wa, we = cloth(up, W, H)
    return ink(wa, .8, INK) + ink(we, .8, ORANGE), (W, H)
def n07_the_loom_without_binding():
    "The same loom with its binding taken out: a thread is held only where the photograph changes sort. Long floats have nothing to hold them and hang."
    W, H = 640., 500.; nx, ny = 300, 230; g = 1 - tone(photo("bc-19", (0, .25, 1, .9)), nx, ny); a, b, t = pattern(g, 14, 14); up = t[b][:, a] > np.median(t[b][:, a]); wa, we = cloth(up, W, H, slack=lambda L: .0016 * L ** 1.6)
    return ink(wa, .5, INK) + ink(we, .5, BLUE), (W, H)
if __name__ == "__main__": run(globals())
