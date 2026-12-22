from fill_e import *
from matplotlib.path import Path as MP

def changes(act, nx, ny, cw, ch, ah, x0=8, y0=12, th=.055, relax=.06, nib=None, side=False, w=.3, seed=None, **kw):
    """The inherited sheet, put down only where a mark isn't what the row above (or the mark at its left) already said."""
    n = 90; a0 = even(ACTS[act], n); Q, E = kin(lambda i, j: a0, nx, ny, **kw); s = []
    for j in range(ny):
        P = np.vstack([E[j, i] for i in range(nx)]); U = np.vstack([E[j - 1, i] if j else a0 * 0 for i in range(nx)]); d = np.hypot(*(P - U).T)
        if side: d = np.minimum(d, np.hypot(*(P - np.vstack([E[j, i - 1] if i else a0 * 0 for i in range(nx)])).T))
        on = np.convolve(d, np.ones(9) / 9, "same") > th / (1 + j * relax); p = P * [cw, ah] + np.c_[np.repeat(np.arange(nx), n) * cw + x0, np.full(len(P), y0 + ch * j)]; c = np.flatnonzero(np.diff(on.astype(int))) + 1
        for z in ([p] if nib is None else rake(p, nib, .04)): s += [dict(p=q, w=w) for q, a in zip(np.split(z, c), np.split(on, c)) if a[0] and len(q) > 4]
    return s
def f01_changes_tall(): return changes("chair", 24, 62, 8.4, 4.5, 7., w=.13, cap=lambda i, j: .5 + 1.1 * abs(np.sin(.17 * i - .06 * j)), nib=(-.9, -.3, .8)), (218, 300), {}
def f02_changes_both(): return changes("crook", 30, 52, 6.8, 5.5, 6.4, th=.12, relax=.03, side=True, cap=1.3), (218, 300), {}

def f03_poured_big():
    # few threads, thick honey, one thing underneath
    W, H = 300, 218; s = []; m = 90000
    for j, x in enumerate(np.arange(14, 290, 8.5)):
        g = np.linspace(0, H, 1500); d = np.minimum(sdbox(x, g, 128, 96, 62, 30, -.22), sdbox(x, g, 214, 112, 12, 60, .3)); p = coil(speed(.86 - .5 * sig(d, 3.), m, H), 2.6, th=.4 + .015 * j)[::4]; p = np.c_[p[:, 1] + x, -p[:, 0] + 8]; p = p[:np.argmax(p[:, 1] > H - 6) or None]; s.append(dict(p=p, w=.4))
    return s, (W, H), {}

def f04_buried():
    # rows come down like silt; three hard things were already lying there
    W, H = 218, 300; N = 700; X = np.linspace(4, W - 4, N); s = []; m, l = nz(91, 6, 6.), nz(92, 6, 6.); floor = np.full(N, float(H - 6)); ah, cw = 3.5, 4.4
    things = [A([[30, 294], [30, 226], [96, 212], [100, 294]]), A([[128, 150], [196, 172], [186, 206], [118, 184], [128, 150]]), A([[52, 120], [70, 60], [92, 66], [74, 126], [52, 120]])]; placed = [False] * 3
    def topof(T): y = np.full(N, 1e3); q = res(T, .2); k = np.clip(((q[:, 0] - 4) / (W - 8) * (N - 1)).astype(int), 0, N - 1); np.minimum.at(y, k, q[:, 1]); return minimum_filter1d(y, 5)
    order = [0, 1, 2]; nxt = 0
    for j in range(140):
        while nxt < 3 and floor[(X > things[order[nxt]][:, 0].min()) & (X < things[order[nxt]][:, 0].max())].mean() < things[order[nxt]][:, 1].max() - 2 or (nxt == 0):
            T = things[order[nxt]]; floor = np.minimum(floor, topof(T)); s.append(dict(p=T, w=.5)); nxt += 1
            if nxt == 3: break
        if np.median(floor) < 16: break
        P = np.vstack([ACTS["key"] * [cw, ah] + [x, 0] for x in np.arange(7, W - 9, cw)]); u = P[:, 0] / W; v = np.interp(P[:, 0], X, floor) / H; M = 3 + 9 * np.clip(.35 + m(u, v), 0, 1.2); L = np.minimum(1 + 9 * np.clip(.3 + l(u, v), 0, 1.2), .95 * M + 2)
        p = heavyf(P, M, L, np.full(len(P), .9), still=.9); p[:, 0] = np.clip(p[:, 0], 4, W - 4); k = np.clip(((p[:, 0] - 4) / (W - 8) * (N - 1)).astype(int), 0, N - 1); up = np.full(N, 1e3); lo = np.full(N, -1e3); np.minimum.at(up, k, p[:, 1]); np.maximum.at(lo, k, p[:, 1])
        up = minimum_filter1d(np.where(up > 900, -ah, up), 15); lo = maximum_filter1d(np.where(lo < -900, 0, lo), 15); b = gaussian_filter1d(minimum_filter1d(floor - lo, 9), 4) - .15; q = p + np.c_[np.zeros(len(p)), np.interp(p[:, 0], X, b)]; s += [dict(p=z, w=.28) for z in cut(q, lambda x, y: y > 5)]; floor = b + up
    return s, (W, H), dict(seed=91)

@njit(cache=True)
def indebted(tone, x0, x1, y, cw, ah, act, owe, m, price):
    """A heavy hand. It owes ink; the more it owes the later it sees. When it has overpaid it hardly lifts. What's left is owed by the row below."""
    K = 200; H = np.zeros((K, 4)); p = np.array([x0, y]); u = np.zeros(2); out = np.empty((60000, 2)); n = 0; debt = 0.; nc = int((x1 - x0) / cw); nxt = np.zeros(nc + 2)
    for j in range(K): H[j, :2] = p
    for c in range(nc):
        want = tone[c] * price; debt += want + owe[c]; laid = 0.; late = min(1.25 * m, max(1., debt / price * 7.)); amp = min(1.25, max(0., .25 + debt / price)); 
        for a in range(len(act)):
            t0 = x0 + (c + act[a, 0]) * cw; t1 = y + act[a, 1] * ah * amp; since = 0
            while since < 260 and n < 59999:
                r = (n - int(late)) % K; e0 = t0 - H[r, 0]; e1 = t1 - H[r, 1]; l = np.sqrt(e0 * e0 + e1 * e1) + 1e-9; sp = min(np.sqrt(2 / m * l) * .9, 6.); g0 = e0 / l * sp - H[r, 2]; g1 = e1 / l * sp - H[r, 3]; G = np.sqrt(g0 * g0 + g1 * g1) + 1e-9; k = min(1., G * 4) / G / m
                u[0] += .25 * (g0 * k - .05 * u[0] / m); u[1] += .25 * (g1 * k - .05 * u[1] / m); p[0] += .25 * u[0]; p[1] += .25 * u[1]; laid += .25 * np.sqrt(u[0]**2 + u[1]**2); q = (n + 1) % K; H[q, 0] = p[0]; H[q, 1] = p[1]; H[q, 2] = u[0]; H[q, 3] = u[1]; out[n] = p; n += 1; since += 1
                if np.sqrt((t0 - p[0])**2 + (t1 - p[1])**2) < .9 and np.sqrt(u[0]**2 + u[1]**2) < .9: break
        debt -= laid; debt = max(-3 * price, min(3 * price, debt)); nxt[max(c - 1, 0)] += .12 * debt; nxt[c] += .25 * debt; nxt[c + 1] += .12 * debt; debt *= .5
    return out[:n].copy(), nxt

def f05_owed():
    # a dark shape is ordered; the hand pays for it in ink, late, and the interest goes to the rows below
    W, H = 218, 300; s = []; cw = 4.6; nc = int(204 / cw); owe = np.zeros(nc + 2); x = 7 + cw * (np.arange(nc) + .5)
    for y in np.arange(12, 294, 4.6):
        t = .35 + .0 * x + 1.5 * sig(sdbox(x, y, 92, 98, 40, 52, .3), 2.) + 1.1 * sig(sdbox(x, y, 146, 186, 44, 20, -.5), 4.) - .3 * sig(sdbox(x, y, 100, 104, 14, 24, .3), 1.); p, owe = indebted(t, 7., 211., y, cw, 3.6, ACTS["key"], owe, 7., 14.); s.append(dict(p=p, w=.28))
    return s, (W, H), {}

def f06_repeat_with_depth():
    # a tangled strip, repeated ten times. each copy is the last one, moved a hair by something standing in the sheet
    W, H = 300, 218; T = 27.; m, l = nz(61, 5, 5.), nz(62, 5, 5.); S = []
    for y in np.arange(9, 216, 5.4):
        P = np.vstack([ACTS["key"] * [4.6, 4.4] + [x, y] for x in np.arange(-8, T + 8, 4.6)]); v = y / H; M = 3 + 13 * np.clip(.35 + m(P[:, 0] / 90, v), 0, 1.2); L = np.minimum(1 + 13 * np.clip(.4 + l(P[:, 0] / 90, v), 0, 1.2), .95 * M + 2); S += cut(heavyf(P, M, L, np.full(len(P), .9), still=.9), lambda x, y: (x > 0) & (x < T))
    dep = lambda x, y: 4.2 * np.clip(1 - np.hypot((x - 168) / 82, (y - 112) / 74)**2, 0, 1)**.5 - 2.6 * sig(sdbox(x, y, 176, 116, 20, 34, .5), .5); s = []
    for q in S:
        q = res(q, .3)
        for k in range(12):
            z = q + [6, 0]; br = np.flatnonzero(np.hypot(*np.diff(z, axis=0).T) > 1.) + 1; s += [dict(p=a, w=.28) for a in np.split(z, br) if len(a) > 2 and a[:, 0].max() < W - 4]; q = np.c_[q[:, 0] + T - dep(q[:, 0] + T / 2, q[:, 1]), q[:, 1]]
    return s, (W, H), dict(seed=61)

def f07_square():
    # one square, by itself
    s = [dict(p=q["p"] + [44, 58], w=.28) for q in changes("latch", 21, 34, 6., 3.7, 5., x0=2, y0=6, w=.28, cap=1.2)]
    F = res(A([[44, 52], [176, 52], [176, 192], [44, 192], [44, 49]]), .5); s.append(dict(p=F + .9 * (F - arm(F, (92, 150), 96, 84, d1=-6, d2=5, play1=.03, play2=.08)), w=.9)); return s, (218, 260), {}

def f08_late_knitter():
    # the pattern for a knit, followed by someone heavy who sees late
    W, H = 218, 300; s = []; loop = A([[-.55, .05], [-.12, -.1], [-.34, -.8], [-.2, -1.25], [.2, -1.25], [.34, -.8], [.12, -.1]]); m, l = nz(81, 5, 5.), nz(83, 5, 5.)
    for y in np.arange(18, 292, 7.4):
        P = np.vstack([loop * [9.5, 8.6] + [x, y] for x in np.arange(13, 208, 9.5)]); u, v = P[:, 0] / W, P[:, 1] / H; M = 2.5 + 9 * np.clip(.3 + m(u, v), 0, 1.2); L = np.minimum(1 + 11 * np.clip(.3 + l(u, v), 0, 1.2), M + 2); s.append(dict(p=heavyf(P, M, L, np.full(len(P), .8), still=.9), w=.35))
    return s, (W, H), dict(seed=81)
if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k[0] == "f" and k[1:3].isdigit() and (len(sys.argv) < 2 or k[1:3] in sys.argv[1:]): go(f)
