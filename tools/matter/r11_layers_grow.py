"""GROW: the opposite of letting go. Where the pens disagree a line gets longer and has to fold; it never crosses the lines of its own pen."""
from r11_layers_tangle import *
def grow(R, rate, steps=220, room=5., step=2.2, seed=0, most=26000, wall=None, hard=0., crowd=False):
    "R: [(points, closed)] of one pen. rate(xy) 0 nailed .. 1 grows fast. Returns the lines afterwards."
    r = np.random.default_rng(seed); q, rid, cl = [], [], []
    for p, c in R:
        z = res(close(p, c), step); z = z[:-1] if c else z
        if len(z) > 5: q.append(z); rid.append(np.full(len(z), len(cl))); cl.append(c)
    x, rid, cl = np.vstack(q), np.concatenate(rid), A(cl)
    tree = cKDTree(wall) if wall is not None else None
    for it in range(steps):
        n = len(x); i = np.arange(n); first = np.r_[True, rid[1:] != rid[:-1]]; last = np.r_[rid[1:] != rid[:-1], True]; s0, s1 = i[first], i[last]
        nx = np.where(last, np.where(cl[rid], s0[rid], i), np.minimum(i + 1, n - 1)); pv = np.where(first, np.where(cl[rid], s1[rid], i), i - 1); m = np.clip(rate(x), 0, 1); f = .32 * ((x[nx] + x[pv]) / 2 - x)
        a, b = cKDTree(x).query_pairs(room, output_type="ndarray").T; v = x[a] - x[b]; d = np.hypot(*v.T) + 1e-6; near = (nx[a] == b) | (pv[a] == b); k = np.where(near, 0, .3 * (1 - d / room))[:, None] * v / d[:, None] * room * .5
        for c in (0, 1): f[:, c] += np.bincount(a, k[:, c], n) - np.bincount(b, k[:, c], n)
        if tree is not None:
            D, J = tree.query(x, 3, distance_upper_bound=room); ok = np.isfinite(D); J = np.where(ok, J, 0); V = x[:, None] - wall[J]; f += (V / np.maximum(D, 1e-6)[..., None] * np.where(ok, 1 - np.where(ok, D, 0) / room, 0)[..., None]).sum(1) * room * .18 if ok.any() else 0
        L = np.hypot(*f.T)[:, None]; end = (nx == i) | (pv == i); f *= np.minimum(1, .7 / np.maximum(L, 1e-9)) * (m * ~end)[:, None]; y = x + f
        if hard: D0, D1 = tree.query(x)[0], tree.query(y)[0]; y = np.where(((D1 < hard) & (D1 < D0))[:, None], x, y)
        x = y; full = np.bincount(np.r_[a, b][np.tile((~near) & (d < .6 * room), 2)], minlength=n) if crowd else np.zeros(n); dens = np.where(full > 0, .12, 1.)
        e = np.hypot(*(x[nx] - x).T); split = (nx != i) & ((e > step * 1.35) | ((r.random(n) < .035 * m * dens) & (m > .05) & (n < most) & (e > step * .5))); w = np.flatnonzero(split); x = np.insert(x, w + 1, (x[w] + x[nx[w]]) / 2 + r.normal(0, .05, (len(w), 2)), axis=0); rid = np.insert(rid, w + 1, rid[w])
    return [close(p, c) for p, c in zip(np.split(x, np.flatnonzero(np.diff(rid)) + 1), cl)]
def inside(Z, W, H, m=25):
    "Strands cut a little outside the sheet, so nothing far away has to be computed."
    return [s["p"] for s in keep([dict(p=res(p, 1.)) for p in Z], lambda q: (q[:, 0] > -m) & (q[:, 0] < W + m) & (q[:, 1] > -m) & (q[:, 1] < H + m), 5.)]
