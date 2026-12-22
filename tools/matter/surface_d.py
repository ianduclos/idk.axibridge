"""Surface, fourth probes: chaos on purpose, thread that falls, ages, a sheet that slips, two hands on a string, a pour over a pour."""
from surface_c import *


# ---- one after another: each stroke runs until it meets what is already there
@njit(cache=True)
def _after(c, a0, bend, on, W, H, k, steps, every):
    n = len(c); O = np.zeros((int(H * k) + 4, int(W * k) + 4), np.int32); tr = np.zeros((2, n, steps // every + 3, 2)); m = np.ones((2, n), np.int64)
    for i in range(n):
        for e in range(2):
            x, y = c[i]; a = a0[i] + e * np.pi; tr[e, i, 0] = c[i]
            if not on[i] or (e == 0 and O[int(y * k), int(x * k)] != 0): on[i] = False; break
            for t in range(1, steps + 1):
                a += bend[i]; X = x + np.cos(a) / k; Y = y + np.sin(a) / k
                if not (3 < X < W - 3 and 3 < Y < H - 3): break
                v, u = int(Y * k), int(X * k)
                if (O[v, u] != 0 and O[v, u] != i + 1) or (O[v, int(x * k)] not in (0, i + 1) and O[int(y * k), u] not in (0, i + 1)): break
                O[v, u] = i + 1; x = X; y = Y
                if t % every == 0: tr[e, i, m[e, i]] = (x, y); m[e, i] += 1
            tr[e, i, m[e, i]] = (x, y); m[e, i] += 1
    return tr, m, on


def strokes_after(seed, W, H, gap=4.2, reach=40, bend=.006, off=(), swirl=2., kf=2.4, cross=1.35, k=6):
    f = nz(seed + 1, 4, kf); c = A([(x, y) for y in np.arange(5, H - 4, gap) for x in np.arange(5, W - 4, gap)]); n = len(c); on = np.ones(n, bool); on[list(off)] = False; j = np.arange(n)
    a = swirl * f(c[:, 0] / W, c[:, 1] / H) + (j % 3) * cross; tr, m, on = _after(c, a, np.full(n, bend), on, float(W), float(H), float(k), int(reach * k), 4)
    return [np.vstack([tr[1, i, :m[1, i]][::-1], tr[0, i, 1:m[0, i]]]) if on[i] else None for i in range(n)], c


def butterfly2(seed, runs=2, pens=(RED, BLUE, OLIVE, ORANGE, PURPLE), where=(.12, .12), **k):
    r = rg(seed); W, H = 300, 218; base, c = strokes_after(seed, W, H, **k); n = len(base); eq = lambda a, b: (a is None and b is None) or (a is not None and b is not None and len(a) == len(b) and abs(a - b).max() < .3); out = []
    spots = [A(where) * [W, H]] + [r.uniform([20, 10], [W - 20, H * .6]) for _ in range(runs - 2)]; alive = A([b is not None for b in base]); other = [strokes_after(seed, W, H, off=[int(np.argmin(np.hypot(*(c - s).T) + 1e6 * ~alive))], **k)[0] for s in spots]
    for i in range(n):
        d = [j for j, o in enumerate(other) if not eq(base[i], o[i])]
        for j in d:
            if other[j][i] is not None: out.append(dict(p=other[j][i], c=pens[(j + 1) % len(pens)], w=.36))
        if base[i] is not None: out.append(dict(p=base[i], c=pens[0] if d else INK, w=.36 if d else .28))
    print("   differ", sum(any(not eq(base[i], o[i]) for o in other) for i in range(n)), "of", n); return out, (W, H)


# ---- a row of marks in which each crowds the next (Kuramoto-Sivashinsky)
def crowd(seed, n, rows_, every=1., dx=.95, nudge=None, warm=60):
    """rows_ x n widths; seams wander, meet, fork and die."""
    r = rg(seed); u = r.normal(0, .3, n); q = 2 * np.pi * np.fft.rfftfreq(n, dx); L = q**2 - q**4; dt = .05; E = np.exp(L * dt); F = np.where(abs(L) < 1e-9, dt, (E - 1) / np.where(abs(L) < 1e-9, 1, L)); m = q < q.max() * .67; out = []; s = int(every / dt)
    N = lambda v: -.5j * q * np.fft.rfft(np.fft.irfft(v, n)**2) * m
    v = np.fft.rfft(u); old = N(v)
    for t in range(int(warm / dt) + rows_ * s):
        if t == int(warm / dt) and nudge is not None: w = np.fft.irfft(v, n); w += .35 * np.exp(-((np.arange(n) - nudge) / 1.5)**2); v = np.fft.rfft(w)
        new = N(v); v = E * v + F * (1.5 * new - .5 * old); old = new
        if t >= int(warm / dt) and (t - int(warm / dt)) % s == 0: out.append(np.fft.irfft(v, n))
    return A(out)


def crowded(seed, n=84, gap=3.3, squeeze=.75, mass=5., late=3., every=1., nudge=None, act=None, size=(218, 300), tall=1.):
    """Rows are moments; every mark is pushed by its neighbours. The hand is a little too heavy for the narrow ones."""
    r = rg(seed + 50); W, H = size; act = invent(r, 3) if act is None else act; m = int((H - 14) / gap); U = crowd(seed, n, m, every, nudge=nudge); out = []
    for j in range(m):
        w = np.exp(squeeze * U[j]); w = w / w.sum() * (W - 12); x = np.r_[0, np.cumsum(w)] + 6; P = np.vstack([act * [w[i], gap * .85 * tall] + [x[i], 0] for i in range(n)]); out.append(wrist(P, mass, late, .7) + [0, 9 + j * gap])
    return out, (W, H)


def crowded_twice(seed, **k):
    """The same crowd twice; the second time one mark at the top was touched."""
    n = k.get("n", 84); a, size = crowded(seed, **k); b, _ = crowded(seed, nudge=n * .3, **k); out = []
    for p, q in zip(a, b):
        for s, o, c in ((q, p, BLUE), (p, q, RED)):
            from scipy.spatial import cKDTree
            near = cKDTree(res(o, .2)).query(s)[0] < .28
            for on, z in pieces(s, near):
                if on and c == RED: out.append(dict(p=z, w=.3))
                elif not on: out.append(dict(p=z, c=c, w=.34))
    return out, size


# ---- undone, and the thread lies where it fell
def fallen(seed, w=3.4, gap=3.5, heaps=6):
    r = rg(seed); W, H = 300, 218; act = invent(r, 3) * [1, .9]; ys = np.arange(9, H - 6, gap); m = len(ys); f = nz(seed + 1, 5, 5.); y = ys / H; fr = W * (.62 + .22 * f(0 * y, y * 1.6)) + np.cumsum(r.normal(0, 3.5, m)); fr = np.clip(fr + r.exponential(9, m) * r.choice([-1, 1], m), W * .3, W - 12); fr[r.random(m) < .06] = W - 8; out = []
    L = np.hypot(*np.diff(act, axis=0).T).sum() * w; cut = np.sort(r.choice(np.arange(2, m - 1), heaps - 1, False)); g = np.searchsorted(cut, np.arange(m), "right"); C = [None] * heaps
    for h in range(heaps): i = g == h; C[h] = A([np.clip(fr[i].mean() + r.uniform(25, 95), W * .5, W - 26), np.clip(ys[i].mean() + r.uniform(4, 30), 20, H - 22)])
    for j in range(m):
        n = int((fr[j] - 6) / w); P = wrist(np.vstack([act * [w, w * .8] + [6 + i * w, ys[j]] for i in range(n)]), 3., 2.); out_ = [P]; free = (W - 12) / w - n
        if free > 1:
            Lf = free * L * .8; p = P[-1].copy(); a = r.uniform(-.3, .3); t = C[g[j]] + r.normal(0, 5, 2); q = [p.copy()]; R = r.uniform(4, 11); k = 0.; ds = .4; side = r.choice([-1, 1])
            for s in range(int(Lf / ds)):
                e = t - p; d = np.hypot(*e); b = (np.arctan2(e[1], e[0]) - a + np.pi) % (2 * np.pi) - np.pi
                if d > R * 1.7: k += .1 * (np.clip(b * .25, -.28, .28) - k)
                else: k += .05 * (side / R * r.uniform(.4, 1.9) - k); R = np.clip(R + r.normal(0, .12), 3, 13)
                a += k * ds + .42 * np.sin(2 * np.pi * s * ds / (L * .5)) * ds; p = p + ds * A([np.cos(a), np.sin(a)]); q.append(p.copy())
            out_.append(A(q))
        out.append(np.vstack(out_))
    return out, (W, H)


# ---- growths of different ages
def ages(seed, spots=7):
    """Marks set against marks, outward. The old growth is small, tight and gone over many times; the young is large, thin, and stops at the old."""
    r = rg(seed); W, H = 218, 300; from shapely.geometry import Point; org = []
    while len(org) < spots:
        p = r.uniform([15, 15], [W - 15, H - 15])
        if all(np.hypot(*(p - q)) > 45 for q in org): org.append(p)
    age = np.sort(r.uniform(0, 1, spots))[::-1]; age = (age - age.min()) / np.ptp(age); acts = [invent(r, 3) - [.5, -.4] for _ in range(2)]; taken = np.zeros((H * 2, W * 2), bool); yy, xx = np.mgrid[0:H * 2, 0:W * 2] / 2.; out = []
    for s in range(spots):
        size = 1.55 + 2.6 * (1 - age[s])**1.3; reach = 26 + 62 * r.uniform(.6, 1) * (.45 + .55 * age[s]) + 50 * (s == spots - 1); g = r.uniform(0, 6.3); passes = 1 + int(round(3.4 * age[s])); mine = np.zeros_like(taken); f = nz(seed * 7 + s, 5, 5.); act = acts[s % 2]; n = int(reach / size) + 2
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                q = A([i + .5 * j, j * .866]) * 2 * size; d = np.hypot(*q); q = q @ A([[np.cos(g), np.sin(g)], [-np.sin(g), np.cos(g)]]); bend = .012 * d * f(.5, .5); q = q @ A([[np.cos(bend), np.sin(bend)], [-np.sin(bend), np.cos(bend)]]); p = q + org[s]
                if d > reach * (1 + .35 * f(p[0] / W, p[1] / H)) or not (5 < p[0] < W - 5 and 5 < p[1] < H - 5) or taken[int(p[1] * 2), int(p[0] * 2)]: continue
                th = np.arctan2(q[1], q[0]) if d > size else 0; th = np.round((th - g) / (np.pi / 3)) * np.pi / 3 + g + bend; c, z = np.cos(th), np.sin(th); mine |= np.hypot(xx - p[0], yy - p[1]) < size * 1.25
                a = wrist(np.vstack([act * 2.3 * size * r.uniform(.96, 1.04) + r.normal(0, .12 * size, 2) for _ in range(passes)]), 3., 2.); out.append(dict(p=a @ A([[c, z], [-z, c]]) + p, w=.26))
        taken |= mine
    return out, (W, H)


# ---- a sheet that is dragged by the pen that writes on it
@njit(cache=True)
def _drag(P, row, pins, W, H, grip, slip, wide, h=3.):
    nx, ny = int(W / h) + 1, int(H / h) + 1; u = np.zeros((ny, nx, 2)); out = np.empty_like(P); hold = np.empty((ny, nx)); R = int(3 * wide / h)
    for j in range(ny):
        for i in range(nx):
            m = 1.
            for q in range(len(pins)): m = min(m, 1 - np.exp(-((i * h - pins[q, 0])**2 + (j * h - pins[q, 1])**2) / (2 * 16.**2)))
            hold[j, i] = m
    for n in range(len(P)):
        X = P[n].copy()
        for _ in range(3):
            fx, fy = min(max(X[0] / h, 0), nx - 1.001), min(max(X[1] / h, 0), ny - 1.001); i, j = int(fx), int(fy); a, b = fx - i, fy - j; X = P[n] - ((u[j, i] * (1 - a) + u[j, i + 1] * a) * (1 - b) + (u[j + 1, i] * (1 - a) + u[j + 1, i + 1] * a) * b)
        out[n] = X
        if n and row[n] == row[n - 1]:
            d = P[n] - P[n - 1]; i, j = int(X[0] / h), int(X[1] / h); s = u[min(max(j, 0), ny - 1), min(max(i, 0), nx - 1)]; big = np.sqrt((s**2).sum())
            if big > slip:                                        # it lets go
                for y in range(max(0, j - R), min(ny, j + R + 1)):
                    for x in range(max(0, i - R), min(nx, i + R + 1)): g = np.exp(-((x * h - X[0])**2 + (y * h - X[1])**2) / (2 * wide**2)); u[y, x] *= 1 - .85 * g
            else:
                for y in range(max(0, j - R), min(ny, j + R + 1)):
                    for x in range(max(0, i - R), min(nx, i + R + 1)): g = grip * hold[y, x] * np.exp(-((x * h - X[0])**2 + (y * h - X[1])**2) / (2 * wide**2)); u[y, x, 0] += g * d[0]; u[y, x, 1] += g * d[1]
    return out


def dragged(seed, w=4.4, gap=3.6, grip=.2, slip=15., wide=13., pins=5):
    """Even rows, on a loose sheet held by a few pins. The pen pulls the sheet along; now and then it slips back."""
    r = rg(seed); W, H = 300, 218; act = invent(r, 3); L = [res(wrist(p, 3., 2.), .5) for p in rows(act, W - 12, H - 14, w, w * .75, gap, 6, 6)]; P = np.vstack(L); row = np.repeat(np.arange(len(L)), [len(q) for q in L])
    X = _drag(P, row, r.uniform([20, 20], [W - 20, H - 20], (pins, 2)), W, H, grip, slip, wide); return [q for i in range(len(L)) for _, q in pieces(X[row == i], np.cumsum(np.r_[0, np.hypot(*np.diff(X[row == i], axis=0).T) > 4]))], (W, H)


# ---- two hands tied together
@njit(cache=True)
def _tied(A_, B_, m, late, L, k, dt=.25, nmax=900000):
    P = np.empty((2, nmax, 2)); S = np.zeros((2, 200, 4)); x = np.empty((2, 2)); v = np.zeros((2, 2)); x[0] = A_[0]; x[1] = B_[0]; ix = np.ones(2, np.int64); since = np.zeros(2); n = 0
    for h in range(2):
        for z in range(200): S[h, z, :2] = x[h]
    while n < nmax and (ix[0] < len(A_) or ix[1] < len(B_)):
        d = x[1] - x[0]; l = np.sqrt((d**2).sum()) + 1e-9; pull = max(0., l - L) * k
        for h in range(2):
            T_ = A_ if h == 0 else B_; f = d / l * pull * (1 - 2 * h)
            if ix[h] < len(T_):
                t = T_[ix[h]]; s = S[h, (n - late) % 200]; e = t - s[:2]; r = np.sqrt((e**2).sum()) + 1e-9; g = e / r * min(np.sqrt(2 * r / m) * .9, 5.) - s[2:]; G = np.sqrt((g**2).sum()) + 1e-9; f = f + g / G * min(1., 4 * G); since[h] += 1; q = t - x[h]
                if (q**2).sum() < 1. or since[h] > 90: ix[h] += 1; since[h] = 0
            v[h] += dt * (f - .06 * v[h]) / m; x[h] += dt * v[h]
        for h in range(2): S[h, (n + 1) % 200, :2] = x[h]; S[h, (n + 1) % 200, 2:] = v[h]; P[h, n] = x[h]
        n += 1
    return P[:, :n].copy()


def tied(seed, w=5.5, gap=5.2, rope=95., k=.02, m=3.4, late=3):
    """Two hands write the same rows, one from the top, one from the bottom, tied by a string too short for the sheet."""
    r = rg(seed); W, H = 218, 300; a, b = invent(r, 3), invent(r, 3); R = rows(a, W - 14, H - 16, w, w * .75, gap, 7, 7); Q = rows(b, W - 14, H - 16, w, w * .75, gap, 7, 7)[::-1]; fl = lambda L: np.vstack([p if i % 2 == 0 else p[::-1] for i, p in enumerate(L)])
    P = _tied(fl(R), fl(Q), m, late, rope, k); return [dict(p=P[0], w=.3), dict(p=P[1], w=.3, c=RED)], (W, H)


# ---- thread over thread
def poured_over(seed, thick=1.35, sp=3., slow=.62):
    """Threads poured down the sheet. Then threads poured across, which drag and coil wherever the first ones lie thick."""
    from scipy.ndimage import gaussian_filter
    r = rg(seed); W, H = 218, 300; out = []; f = nz(seed + 1, 5, 4.); D = np.zeros((H * 2 + 2, W * 2 + 2))
    def pour(L, B, V, th, flip, c):
        for j, y in enumerate(np.arange(7, B - 6, thick * sp)):
            g = V[min(int(y * 2), V.shape[0] - 1)]; m = int(L / .03 * 2.6); X = 7.; sp_ = np.empty(m)
            sp_ = pace(np.ascontiguousarray(g), m, L); p = coil(sp_, thick, th=th + .03 * j)[::4] * [-1, 1] + [7, y]; e = np.flatnonzero(p[:, 0] > L - 6); p = p[:e[0]] if len(e) else p; p = p[:, ::-1] if flip else p; out.append(dict(p=p, w=.28, c=c)); q = res(p, .4); o = (q[:, 0] > 0) & (q[:, 0] < W) & (q[:, 1] > 0) & (q[:, 1] < H); np.add.at(D, ((q[o, 1] * 2).astype(int), (q[o, 0] * 2).astype(int)), 1.)
    from fill_poured_gen import pace
    x, y = np.meshgrid(np.arange(W * 2 + 2) / 2 / W, np.arange(H * 2 + 2) / 2 / H); pour(H, W, np.clip(.86 + .075 * f(x, y), .3, .955).T, .4, True, INK)
    d = gaussian_filter(D, 5); d = np.clip((d - np.quantile(d, .3)) / (np.quantile(d, .97) - np.quantile(d, .3)), 0, 1); D[:] = 0; pour(W, H, np.clip(.94 * (1 - slow * d**.8), .15, .95), 1.3, False, BLUE); return out, (W, H)


if __name__ == "__main__":
    import sys
    K = dict(d01_butterfly=(butterfly2, 3, {}), d02_butterfly_loose=(butterfly2, 5, dict(gap=5.4, reach=90, bend=.012)), d03_butterfly_four=(butterfly2, 7, dict(runs=4, reach=60)),
        d04_crowd=(crowded, 1, {}), d05_crowd_twice=(crowded_twice, 2, dict(size=(300, 218), n=100)), d06_fallen=(fallen, 1, {}), d07_ages=(ages, 1, {}), d08_dragged=(dragged, 1, {}), d09_tied=(tied, 1, {}), d10_poured_over=(poured_over, 1, {}))
    for n, (f, s, k) in K.items():
        if len(sys.argv) < 2 or n[:3] in sys.argv[1:]: go(f, "o-" + n, s, **k)
