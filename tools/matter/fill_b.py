from fill_core import *

def b01_frottage():
    # the sheet lies on something. the same small act is done everywhere; the nib slides off what is underneath
    W, H = 300, 218
    def h(x, y):
        a = np.exp(-(abs(np.hypot(x - 105, y - 100) - 46) / 3.2)**2); b = np.exp(-(np.maximum(sdbox(x, y, 185, 120, 62, 9, .35), 0) / 3)**2)
        c = np.exp(-(abs(sdbox(x, y, 218, 62, 34, 22, -.2)) / 2.6)**2); d = np.exp(-(np.maximum(np.hypot(x - 105, y - 100) - 11, 0) / 2.6)**2)
        return np.maximum.reduce([a, b, c, d])
    s = []
    for y in np.arange(10, 214, 5.):
        I = res(np.vstack([ACTS["key"] * [5.2, 3.9] + [x, y] for x in np.arange(8, 290, 5.2)]), .3); p = I[0].copy(); u = np.zeros(2); out = np.empty_like(I)
        gx = lambda q: (h(q[0] + .4, q[1]) - h(q[0] - .4, q[1])) / .8; gy = lambda q: (h(q[0], q[1] + .4) - h(q[0], q[1] - .4)) / .8
        for i in range(len(I)):
            u = .55 * u + .3 * (I[i] - p) - 2.6 * A([gx(p), gy(p)]); p = p + u; out[i] = p
        s.append(dict(p=out, w=.3))
    return s, (W, H), {}

def b02_four_species():
    # four acts, one at each corner, and everything between them; drawn by a hand that is a little too heavy
    n = 60; C = [even(ACTS[k], n) for k in ("key", "crook", "chair", "latch")]; s = []
    for j in range(24):
        v = j / 23; P = []
        for i in range(34): u = i / 33; P.append((1 - v) * ((1 - u) * C[0] + u * C[1]) + v * ((1 - u) * C[2] + u * C[3])); P[-1] = P[-1] * [8.3, 6.4] + [9 + 8.3 * i, 14 + 8.4 * j]
        p = np.vstack(P)[::3]; s.append(dict(p=sprung(res(p, .25), .2, .35), w=.3))
    return s, (300, 218), {}

def b03_knit():
    # stitches hang from stitches; yarn is not dealt out evenly; one or two were dropped
    W, H = 300, 218; nx, ny = 40, 34; r = rg(3); f = nz(33, 6, 7.); X = np.zeros((ny + 1, nx + 1, 2)); s = []
    X[0] = np.c_[np.linspace(12, 288, nx + 1), np.full(nx + 1, 12.)]; drop = {(6, 11), (13, 27), (15, 6)}; gone = set()
    for j in range(ny):
        ln = 1 + .42 * f(np.arange(nx + 1) / nx, j / ny); row = X[j].copy(); row[:, 1] += 5.7 * ln
        for i in range(nx + 1):
            if (j, i) in drop: gone.add(i)
            if i in gone: row[i, 1] += 1.5
        g = np.diff(row[:, 0]); g = 6.9 * (.5 * ln[1:] + .5 * ln[:-1]); g *= 276 / g.sum(); row[:, 0] = .5 * row[:, 0] + .5 * (12 + np.r_[0, np.cumsum(g)]); row[:, 1] = np.convolve(np.pad(row[:, 1], 1, "edge"), [.2, .6, .2], "valid"); X[j + 1] = row
        P = []
        for i in range(nx):
            c, d = X[j, i] * .5 + X[j, i + 1] * .5, X[j + 1, i] * .5 + X[j + 1, i + 1] * .5; w = np.linalg.norm(X[j + 1, i + 1] - X[j + 1, i]); 
            if i in gone: P += [d + [-w * .4, 1], d + [w * .4, -1]]; continue
            u = c - d; P += [d + [-w * .55, .3], d + [-w * .12, 0] + .15 * u, d + [-w * .34, 0] + .8 * u, d + [-w * .2, 0] + 1.28 * u, d + [w * .2, 0] + 1.28 * u, d + [w * .34, 0] + .8 * u, d + [w * .12, 0] + .15 * u]
        from scipy.interpolate import splprep, splev
        t, _ = splprep(A(P).T, s=0, k=3); s.append(dict(p=A(splev(np.linspace(0, 1, len(P) * 7), t)).T, w=.35))
    return s, (W, H), dict(seed=3)

def b04_clerks():
    # a rule reads the three marks above and says which act comes next; a heavy hand writes them down
    r = rg(41); nx, ny = 46, 32; R = r.integers(0, 4, 64); c = r.integers(0, 4, nx); K = [A([[0, 0], [1, 0]]), ACTS["key"], ACTS["chair"] * [1, .8], ACTS["latch"]]; s = []
    for j in range(ny):
        P = np.vstack([K[c[i]] * [6.2, 5.] + [8 + 6.2 * i, 12 + 6.3 * j] for i in range(nx)]); k = np.arange(len(P)) / len(P)
        s.append(dict(p=heavyf(P, 3 + 5 * k, 2 + 3 * k, np.full(len(P), .8), still=1.), w=.3)); c = R[np.roll(c, 1) * 16 + c * 4 + np.roll(c, -1)]
    return s, (300, 218), dict(seed=41)

def b05_doubt():
    # one line crossing the sheet over and over. where it isn't sure it goes back and tries that bit again, slightly beside itself
    W, H = 300, 218; r = rg(5); s = []
    dt = lambda x, y: np.exp(-(sdbox(x, y, 120, 96, 50, 26, .5) / 9)**2) + .9 * np.exp(-(sdbox(x, y, 210, 128, 24, 52, -.3) / 7)**2)
    P = []; y = 8.; d = 1
    while y < 210:
        x = 8. if d > 0 else 292.; yy = y; P.append((x, y)); done = 0.
        while 8 <= x <= 292:
            q = float(dt(x, y)); done += q * .62; x += d * 1.6; P.append((x, yy))
            if done > 1.5:
                n = 2 + int(5 * q); 
                for i in range(n):
                    b = d * r.uniform(5, 13) * (1 - i / (n + 3)); P.append((x - b, yy + r.normal(0, .8))); P.append((x + d * 1.5, yy + r.normal(0, .8)))
                done = 0; x += d * 3
            yy += .1 * (y - yy)
        y += 3.6; d = -d
    s.append(dict(p=sprung(res(A(P), .3), .35, .5), w=.3)); return s, (W, H), dict(seed=5)

def b06_crammed():
    # each row is a strip longer than its shelf. it has to go somewhere
    import math
    W, H = 300, 218; r = rg(6); s = []; f = nz(66, 5, 5.)
    @njit(cache=True)
    def relax(p, L, top, bot, it, k):
        n = len(p)
        for t in range(it):
            for i in range(1, n - 1):  # bending
                p[i, 0] += k * (.5 * (p[i - 1, 0] + p[i + 1, 0]) - p[i, 0]); p[i, 1] += k * (.5 * (p[i - 1, 1] + p[i + 1, 1]) - p[i, 1])
            for i in range(n - 1):
                dx = p[i + 1, 0] - p[i, 0]; dy = p[i + 1, 1] - p[i, 1]; d = math.sqrt(dx * dx + dy * dy) + 1e-9; g = .5 * (d - L[i]) / d
                if i > 0: p[i, 0] += g * dx; p[i, 1] += g * dy
                if i < n - 2: p[i + 1, 0] -= g * dx; p[i + 1, 1] -= g * dy
            for i in range(n): p[i, 1] = min(max(p[i, 1], top), bot)
            if t % 4 == 0:  # it can't lie on itself
                for i in range(n):
                    for j in range(i + 4, min(n, i + 90)):
                        dx = p[j, 0] - p[i, 0]; dy = p[j, 1] - p[i, 1]; q = dx * dx + dy * dy
                        if 1e-9 < q < 1.44:
                            d = math.sqrt(q); g = .3 * (1.2 - d) / d
                            if i > 0: p[i, 0] -= g * dx; p[i, 1] -= g * dy
                            if j < n - 1: p[j, 0] += g * dx; p[j, 1] += g * dy
        return p
    for j in range(17):
        y = 10 + 12 * j; n = 1100; u = np.linspace(0, 1, n); p = np.c_[8 + 284 * u, y + 5 + r.normal(0, .3, n)]; L = 284 / n * (1 + 3.2 * np.clip(.35 + f(u * 1.3, j / 17), 0, 1))[:-1]
        for k in range(12): p = relax(p, 284 / n + (L - 284 / n) * (k + 1) / 12, y, y + 11, 90, .12)
        s.append(dict(p=p, w=.35))
    return s, (W, H), dict(seed=6)

def b07_honey():
    from fill_honey import coil
    s = []; f = nz(7, 5, 4.)
    for j, y in enumerate(np.arange(12, 212, 6.4)):
        m = 160000; Y = y / 218; pos = np.linspace(0, 1, m); V = np.clip(.62 + .42 * f(pos * 1.1, Y), .2, .96)
        p = coil(V, 2.3); p = A([-1, 1]) * p[::6]; p = p[p[:, 0] < 284]; s.append(dict(p=p + [9, y], w=.28))
    return s, (300, 218), dict(seed=7)

def b08_rake_kin():
    # the inherited marks, drawn with four nibs held together
    n = 90; a0 = even(ACTS["crook"], n); Q, E = kin(lambda i, j: a0, 15, 12, w=.13, cap=1.1); s = []
    for j in range(12):
        p = np.vstack([E[j, i] * [18.5, 14] + [12 + 18.5 * i, 24 + 16.4 * j] for i in range(15)]); p = sprung(res(p, .3), .2, .5)
        for q in rake(p, (-3, -2.1, -1.2, .6, 1.2, 2.9), .03): s.append(dict(p=q, w=.25))
    return s, (300, 218), {}

def b09_three_pens():
    # the same rows meant three times, by three hands of different stiffness
    n = 90; a0 = even(ACTS["step"], n); s = []
    for c, w, cw in ((RED, .13, 9.5), (BLUE, .19, 9.62), (OLIVE, .3, 9.4)):
        Q, E = kin(lambda i, j: a0, 30, 22, w=w, cap=1.0, left=.45)
        for j in range(22): s.append(dict(p=np.vstack([E[j, i] * [cw, 8] + [8 + i * cw, 14 + 9 * j] for i in range(30)]), w=.35, c=c))
    return s, (300, 218), {}

def b10_calm_shoulder():
    # tool-4 small and everywhere, the shoulder drifting right under the page
    s = []; w = res(np.vstack([ACTS["latch"] * [6, 4.6] + [x, 0] for x in np.arange(6, 292, 6)]), .35)
    for j in range(34):
        b = A([60 + 6. * j, 250 - 3. * j]); I = w + [0, 10 + 6.1 * j]; f = lambda h: arm(h, b, 190, 165, d1=-1.4, d2=1.1, play1=.004, play2=.012); a = I + .3 * (I - f(I)); e = a - I
        e -= e.mean(0); l = np.hypot(*e.T); e *= (np.minimum(l, 9) / (l + 1e-9))[:, None]; a = I + e; s.append(dict(p=a, w=.28)); w = a - [0, 10 + 6.1 * j]
    return s, (300, 218), {}
if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k[0] == "b" and k[1:3].isdigit() and (len(sys.argv) < 2 or k[1:3] in sys.argv[1:]): go(f)
