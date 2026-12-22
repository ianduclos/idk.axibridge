from fill_core import *
def rows_act(act, x0, x1, ys, w, h):
    return [np.vstack([act * [w, h] + [x, y] for x in np.arange(x0, x1 - w * .5, w)]) for y in ys]

def a01_weight_both_ways():
    # mass grows down the sheet, lateness grows across it, nothing else changes
    s = []; W, H = 300, 218
    for y in np.arange(14, 210, 7.6):
        P = rows_act(ACTS["key"], 8, 292, [y], 9., 6.2)[0]; u, v = P[:, 0] / W, P[:, 1] / H
        s.append(dict(p=heavyf(P, 3 + 26 * v * (.4 + u), 1 + 26 * u * (.3 + v), np.full(len(P), .9), still=.9), w=.3))
    return s, (W, H), {}

def a02_stereogram():
    # every mark is its left neighbour hopped one pitch, less the depth of something that is there
    W, H = 300, 218; P0 = 21.; r = rg(2); s = []
    def d(x, y):
        a = np.clip(1 - np.hypot((x - 175) / 85, (y - 105) / 72)**2, 0, 1)**.5
        b = np.where((abs(x - 150 - .5 * (y - 105)) < 34) & (abs(y - 118) < 46), 1., 0)
        return 3.6 * a + 2.2 * b
    for j, y in enumerate(np.arange(10, 214, 3.4)):
        n = 7; g = np.c_[np.sort(r.uniform(0, P0, n)), r.uniform(-4.2, 3.2, n)]; g = np.vstack([g, [P0 + g[0, 0], g[0, 1]]]); g = res(g, .5)
        R = [g + [-14, y]]
        while R[-1][:, 0].min() < W: q = R[-1]; R.append(np.c_[q[:, 0] + P0 - d(q[:, 0] + P0 / 2, q[:, 1]), q[:, 1]])
        p = np.vstack(R); p = p[(p[:, 0] > 4) & (p[:, 0] < W - 4)]; s.append(dict(p=p, w=.28))
    return s, (W, H), dict(seed=2)

@njit(cache=True)
def coil(V, n, Rc, ds=.04, th=0.3, seed=0):
    """Thread of honey falling on a moving sheet (geometric model). V: sheet speed over thread speed, per step. returns laid thread in belt frame."""
    x = .3 * Rc; y = 0.; out = np.empty((n, 2)); X = 0.
    for i in range(n):
        r = np.sqrt(x * x + y * y) + 1e-9; psi = np.arctan2(y, x); f = th - psi; b = .715
        k = np.sqrt(r / Rc) / Rc * (1 + b * b * np.cos(f) * r / Rc) / (1 + b * np.cos(f) * r / Rc + 1e-6) * np.sin(f)
        th += k * ds; x += (np.cos(th) + V[i]) * ds; y += np.sin(th) * ds; X += V[i] * ds
        # position on the sheet: where it was laid, minus what the sheet has moved since
        out[i, 0] = x - X; out[i, 1] = y
        x_, y_ = x, y
    return out
def a03_honey():
    # one thread falling on a sheet that moves faster and slower than it falls
    s = []; f = nz(5)
    for j, y in enumerate(np.arange(16, 210, 11.)):
        V = np.empty(200000); V[:] = 0; t = np.linspace(0, 1, 200000)
        V = np.clip(.55 + .5 * f(t * 1.6, y / 218), .12, 1.15)
        p = coil(V, len(V), 2.6); p[:, 0] = -p[:, 0]; p = p[p[:, 0] < 280][::4]; s.append(dict(p=p + [10, y], w=.3))
    return s, (300, 218), dict(seed=5)

def a04_left_and_above():
    # each mark averages the one at its left (what came out) and the one above (what the hand had to do), then a springy hand draws it
    r = rg(4); n = 90; nx, ny = 30, 22; a0 = res(ACTS["step"], .005); a0 = np.c_[np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(a0)), a0[:, 0]), np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(a0)), a0[:, 1])]
    tool = lambda p: sprung(np.ascontiguousarray(p), .16, .3)
    Q = {}; E = {}; s = []; cw, ch = 9.4, 9.
    for j in range(ny):
        row = []
        for i in range(nx):
            L = Q.get((j, i - 1), a0); U = E.get((j - 1, i), a0); I = .5 * L + .5 * U
            aim = I + .8 * (I - tool(I)); q = tool(aim); e = aim
            e = e - np.linspace(0, 1, n)[:, None] * (e[-1] - [1, 0]) - (1 - np.linspace(0, 1, n)[:, None]) * e[0]
            q = q - np.linspace(0, 1, n)[:, None] * (q[-1] - [1, 0]) - (1 - np.linspace(0, 1, n)[:, None]) * q[0]
            m = max(1, abs(e - a0).max() / 1.4); e = a0 + (e - a0) / m
            Q[j, i] = q; E[j, i] = e; row.append(e * [cw, ch * .8] + [9 + i * cw, 14 + j * ch])
        s.append(dict(p=np.vstack(row), w=.3))
    return s, (300, 218), dict(seed=4)

def a05_debt():
    # tone is owed. it can only be paid in whole things, each with a price; what isn't paid is owed by the row below
    W, H = 300, 218; r = rg(5)
    def tone(x, y):  # light on something with three faces
        a = ((x - 60) / 1 + (y - 40) * .4); 
        t = .12 + 0 * x
        t = np.where((x > 70) & (x < 160) & (y > 50 + (x - 70) * .2) & (y < 175 + (x - 70) * .1), .55, t)
        t = np.where((x >= 160) & (x < 235) & (y > 68 - (x - 160) * .35) & (y < 184 - (x - 160) * .5), .98, t)
        return t
    things = [(5, A([[0, 0], [.3, -1.6], [.5, 0]])), (17, A([[0, 0], [0, -2.6], [2.2, -2.6], [2.2, 1], [.6, 1], [.6, 0]])),
        (34, A([[0, 0], [-1, -3], [3, -3], [3, 1.4], [-1, 1.4], [-1, -1.6], [2, -1.6], [2, 0], [.4, 0]])),
        (64, A([[0, 0], [4, -3.4], [-1, -3], [4, 2], [-1.4, 1.6], [3.4, -1], [-1, -1], [4, .8], [0, 2.4], [2, -3.8], [1.2, 2], [3, .4], [.5, 0]]))]
    nx = 300; owe = np.zeros(nx + 40); s = []
    for j, y in enumerate(np.arange(10, 214, 5.2)):
        nxt = np.zeros(nx + 40); P = [[6, y]]; x = 6.; debt = 0
        while x < W - 6:
            debt += tone(x, y) * 7.5 + owe[int(x)]; owe[int(x)] = 0
            k = [q for q in things if q[0] <= debt]
            if k and (debt > 34 or len(k) < 2 or r.random() < .3):
                c, g = k[-1]; P += list(g + [x, y]); debt -= c; x += .5
            nxt[int(x) - 2:int(x) + 3] += debt * .5 / 5; debt *= .5; P.append([x, y]); x += 1.
        owe = nxt; s.append(dict(p=A(P), w=.28))
    return s, (W, H), dict(seed=5)

def a06_rake():
    # a rake of five unequal nibs does the act; it is heavy and turns late
    s = []; off = A([-3.4, -2.6, -.4, 1.1, 1.5, 3.6])
    for j, y in enumerate(np.arange(24, 205, 17.)):
        P = rows_act(ACTS["step"], 14, 280, [y], 17., 13.)[0]; p = heavyf(P, np.full(len(P), 9 + 2. * j), np.full(len(P), 6 + j), np.full(len(P), 1.2), still=.9)
        th = np.zeros(len(p)); a = 0.
        d = np.gradient(p, axis=0)
        for i in range(len(p)):
            b = np.arctan2(d[i, 1], d[i, 0]); a += .02 * np.sin(b - a); th[i] = a + .9
        for o in off: s.append(dict(p=p + np.c_[np.cos(th), np.sin(th)] * o, w=.25))
    return s, (300, 218), {}

def a07_magnifier():
    # small marks on a grid, small windows on almost the same grid. from far, one enormous mark
    W, H = 260, 260; p1, p2 = 5., 5.16; s = []; g = ACTS["crook"] - [.5, -.4]
    for j in range(52):
        for i in range(52): s.append(dict(p=g * 3.6 + [(i + .5) * p1, (j + .5) * p1], w=.3))
    t = .02
    for j in range(51):  # the window sheet: short dark bars leaving holes
        for i in range(51):
            c = A([(i + .5) * p2, (j + .5) * p2]); 
            for o in (-1.55, -1.15, 1.15, 1.55): s.append(dict(p=A([c + [-2.2, o], c + [2.2, o]]), w=.42)); 
    return s, (W, H), {}

def a08_turning_debt():
    # each act turns a little more than it should; the turns are not allowed to be kept, and are given back when the hand can't carry more
    s = []; W, H = 300, 218; owed = 0.; r = rg(8); over = nz(8)
    for j, y in enumerate(np.arange(14, 212, 8.)):
        P = []; x = 8.
        while x < 290:
            g = ACTS["chair"] * [7., 6.]; a = .35 * over(x / 300, y / 218) + .06; owed += a
            c, q = np.cos(owed * .35), np.sin(owed * .35); P.append((g - [3, 0]) @ A([[c, q], [-q, c]]) + [x + 3, y]); x += 6.6
            if abs(owed) > 5.5:
                t = np.linspace(0, owed * 2, 160); R = 5.5 * (1 - t / (owed * 2)) ; P.append(np.c_[x + R * np.sin(t), y - 3 - R * np.cos(t)]); owed *= -.12; x += 5
        s.append(dict(p=np.vstack(P), w=.3))
    return s, (W, H), dict(seed=8)

def a09_fitted():
    # each thing fits what is already there and must be as big as every other thing, so its foot takes what its head left
    W, H = 300, 218; N = 600; xs = np.linspace(6, 294, N); top = np.full(N, 8.) ; r = rg(9); s = []; cut = np.sort(r.uniform(6, 294, 14))
    for j in range(15):
        f = nz(j + 90, 4, 7.); cut = np.r_[6, [c + 5 * f(c / 60, j * .3) for c in cut[(cut > 14) & (cut < 286)]], 294]; cut = np.sort(cut); k = [cut[0]]
        for c in cut[1:]:
            if c - k[-1] > 7: k.append(c)
        for c in range(1, len(k)):
            if k[c] - k[c - 1] > 34: k.append((k[c] + k[c - 1]) / 2 + 3)
        cut = np.sort(k); new = top.copy()
        for a, b in zip(cut[:-1], cut[1:]):
            m = (xs >= a) & (xs <= b); 
            if m.sum() < 6: continue
            area = 210.; h = np.clip(area / (b - a), 5, 24); t = top[m]; bot = np.full(m.sum(), t.mean() + h); bot += .3 * (t - t.mean())[::-1]; bot = np.maximum(bot, t + 3)
            P = np.vstack([np.c_[xs[m], t][3:-3], np.c_[xs[m], bot][3:-3][::-1]]); P = np.vstack([P, P[:1]]); P = clean(P, .7)
            q = heavyf(P, np.full(len(P), 5.), np.full(len(P), 3.), np.full(len(P), 1.), still=1.2); s.append(dict(p=q, w=.32)); new[m] = bot + 1.3
        top = new; cut = (cut[1:] + cut[:-1]) / 2
        if top.min() > 205: break
    return s, (W, H), dict(seed=9)

def a10_shoulder_field():
    # tool-4's inheritance edge to edge and small, the shoulder dragged sideways a little by each row
    r = rg(10); s = []; w = np.vstack([ACTS["latch"] * [7, 5] + [x, 0] for x in np.arange(6, 292, 7)]); w = res(w, .4); b = A([90., 120.])
    for j in range(30):
        I = w + [0, 12 + 6.8 * j]; a = I.copy(); f = lambda h: arm(h, b, 190, 165, d1=-3.2, d2=2.4, play1=.012, play2=.03)
        for _ in range(2): a = a + .4 * (I - f(a))
        e = a - I; b = b + [5., 0] + 6 * e.mean(0); s.append(dict(p=a, w=.28)); w = a - [0, 12 + 6.8 * j]
    return s, (300, 218), dict(seed=10)
if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k[0] == "a" and k[1:3].isdigit() and (len(sys.argv) < 2 or k[1:3] in sys.argv[1:]): go(f)
