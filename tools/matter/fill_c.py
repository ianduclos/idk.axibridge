from fill_core import *
from fill_honey import coil

@njit(cache=True)
def rub(I, G, H, k, slip, keep):
    """Nib pulled along I over a relief whose gradient grids are G,H (0.5 mm cells). It slides off what is underneath."""
    p = I[0].copy(); u = np.zeros(2); o = np.empty_like(I); a, b = G.shape
    for i in range(len(I)):
        r = min(max(int(p[1] * 2), 0), a - 1); c = min(max(int(p[0] * 2), 0), b - 1)
        u[0] = keep * u[0] + k * (I[i, 0] - p[0]) - slip * H[r, c]; u[1] = keep * u[1] + k * (I[i, 1] - p[1]) - slip * G[r, c]; p += u; o[i] = p
    return o

def relief(fn, W, H):
    y, x = np.mgrid[0:H + .1:.5, 0:W + .1:.5]; h = fn(x, y); g, k = np.gradient(h, .5); return np.ascontiguousarray(g), np.ascontiguousarray(k)
rim = lambda d, w: np.exp(-(d / w)**2)

def c01_rubbing_soft():
    # several things under the sheet, one on another, some hard some soft
    W, H = 300, 218; f = nz(12, 6, .035)
    def h(x, y):
        z = 0 * x; B = [(96, 92, 58, 40, .3, 3.), (120, 118, 30, 62, -.25, 5.), (206, 84, 44, 26, -.5, 2.6), (188, 140, 70, 12, .12, 7.), (222, 128, 18, 48, .5, 4.)]
        for q in B:
            d = sdbox(x, y, *q[:5]) - 6; z = np.maximum(z * .86, z * .5 + 1 / (1 + np.exp(np.clip(d / q[5] * 2, -30, 30))) + .5 * rim(d + 7, q[5] * .7))
        return z + .25 * f(x, y)
    G, K = relief(h, W, H); s = []
    for y in np.arange(9, 215, 4.4):
        I = res(np.vstack([ACTS["key"] * [4.4, 3.5] + [x, y] for x in np.arange(6, 293, 4.4)]), .25); s.append(dict(p=rub(I, G, K, .2, 1.5, .62), w=.3))
    return s, (W, H), dict(seed=12)

def c02_rake_two_ways():
    # the rake, with less and less forgiveness to the right and downwards
    n = 90; a0 = even(ACTS["crook"], n); nx, ny = 22, 25; Q, E = kin(lambda i, j: a0, nx, ny, w=.13, cap=lambda i, j: .12 + 1.5 * (i / nx) * .6 + 1.1 * (j / ny)**2); s = []; cw, ch = 9.4, 10.8
    for j in range(ny):
        p = np.vstack([E[j, i] * [cw, ch * .85] + [7 + cw * i, 18 + ch * j] for i in range(nx)]); p = sprung(res(p, .25), .24, .5)
        for q in rake(p, (-1.7, -1.1, -.5, .5, 1.5), .04): s.append(dict(p=q, w=.25))
    return s, (218, 300), {}

def c03_hidden_registration():
    # red repeats the black sheet exactly, except where something moved it
    W, H = 300, 218; s = []; g = nz(31, 5, .02)
    def off(x, y):
        a = np.clip(-sdbox(x, y, 118, 104, 62, 44, .28) / 9, 0, 1); b = np.clip(-sdbox(x, y, 196, 122, 40, 62, -.35) / 14, 0, 1); return np.c_[1.35 * a - 1.0 * b, .9 * b + .5 * a * b]
    for y in np.arange(9, 214, 4.):
        P = np.vstack([ACTS["step"] * [4.3, 3.6] + [x, y] for x in np.arange(6, 292, 4.3)]); q = res(P, .4); s.append(dict(p=q + off(q[:, 0], q[:, 1]), w=.42, c=RED)); s.append(dict(p=P, w=.5))
    s = sorted(s, key=lambda d: "c" not in d); return s, (W, H), dict(seed=31)

def c04_honey_sheet():
    # the honey again, slower and closer, each row's sheet speed set by how far the row above wandered
    W, H = 218, 300; s = []; m = 120000; dv = np.zeros(200); f = nz(17, 4, 3.)
    for j, y in enumerate(np.arange(10, 292, 4.6)):
        pos = np.linspace(0, 1, m); V = np.clip(.74 + .2 * f(pos * 1.4, y / H) - .05 * np.interp(pos * 1.6, np.linspace(0, 1, 200), dv), .3, .97)
        p = A([-1, 1]) * coil(V, 1.5, th=.4 + .1 * j)[::5]; p = p[:np.argmax(p[:, 0] > 202) or None]; k = np.clip((p[:, 0] / 202 * 199).astype(int), 0, 199); dv = np.zeros(200); np.maximum.at(dv, k, abs(p[:, 1])); s.append(dict(p=p + [8, y], w=.28))
    return s, (W, H), dict(seed=17)

def c05_giving_back():
    # turning kept as a debt along the row and down the column at once
    W, H = 300, 218; nx, ny = 46, 34; o = np.zeros(nx); s = []; f = nz(85, 5, 5.)
    for j in range(ny):
        P = []; x0 = 9; run = 0.
        for i in range(nx):
            o[i] = .75 * o[i] + .25 * run + .16 + .5 * f(i / nx, j / ny); run = o[i]; a = o[i]; g = (ACTS["chair"] - [.45, 0]) * [6., 5.4]; c, q = np.cos(a), np.sin(a); z = A([x0 + 6.2 * i, 12 + 5.9 * j]); P.append(g @ A([[c, q], [-q, c]]) + z)
            if abs(a) > 3.0: t = np.linspace(0, 3.2 * a, 90); R = 5.2 * (1 - t / (3.2 * a)); P.append(np.c_[R * np.sin(t), -R * np.cos(t)] + z); o[i] = run = 0.
        s.append(dict(p=np.vstack(P), w=.28))
    return s, (W, H), dict(seed=85)

def c06_wandering_weight():
    # the first probe, with the weight and the lateness left to wander
    W, H = 218, 300; s = []; m, l = nz(61, 5, 5.), nz(62, 5, 5.)
    for y in np.arange(13, 292, 6.2):
        P = np.vstack([ACTS["key"] * [7.2, 5.2] + [x, y] for x in np.arange(7, 208, 7.2)]); u, v = P[:, 0] / W, P[:, 1] / H; M = 4 + 15 * np.clip(.4 + m(u, v), 0, 1.3); L = np.minimum(1 + 15 * np.clip(.35 + l(u, v), 0, 1.2), .95 * M + 2)
        s.append(dict(p=heavyf(P, M, L, np.full(len(P), .9), still=.9), w=.28))
    return s, (W, H), dict(seed=61)
if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k[0] == "c" and k[1:3].isdigit() and (len(sys.argv) < 2 or k[1:3] in sys.argv[1:]): go(f)
