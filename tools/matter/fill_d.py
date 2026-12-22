from fill_c import *

def d01_few_big():
    # same inheritance, five by six, a wide rake
    n = 200; a0 = even(ACTS["crook"], n); nx, ny = 4, 7; Q, E = kin(lambda i, j: a0, nx, ny, w=.055, z=.25, n=n, cap=lambda i, j: .3 + .35 * i + .12 * j); s = []; cw, ch = 48., 36.
    for j in range(ny):
        p = np.vstack([E[j, i] * [cw, ch * .8] + [13 + cw * i, 46 + ch * j] for i in range(nx)]); p = sprung(res(p, .4), .09, .5)
        for q in rake(p, A([-9, -8, -7.2, -6.6, -6.1, -2, -1.2, .4, 1, 5, 5.5, 6.2, 7.2, 8.6]), .016): s.append(dict(p=q, w=.28))
    return s, (218, 300), {}

def d02_rake_over_things():
    # the raked marks, and something under the sheet that some of the nibs find
    W, H = 300, 218; n = 90; a0 = even(ACTS["chair"], n); nx, ny = 26, 17; Q, E = kin(lambda i, j: a0, nx, ny, w=.12, cap=.75); s = []; cw, ch = 11., 11.6
    h = lambda x, y: np.maximum.reduce([1 / (1 + np.exp(np.clip(sdbox(x, y, *q) * 1.1, -30, 30))) for q in ((92, 100, 24, 66, .5), (196, 84, 58, 20, -.3), (214, 158, 20, 20, .7))])
    G, K = relief(h, W, H)
    for j in range(ny):
        p = np.vstack([E[j, i] * [cw, ch * .8] + [7 + cw * i, 19 + ch * j] for i in range(nx)]); p = sprung(res(p, .25), .24, .5)
        for q in rake(p, (-1.9, -1.2, -.5, .6, 1.6), .04): s.append(dict(p=rub(res(q, .25), G, K, .2, 2.4, .62), w=.25))
    return s, (W, H), {}

def d03_settling():
    # every row comes down until it touches the one above. calm rows pack; upset rows keep everyone off
    W, H = 218, 300; m, l = nz(71, 5, 6.), nz(72, 5, 6.); s = []; N = 420; X = np.linspace(4, 214, N); floor = np.full(N, 6.); j = 0
    from scipy.ndimage import gaussian_filter1d, maximum_filter1d, minimum_filter1d
    while floor.mean() < 285 and j < 90:
        P = np.vstack([ACTS["key"] * [6., 4.4] + [x, 0] for x in np.arange(7, 209, 6.)]); u = P[:, 0] / W; v = floor.mean() / H; M = 3 + 14 * np.clip(.35 + m(u, v), 0, 1.2); L = np.minimum(1 + 15 * np.clip(.3 + l(u, v), 0, 1.2), .95 * M + 2)
        p = heavyf(P, M, L, np.full(len(P), .9), still=.9); k = np.clip(((p[:, 0] - 4) / 210 * (N - 1)).astype(int), 0, N - 1); up = np.full(N, 1e3); lo = np.full(N, -1e3); np.minimum.at(up, k, p[:, 1]); np.maximum.at(lo, k, p[:, 1])
        up = np.where(up > 900, -3, up); lo = np.where(lo < -900, 0, lo); up = minimum_filter1d(up, 9); lo = maximum_filter1d(lo, 9)
        b = maximum_filter1d(floor - up, 13); b = gaussian_filter1d(b, 7) + .1; s.append(dict(p=p + np.c_[np.zeros(len(p)), b[k]], w=.28)); floor = b + lo + .1; j += 1
    return s, (W, H), dict(seed=71)

def d04_there_and_back():
    # rows drawn alternately from the left and from the right; each inherits from whoever came before, whichever side that was
    n = 90; a0 = even(ACTS["step"], n); nx, ny = 34, 27; cw, ch = 8.4, 7.4; E = {}; s = []; f = lambda p: sprung(np.ascontiguousarray(p), .15, .3)
    for j in range(ny):
        L = a0; row = [None] * nx
        for i in (range(nx) if j % 2 == 0 else range(nx - 1, -1, -1)):
            U = E.get((j - 1, i), a0); I = .5 * L + .5 * U; e = I + .8 * (I - f(I)); L = pin(f(e), n); e = pin(e, n); e = a0 + (e - a0) / max(1, abs(e - a0).max() / 1.1); E[j, i] = e[::-1] * [-1, 1] + [1, 0] if j % 2 else e; row[i] = E[j, i] * [cw, ch * .85] + [8 + cw * i, 13 + ch * j]
            E[j, i] = e
        s.append(dict(p=np.vstack(row), w=.3))
    return s, (300, 218), {}

def d05_someone_elses_edge():
    # a thing drawn once in outline. its three fills belong to where it used to be
    W, H = 300, 218; a = A([[70, 48], [168, 34], [176, 128], [84, 150], [70, 48]]); b = A([[168, 34], [232, 62], [236, 148], [176, 128]]); c = A([[84, 150], [176, 128], [236, 148], [150, 178], [84, 150]])
    from matplotlib.path import Path as MP
    s = [dict(p=p, w=.5) for p in (a, b, c)]; old = A([26., 11.]); R = A([[.985, .17], [-.17, .985]])
    ins = lambda P: (lambda x, y: MP((P - [150, 105]) @ R + [150, 105] + old).contains_points(np.c_[x, y]))
    n = 90; a0 = even(ACTS["crook"], n); Q, E = kin(lambda i, j: a0, 36, 26, w=.14, cap=1.1)
    for j in range(26): s += [dict(p=q, w=.25) for q in cut(np.vstack([E[j, i] * [6.5, 5] + [50 + 6.5 * i, 20 + 6.8 * j] for i in range(36)]), ins(a))]
    for y in np.arange(20, 200, 4.):
        P = np.vstack([ACTS["key"] * [4.4, 3.4] + [x, y] for x in np.arange(150, 290, 4.4)]); s += [dict(p=q, w=.25) for q in cut(heavyf(P, np.full(len(P), 7.), np.full(len(P), 6.5), np.full(len(P), .9), still=.9), ins(b))]
    for j, y in enumerate(np.arange(120, 215, 3.1)): s += [dict(p=q, w=.25) for q in cut(np.vstack([ACTS["latch"] @ A([[1, .5], [.0, 1]]) * [5.5, 3.] + [x, y - (x - 60) * .1] for x in np.arange(60 + j % 5, 290, 5.5)]), ins(c))]
    return s, (W, H), {}

def d06_colour_between():
    # three pens repeat one sheet. blue and red have each been moved by a different thing; black doesn't know
    W, H = 218, 300; s = []
    def push(x, y, B, amp):
        z = np.zeros((len(x), 2))
        for (cx, cy, w, h, a, r), v in zip(B, amp): z += np.clip(-sdbox(x, y, cx, cy, w, h, a) / r, 0, 1)[:, None] * v
        return z
    BR = [(82, 104, 46, 58, .3, 26), (150, 214, 34, 50, -.4, 8), (84, 236, 60, 12, .1, 5)]; BB = [(118, 130, 58, 34, -.35, 12), (140, 60, 22, 40, .6, 30), (120, 232, 40, 40, .2, 34)]; r = []; b = []; k = []
    for y in np.arange(9, 295, 3.5):
        P = np.vstack([ACTS["crook"] * [4., 3.] + [x, y] for x in np.arange(6, 211, 4.)]); q = res(P, .35)
        r.append(dict(p=q + push(*q.T, BR, A([[1.3, .4], [-.9, 1.1], [.2, -1.7]])), w=.36, c=RED)); b.append(dict(p=q + push(*q.T, BB, A([[-1.2, .7], [.8, 1.5], [1.7, -.4]])), w=.36, c=BLUE)); k.append(dict(p=P, w=.42))
    return r + b + k, (W, H), {}

def d07_slow_where_it_is():
    # honey again: the sheet moves at one speed and slows over what's underneath
    W, H = 300, 218; s = []; m = 130000; pos = np.linspace(0, 1, m)
    for j, y in enumerate(np.arange(8, 214, 3.)):
        x = np.zeros(m); xx = 0.; V = np.empty(m); grid = np.linspace(0, W, 1200); d = np.minimum.reduce([sdbox(grid, y, 110, 104, 40, 56, .4), sdbox(grid, y, 200, 90, 52, 18, -.5), abs(sdbox(grid, y, 190, 150, 34, 22, .2)) - 4]); v = .86 - .58 / (1 + np.exp(np.clip(d / 2, -30, 30)))
        V = speed(v, m, W); p = A([-1, 1]) * coil(V, .95, th=.4)[::4]; p = p[:np.argmax(p[:, 0] > 286) or None]; s.append(dict(p=p + [7, y], w=.25))
    return s, (W, H), {}
@njit(cache=True)
def speed(v, m, W):
    V = np.empty(m); X = 0.
    for i in range(m): V[i] = v[min(int(X / W * len(v)), len(v) - 1)]; X += V[i] * .03
    return V

def d08_magnified():
    # three pens, the same mark, three pitches that nearly agree
    W = 240; s = []; g = ACTS["crook"] - [.5, -.35]
    for c, p, w in ((BLUE, 4.0, .42), (RED, 4.11, .42), (INK, 4.05, .5)):
        for j in range(int(W / p)): s.append(dict(p=np.vstack([g * [p * .98, p * .8] + [(i + .5) * p, (j + .5) * p] for i in range(int(W / p))]), w=w, c=c))
    return s, (W, W), {}
if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k[0] == "d" and k[1:3].isdigit() and (len(sys.argv) < 2 or k[1:3] in sys.argv[1:]): go(f)
