from fill_d import *
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, minimum_filter1d
sig = lambda d, w: 1 / (1 + np.exp(np.clip(d / w, -30, 30)))

def e01_hide():
    # raked marks over a crowd of buried things: a tube, a bracket, a ring, a plate
    W, H = 218, 300; n = 90; a0 = even(ACTS["chair"], n); nx, ny = 27, 34; Q, E = kin(lambda i, j: a0, nx, ny, w=.12, cap=lambda i, j: .35 + .9 * abs(np.sin(.21 * i + .13 * j)) ); s = []; cw, ch = 7.6, 8.2
    def h(x, y):
        z = sig(abs(np.hypot(x - 78, y - 88) - 38) - 7, .8); z = np.maximum(z, sig(sdbox(x, y, 128, 150, 76, 9, .9), .8)); z = np.maximum(z * .8, sig(sdbox(x, y, 156, 70, 22, 34, .15), .7) - .9 * sig(sdbox(x, y, 156, 74, 10, 20, .15), .7))
        return np.maximum(z, sig(sdbox(x, y, 72, 222, 36, 26, -.22), 2.) + .5 * sig(np.hypot(x - 66, y - 224) - 11, .8))
    G, K = relief(h, W, H)
    for j in range(ny):
        p = np.vstack([E[j, i] * [cw, ch * .8] + [6 + cw * i, 16 + ch * j] for i in range(nx)]); p = sprung(res(p, .2), .28, .5)
        for q in rake(p, (-1.3, -.8, -.3, .45, 1.1), .05): s.append(dict(p=rub(res(q, .25), G, K, .2, 1.7, .62), w=.22))
    return s, (W, H), {}

def settle(seed, W, H, cw=5., ah=3.7, act="key", mm=(3, 14, .35), ll=(1, 15, .3), gap=.15, w=.28, fall=0.):
    m, l = nz(seed, 6, 6.), nz(seed + 1, 6, 6.); s = []; N = 500; X = np.linspace(4, W - 4, N); floor = np.full(N, 6.)
    for j in range(150):
        if np.percentile(floor, 70) > H - 8: break
        P = np.vstack([ACTS[act] * [cw, ah] + [x, 0] for x in np.arange(7, W - 9, cw)]); u = P[:, 0] / W; v = np.interp(P[:, 0], X, floor) / H
        M = mm[0] + mm[1] * np.clip(mm[2] + m(u, v), 0, 1.2); L = np.minimum(ll[0] + ll[1] * np.clip(ll[2] + l(u, v), 0, 1.2), .95 * M + 2); p = heavyf(P, M, L, np.full(len(P), .9), still=.9); p[:, 0] = np.clip(p[:, 0], 4, W - 4)
        k = np.clip(((p[:, 0] - 4) / (W - 8) * (N - 1)).astype(int), 0, N - 1); up = np.full(N, 1e3); lo = np.full(N, -1e3); np.minimum.at(up, k, p[:, 1]); np.maximum.at(lo, k, p[:, 1])
        up = minimum_filter1d(np.where(up > 900, -ah * .6, up), 15); lo = maximum_filter1d(np.where(lo < -900, 0, lo), 15); b = gaussian_filter1d(maximum_filter1d(floor - up, 11), 9) + gap; q = p + np.c_[np.zeros(len(p)), np.interp(p[:, 0], X, b)]
        s += [dict(p=z, w=w) for z in cut(q, lambda x, y: y < H - 5)]; floor = b + lo
    return s
def e02_settle_fine(): return settle(71, 218, 300), (218, 300), dict(seed=71)
def e03_settle_other(): return settle(75, 300, 218, 4.4, 3.8, "crook", (3, 12, .3), (1, 12, .3)), (300, 218), dict(seed=75)

def e04_poured():
    # honey poured down the sheet; it coils where something is, and sometimes turns back
    W, H = 218, 300; s = []; m = 150000
    for j, x in enumerate(np.arange(8, 212, 2.6)):
        g = np.linspace(0, H, 1500); d = np.minimum.reduce([sdbox(x, g, 86, 92, 48, 26, .35), sdbox(x, g, 150, 168, 20, 58, .2), abs(np.hypot(x - 78, g - 206) - 28) - 6]); p = coil(speed(.85 - .56 * sig(d, 1.4), m, H), .9, th=.4 + .02 * j)[::4]; p = np.c_[p[:, 1] + x, -p[:, 0] + 6]
        p = p[:np.argmax(p[:, 1] > H - 6) or None]; s.append(dict(p=p, w=.25))
    return s, (W, H), {}

def e05_two_hands():
    # black and red are given the same rows. red only shows where the two hands part company
    W, H = 218, 300; r = []; k = []; m, l = nz(51, 5, 5.), nz(52, 5, 5.)
    for y in np.arange(12, 294, 4.6):
        P = np.vstack([ACTS["step"] * [5.6, 4.4] + [x, y] for x in np.arange(7, 208, 5.6)]); u, v = P[:, 0] / W, P[:, 1] / H; M = 3 + 11 * np.clip(.35 + m(u, v), 0, 1.2); L = np.minimum(1 + 11 * np.clip(.3 + l(u, v), 0, 1.2), .9 * M + 1.5); o = np.full(len(P), .9)
        k.append(dict(p=heavyf(P, M, L, o, still=.9), w=.42)); r.append(dict(p=heavyf(P, M * 1.05 + .1, L, o, still=.9), w=.36, c=RED))
    return r + k, (W, H), dict(seed=51)

def e06_only_changes():
    # the inherited sheet, but a stretch of a mark is put down only if it is not what the row above already said
    n = 90; a0 = even(ACTS["step"], n); nx, ny = 34, 42; cw, ch = 8.4, 4.9; Q, E = kin(lambda i, j: a0, nx, ny, w=.16, cap=1.5); s = []
    for j in range(ny):
        P = np.vstack([E[j, i] for i in range(nx)]); U = np.vstack([E[j - 1, i] if j else a0 * 0 for i in range(nx)]); d = np.hypot(*(P - U).T); on = np.convolve(d, np.ones(9) / 9, "same") > .055 / (1 + j * .06)
        p = P * [cw, 7.4] + np.c_[np.repeat(np.arange(nx), n) * cw + 8, np.full(len(P), 12 + ch * j)]; c = np.flatnonzero(np.diff(on.astype(int))) + 1; s += [dict(p=q, w=.3) for q, a in zip(np.split(p, c), np.split(on, c)) if a[0] and len(q) > 4]
    return s, (300, 218), {}

def dress(p, act, w, h):
    """Walk along p doing the act: length along the path, height across it."""
    p = res(p, .5); t = np.gradient(p, axis=0); t = np.c_[gaussian_filter1d(t[:, 0], 3), gaussian_filter1d(t[:, 1], 3)]; t /= np.hypot(*t.T)[:, None] + 1e-9; a = res(act * [w, h], .3); out = []
    for k in range(int(len(p) * .5 / w) - 1): u = np.clip((k * w + a[:, 0]) / .5, 0, len(p) - 1); i = u.astype(int); out.append(p[i] + t[i] * (u - i)[:, None] * .5 + np.c_[-t[i, 1], t[i, 0]] * a[:, 1:2])
    return np.vstack(out)
def e07_mark_of_marks():
    n = 200; a0 = even(ACTS["crook"], n); Q, E = kin(lambda i, j: a0, 3, 6, w=.055, z=.25, n=n, cap=lambda i, j: .3 + .4 * i + .1 * j); s = []
    for j in range(6):
        p = np.vstack([E[j, i] * [64, 32] + [13 + 64 * i, 52 + 40 * j] for i in range(3)]); s.append(dict(p=dress(sprung(res(p, .4), .09, .5), ACTS["key"], 2.6, 3.4), w=.25))
    return s, (218, 300), {}

def e08_no_outline():
    # five solids, each filled where its neighbour used to be, no outline anywhere
    from matplotlib.path import Path as MP
    W, H = 300, 218; r = rg(8); s = []; n = 90; Q, E = kin(lambda i, j: even(ACTS["crook"], n), 50, 40, w=.14, cap=1.1)
    def three(c, a, b, d): c, a, b, d = map(A, (c, a, b, d)); return [A([c, c + a, c + a + d, c + d, c]), A([c, c + b, c + b + d, c + d, c]), A([c, c + a, c + a + b, c + b, c])]
    S = [three((118, 78), (-64, -14), (52, -26), (6, 78)), three((212, 120), (-46, 10), (44, 20), (-8, 62)), three((84, 160), (-50, -26), (70, -16), (0, 34)), three((196, 62), (-20, -30), (66, -10), (3, 40))]; mv = A([[14, 9], [-17, 6], [9, -13], [-10, 12]], float)
    rows = [lambda y, j: np.vstack([E[j % 40, i] * [6, 4.6] + [6 + 6 * i, y] for i in range(49)]), lambda y, j: heavyf(np.vstack([ACTS["key"] * [4.2, 3.2] + [x, y] for x in np.arange(6, 292, 4.2)]), *(np.full(400, v) for v in (7., 6.5, .9)), still=.9), lambda y, j: np.vstack([ACTS["latch"] * [5., 2.8] + [x, y] for x in np.arange(6 + j % 5, 290, 5.)])]
    for q, z in zip(S, mv):
        for f, face in enumerate(q):
            P = MP(face + z * (f + .4)); lo, hi = P.vertices.min(0), P.vertices.max(0)
            for j, y in enumerate(np.arange(8, 214, (5.4, 3.7, 3.)[f])):
                if lo[1] - 6 < y < hi[1] + 6: s += [dict(p=c, w=.25) for c in cut(rows[f](y, j), lambda x, y: P.contains_points(np.c_[x, y]))]
    return s, (W, H), dict(seed=8)
if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k[0] == "e" and k[1:3].isdigit() and (len(sys.argv) < 2 or k[1:3] in sys.argv[1:]): go(f)
