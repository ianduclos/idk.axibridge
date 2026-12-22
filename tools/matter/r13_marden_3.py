"""Painting a floor and getting out. Ink is a wall for the pen that laid it, for good. Before every step the pen checks how much floor it could still reach afterwards.
When nothing is left it has painted itself into a corner, and the next pen starts there; to the next pen the old ink is dry."""
from r13_marden_lib import *
@nb.njit(cache=True)
def _reach(wall, x, y, seen_, tag, stack, cap):
    "How many cells can still be reached from (x, y)."
    h, w = wall.shape; n = 0; top = 0; i, j = int(x), int(y)
    if i < 0 or j < 0 or i >= w or j >= h or wall[j, i]: return 0
    stack[0] = j * w + i; top = 1; seen_[j, i] = tag
    while top:
        top -= 1; k = stack[top]; j = k // w; i = k % w; n += 1
        if n >= cap: return n
        for d in range(4):
            a = i + (1 if d == 0 else -1 if d == 1 else 0); b = j + (1 if d == 2 else -1 if d == 3 else 0)
            if 0 <= a < w and 0 <= b < h and not wall[b, a] and seen_[b, a] != tag: seen_[b, a] = tag; stack[top] = b * w + a; top += 1
    return n
@nb.njit(cache=True)
def _line(wall, x, y, b, L, near, D, put):
    "Walk a straight piece on the grid; returns length that was free and the mean distance to older ink. put=1 lays ink."
    c, s = np.cos(b), np.sin(b); h, w = wall.shape; m = 0.; f = 0
    for k in range(1, int(L * 2) + 1):
        px, py = x + c * k * .5, y + s * k * .5; i, j = int(px), int(py)
        if i < 1 or j < 1 or i >= w - 1 or j >= h - 1: break
        if put:
            if k * .5 <= L - 1.5: 
                for v in range(-1, 2):
                    for u in range(-1, 2): 
                        if u * u + v * v < 2: wall[j + v, i + u] = 1
        else:
            if k > 5 and wall[j, i]: break
            m += D[j, i]
        f = k
    return f * .5, m / max(1, f)
def corner(W, H, start, long, seed, hug=6., care=1., bend=2.4, grid=1.5, most=900, near=None):
    """One line that ends in a corner. long: (shortest, longest) piece in mm. hug: the distance it likes to keep from its own ink and the edge. care: how much it minds losing floor.
    Checked: a line never crosses itself (`crossings`)."""
    r = np.random.default_rng(seed); w, h = int(W / grid), int(H / grid); wall = np.zeros((h, w), np.uint8); wall[[0, -1]] = 1; wall[:, [0, -1]] = 1; sn = np.zeros((h, w), np.int32); st = np.zeros(h * w * 4, np.int64); tag = 0
    p = A(start, float) / grid; a = r.uniform(0, 7); P = [p.copy()]; cost = np.zeros((h, w)) if near is None else near(np.dstack(np.meshgrid((np.arange(w) + .5) * grid, (np.arange(h) + .5) * grid)).reshape(-1, 2)).reshape(h, w)
    for _ in range(most):
        D = nd.distance_transform_edt(wall == 0); best = None; tot = None
        for q in range(46):
            b = a + r.uniform(-bend, bend); L = np.exp(r.uniform(*np.log(long))) / grid; f, m = _line(wall, *p, b, L, 0, D, 0)
            f = min(f, L); 
            if f < 5: continue
            f -= 2.; e = p + A([np.cos(b), np.sin(b)]) * f; t2 = wall.copy(); _line(t2, *p, b, f, 0, D, 1); tag += 1; g = _reach(t2, *(e + A([np.cos(b), np.sin(b)]) * .8), sn, tag, st, w * h)
            i, j = (e).astype(int); sc = care * g / (w * h) * 14 - abs(m - hug / grid) * grid / hug + .35 * np.log(f) - cost[j, i] + r.uniform(0, .3)
            if g > 3 and (best is None or sc > best[0]): best = (sc, b, f, e, t2)
        if best is None: break
        _, a, f, p, wall = best; P.append(p.copy())
    return A(P) * grid
def crossings(p):
    from shapely.geometry import LineString
    return LineString(p).is_simple
def relay(W, H, start, pens, seed, keep_=(8, 8)):
    "Each pen starts in the corner where the last one was caught."
    o = []; s = A(start, float)
    for k, (c, w, kw) in enumerate(pens): p = corner(W, H, s, seed=seed + k, **kw); print(c, w, "pieces", len(p) - 1, "metres", round(np.hypot(*np.diff(p, axis=0).T).sum() / 1000, 2), "simple:", crossings(p), flush=True); o.append(dict(p=p, w=w, c=c)); s = np.clip(p[-1], 6, [W - 6, H - 6])
    return o
def n05_into_the_corner():
    "Five pens, one line each. To its own pen, ink is a wall for good, so every colour walks until it has shut itself in; the next one begins in that corner, with shorter steps."
    W, H = 700, 520; return relay(W, H, (90, 80), [(INK, 3., dict(long=(60, 420), hug=34)), (RED, 1.6, dict(long=(40, 240), hug=20)), (BLUE, 1., dict(long=(20, 130), hug=12)), (YELLOW, 1., dict(long=(12, 70), hug=8)), (INK, .35, dict(long=(6, 30), hug=5, most=1500))], 3), (W, H)
if __name__ == "__main__": run(globals())
