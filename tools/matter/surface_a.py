"""Surface, first probes: a dozen different reasons for a surface to exist, each as bare as it goes."""
from surface_core import *


def folded(seed, pleats=11, wide=(5, 26)):
    """Rows written on a pleated sheet, then the sheet is opened."""
    r = rg(seed); W, H = 218, 300; S = leaves(W, H)
    for _ in range(pleats):
        V = np.vstack([q[0] for q in S]); a = r.uniform(0, 2 * np.pi); n = A([np.cos(a), np.sin(a)]); u = V @ n; c = r.uniform(*np.quantile(u, [.2, .8])); S = fold(S, n, c)
        S = fold(S, -n, -(c + r.uniform(*wide)))
    V = np.vstack([q[0] for q in S]); lo, hi = V.min(0), V.max(0); act = invent(r, 3)
    L = [p + lo for p in rows(act, *(hi - lo), 4.4, 3., 3.6)]
    return [q for _, q, up in written(S, L)[0] if up], (W, H)


def tapped(seed, w=3.1, lift=4.6, stray=.02):
    """Each row is felt along the one below: down until it touches, up by a set amount, along, down."""
    r = rg(seed); W, H = 300, 218; N = 3000; X = np.linspace(0, W, N); f = np.zeros(N); out = []
    while np.median(f) < H - 8:
        ww = w * (1 + r.normal(0, stray)); x = 4 + r.uniform(0, ww); P = []
        while x < W - 4: y = np.interp(x, X, f) + .35; P += [(x, y), (x + ww * .35, y + lift)]; x += ww
        P = A(P); f = np.maximum(np.interp(X, *P.T), f + .1); out.append(np.c_[P[:, 0], H - 5 - P[:, 1]])
    return out, (W, H)


def combed(seed, n=230, wide=26, teeth=17):
    """A comb pulled in short strokes, each wiping away what lay under it. The hand doesn't turn the comb."""
    r = rg(seed); W, H = 300, 218; f = nz(seed + 1, 5, 3.); g = r.uniform(0, 1, (n, 2)); C = Cover(W, H); out = []
    c = A([((i * .618034) % 1 * (W + 30) - 15, (i + .5) / n * (H + 30) - 15) for i in range(n)])[r.permutation(n)]
    for x, y in c:
        a = 2.2 * f(x / W, y / H); t = np.linspace(-1, 1, 60); b = a + t * r.uniform(.5, 1.3) * r.choice([-1, 1]); l = r.uniform(25, 48); path = np.cumsum(np.c_[np.cos(b), np.sin(b)], 0) * l / 60; path += [x, y] - path.mean(0)
        k = A([np.cos(a + 1.35), np.sin(a + 1.35)]); T_ = [path + k * o for o in np.linspace(-.5, .5, teeth) * wide]
        for q in T_: out += C.seen(q)
        C.lay(np.vstack([T_[0], T_[-1][::-1]]))
    return out, (W, H)


def scales(seed, gap=6.2, size=8.6):
    """The same mark in the same places everywhere; only who lies on whom is different."""
    r = rg(seed); W, H = 218, 300; f = nz(seed + 1, 5, 5.); t = np.linspace(0, 2 * np.pi, 60); m = np.c_[np.cos(t) * (1 - .25 * np.sin(t)), np.sin(t) * 1.15] * size
    c = [(x + (j % 2) * gap / 2, y) for j, y in enumerate(np.arange(8, H - 4, gap * .8)) for x in np.arange(8, W - 6, gap)]
    c.sort(key=lambda q: -f(q[0] / W, q[1] / H)); C = Cover(W, H); out = []
    for q in c: p = m + q; out += C.seen(p); C.lay(p)
    return out, (W, H)


def same_ink(seed, gap=2.1, steep=3.2):
    """Every square centimetre gets the same length of line; it is only spent in bigger or smaller turns."""
    r = rg(seed); W, H = 300, 218; f = nz(seed + 1, 6, 4.); out = []
    for y in np.arange(6, H - 5, gap):
        x = 5 - r.uniform(0, 4); s = 1; P = []
        while x < W - 5:
            l = .5 * 24 ** np.clip(.5 + .75 * f(x / W, y / H), 0, 1); P.append((x, y + s * l * steep / 4)); x += l / 2; s = -s
        out.append(A(P))
    return out, (W, H)


def jam(seed, n=62, gap=2.7):
    """Rows are moments. The marks keep a distance from the one in front, and brake too late."""
    r = rg(seed); W, H = 218, 300; L = 1.0; x = np.sort((np.arange(n) + r.normal(0, .02, n)) / n * n); v = np.full(n, .5); act = ACTS["key"]; out = []; T0 = int((H - 12) / gap)
    x = np.arange(n) * 1. + r.normal(0, .06, n); V = lambda d: np.tanh(2.6 * (d - 1.0)) + np.tanh(2.2)
    for j in range(T0 * 30 + 900):
        d = np.roll(x, -1) - x; d[-1] += n; v += .07 * 1.15 * (V(d) - v); x += .07 * v * .8
        if j >= 900 and (j - 900) % 30 == 0:
            y = 8 + (j - 900) // 30 * gap; u = np.r_[x, x[0] + n]; P = []
            for i in range(n): P.append(act * [u[i + 1] - u[i], gap * .85] + [u[i], 0])
            P = np.vstack(P); P[:, 0] = P[:, 0] * (W - 0) / n; m = np.floor(P[0, 0] / W) * W
            for k in (0, 1): out.append(P * [1, 1] + [-m - k * W, y])
    return out, (W, H)


@njit(cache=True)
def pack(P, rest, rad, fix, it, seed, stiff, skip):
    np.random.seed(seed); m, n, _ = P.shape; cell = rad * 1.05; gx = int(330 / cell) + 4; gy = int(330 / cell) + 4; V = np.zeros_like(P)
    for t in range(it):
        V *= .9; Q = P + V; g = min(1., t / (it * .6))
        head = -np.ones((gx, gy), np.int64); nxt = -np.ones(m * n, np.int64)
        for a in range(m * n):
            i, j = a // n, a % n; u = min(max(int((Q[i, j, 0] + 10) / cell), 1), gx - 2); w = min(max(int((Q[i, j, 1] + 10) / cell), 1), gy - 2); nxt[a] = head[u, w]; head[u, w] = a
        for a in range(m * n):
            i, j = a // n, a % n; u = min(max(int((Q[i, j, 0] + 10) / cell), 1), gx - 2); w = min(max(int((Q[i, j, 1] + 10) / cell), 1), gy - 2)
            for du in range(-1, 2):
                for dw in range(-1, 2):
                    b = head[u + du, w + dw]
                    while b >= 0:
                        if b > a and (b // n != i or b - a > skip):
                            k, l = b // n, b % n; dx = Q[k, l, 0] - Q[i, j, 0]; dy = Q[k, l, 1] - Q[i, j, 1]; d = np.sqrt(dx * dx + dy * dy) + 1e-9
                            if d < rad: c = .5 * (rad - d) / d * .8; Q[i, j, 0] -= dx * c; Q[i, j, 1] -= dy * c; Q[k, l, 0] += dx * c; Q[k, l, 1] += dy * c
                        b = nxt[b]
        for z in range(6):
            for i in range(m):
                for j in range(1, n - 1):
                    for q in range(2): Q[i, j, q] += stiff * (.5 * (Q[i, j - 1, q] + Q[i, j + 1, q]) - Q[i, j, q])
                for j in range(n - 1):
                    dx = Q[i, j + 1, 0] - Q[i, j, 0]; dy = Q[i, j + 1, 1] - Q[i, j, 1]; d = np.sqrt(dx * dx + dy * dy) + 1e-9; L = rest[i, j] * g + (1 - g) * 1. * fix; c = .5 * (d - L) / d
                    Q[i, j, 0] += dx * c; Q[i, j, 1] += dy * c; Q[i, j + 1, 0] -= dx * c; Q[i, j + 1, 1] -= dy * c
                Q[i, 0] = P[i, 0]; Q[i, n - 1] = P[i, n - 1]
        for i in range(m):
            for j in range(n): Q[i, j, 1] = min(max(Q[i, j, 1], 5.), 213.)
        V = Q - P; P = Q
    return P


def too_long(seed, m=44, n=420, most=2.6):
    """Threads fixed at both ends, each a little too long for the sheet, none allowed to cross."""
    r = rg(seed); W, H = 300, 218; d = (W - 12) / (n - 1); f = moods(seed + 1, 4.); Y = np.linspace(8, H - 8, m); X = np.linspace(6, W - 6, n)
    P = np.stack(np.broadcast_arrays(X[None], Y[:, None]), -1).astype(float).copy(); P[..., 1] += r.normal(0, .05, (m, n)); g = f(P[..., 0] / W, P[..., 1] / H)[:, 1:]
    return list(pack(P, d * (1 + (most - 1) * g), 1.9, d, 1500, seed, .12, 4)), (W, H)


def runs(b): k = np.flatnonzero(np.diff(b.astype(int))) + 1; return [(b[q[0]], q) for q in np.split(np.arange(len(b)), k)]


def damask(seed, gap=1.5):
    """One cloth, two ways of going over and under."""
    r = rg(seed); W, H = 218, 300; D = mask(scatter(r, 3, W, H, .5, .8), W, H); out = []; xs = np.arange(6, W - 5, gap); ys = np.arange(6, H - 5, gap)
    fig = lambda x, y: D[min(int(y * 2), D.shape[0] - 1), min(int(x * 2), D.shape[1] - 1)] < 0
    up = A([[(((i * 3 + j) % 8) == 0) ^ fig(x, y) for i, x in enumerate(xs)] for j, y in enumerate(ys)])
    for i, x in enumerate(xs):
        for on, q in runs(up[:, i]):
            if on: out.append(A([[x, ys[q[0]] - gap * .4], [x, ys[q[-1]] + gap * .4]]))
    for j, y in enumerate(ys):
        for on, q in runs(~up[j]):
            if on: out.append(A([[xs[q[0]] - gap * .4, y], [xs[q[-1]] + gap * .4, y]]))
    return out, (W, H)


def until(seed, gap=4.4, reach=60):
    """Strokes set out from a ruled grid, all at once, and stop at the first line they meet."""
    r = rg(seed); W, H = 300, 218; k = 6; O = np.zeros((int(H * k) + 4, int(W * k) + 4), np.int32); f = nz(seed + 1, 4, 2.6); c = A([(x, y) for y in np.arange(7, H - 5, gap) for x in np.arange(7, W - 5, gap)]); n = len(c)
    a = np.stack([2.4 * f(c[:, 0] / W, c[:, 1] / H) + (np.arange(n) % 2) * 1.2] * 2); a[1] += np.pi; pos = np.stack([c, c]).copy(); tr = [[[q.copy()] for q in c], [[q.copy()] for q in c]]; live = np.ones((2, n), bool); speed = 1 / k
    for t in range(int(reach * k)):
        for e in (0, 1):
            for i in np.flatnonzero(live[e]):
                a[e, i] += .004; q = pos[e, i] + [np.cos(a[e, i]) * speed, np.sin(a[e, i]) * speed]; u, v = int(q[0] * k), int(q[1] * k)
                if not (4 < q[0] < W - 4 and 4 < q[1] < H - 4) or O[v, u] not in (0, i + 1): live[e, i] = False; continue
                O[v, u] = i + 1; pos[e, i] = q
                if t % 4 == 0: tr[e][i].append(q)
    return [A(tr[1][i][::-1] + tr[0][i][1:]) for i in range(n)], (W, H)


def net(seed, nx=46, ny=70, cuts=9):
    """A net pinned along its top. Some threads were cut; the slack hangs."""
    r = rg(seed); W, H = 218, 300; P = A([[(6 + (i + .5 * (j % 2)) * (W - 12) / nx, 6 + j * 3.4) for i in range(nx)] for j in range(ny)]); id = lambda i, j: j * nx + i; E = []
    for j in range(ny - 1):
        for i in range(nx):
            for k in ((i, i - 1) if j % 2 == 0 else (i, i + 1)):
                if 0 <= k < nx: E.append((id(i, j), id(k, j + 1)))
    E = A(E); q = P.reshape(-1, 2).copy(); mid = q[E].mean(1); keep = np.ones(len(E), bool)
    for _ in range(cuts):
        c = r.uniform([20, 12], [W - 20, H * .7]); a = r.uniform(-.5, .5); l = r.uniform(5, 32); d = mid - c; u = d @ A([np.cos(a), np.sin(a)]); v = d @ A([-np.sin(a), np.cos(a)]); keep &= ~((abs(u) < l) & (abs(v) < 1.8))
    E = E[keep]; L0 = np.hypot(*(P[1, 0] - P[0, 0])) * 1.04; V = np.zeros_like(q); top = np.arange(nx)
    for t in range(6000):
        d = q[E[:, 1]] - q[E[:, 0]]; l = np.hypot(*d.T) + 1e-9; F = (np.maximum(0, l - L0) / l)[:, None] * d * 1.; G = np.zeros_like(q); np.add.at(G, E[:, 0], F); np.add.at(G, E[:, 1], -F); G[:, 1] += .0035; V = (V + .5 * G) * .985; V[top] = 0; q += V
    out = []; s = np.linspace(0, 1, 9)[:, None]
    for a, b in E:
        l = np.hypot(*(q[a] - q[b])); sag = np.sqrt(max(0, L0**2 - l**2) * .375); out.append(q[a] * (1 - s) + q[b] * s + A([[0, 2 * sag]]) * s * (1 - s))
    return out, (W, H)


if __name__ == "__main__":
    for n, f in dict(a01_folded=folded, a02_tapped=tapped, a03_combed=combed, a04_scales=scales, a05_same_ink=same_ink, a06_jam=jam, a07_too_long=too_long, a08_damask=damask, a09_until=until, a10_net=net).items(): go(f, "o-" + n)
