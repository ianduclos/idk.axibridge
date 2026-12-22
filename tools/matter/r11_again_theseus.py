"""q02. Restoration with nothing to go by but the sheet itself: every loss is filled with the piece from elsewhere on the page that fits its edge best."""
from r11_again_lib import *
def rim(S, c, r, n=48, turn=0.):
    "What a hole's edge looks like from inside: how many lines arrive in each direction round it, and their ends."
    o, i = cut(S, disc(c, r)); e = []
    for s in i:
        p = s["p"]
        for q in (p[0], p[-1]):
            if abs(np.hypot(*(q - c)) - r) < 2: e.append(q)
    e = A(e).reshape(-1, 2); a = np.arctan2(*(e - c).T[::-1]); return i, e, nd.gaussian_filter1d(np.bincount((((a + turn) / 2 / np.pi) % 1 * n).astype(int) % n, minlength=n).astype(float), 1.1, mode="wrap")
def quote(S, c, r, rng, W, H, tries=24, col=None, pick="best", turns=True):
    o, gone, = cut(S, disc(c, r)); _, E, h = rim(S, c, r); best = None; every = []
    near = [s for s in S]
    for _ in range(tries):
        z = A([rng.uniform(r + 8, W - r - 8), rng.uniform(r + 8, H - r - 8)])
        if np.hypot(*(z - c)) < r * 1.2: continue
        a = rng.uniform(-np.pi, np.pi) if turns else 0.; i, e, g = rim(near, z, r, turn=a); k = np.abs(g - h).sum() + (50 if not i else 0); every.append(k)
        if best is None or k < best[0]: best = (k, z, a, i)
    if best is None: return S, None
    _, z, a, i = best; M = A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); new = []; K = cKDTree(E) if len(E) else None
    for s in i:
        p = (s["p"] - z) @ M + c
        for end in (0, -1):
            if K is None or abs(np.hypot(*(p[end] - c)) - r) > 2: continue
            d, j = K.query(p[end])
            if d < 5: L = np.r_[0, np.cumsum(np.hypot(*np.diff(p if end == 0 else p[::-1], axis=0).T))]; f = np.exp(-L / 7) if end == 0 else np.exp(-L / 7)[::-1]; p = p + (E[j] - p[end]) * f[:, None]
        g = s["t"] + 1; new.append({**s, "p": p, "t": g, "c": col(g) if col else s["c"]})
    return o + new, best[0]
def restore(S, W, H, n, seed, r=(14, 40), **k):
    rng = np.random.default_rng(seed)
    for t in range(n):
        q = rng.uniform(*r); c = A([rng.uniform(q + 8, W - q - 8), rng.uniform(q + 8, H - q - 8)]); S, _ = quote(S, c, q, rng, W, H, **k)
    return S
def start(W, H):
    a = land(5, W, H, .3, 34, .02); b = land(9, W, H, .22, 30, .02); s = texture(lines(W + 40, H + 40, 4.2, .5, m=-20, d=.8), [(a, "coil", 9, 1.), (b, "latch", 9, .6)], 2)
    h = hand("matisse", 7, 3, (W * .12, H * .12, W * .76, H * .76)); return trim([st(p) for p in s] + [st(res(p, .8), INK, .4) for p in h], W, H)
GEN = [INK, BLUE, CYAN, YELLOW, RED]
if __name__ == "__main__":
    W, H = 700, 500; P = start(W, H); look("q02-nothing", P, (W, H))
    S = restore(P, W, H, 420, 3, tries=16, col=lambda g: GEN[min(4, int(g))]); look("q02-quote", S, (W, H)); print(len(S), np.bincount([min(12, s["t"]) for s in S]))
