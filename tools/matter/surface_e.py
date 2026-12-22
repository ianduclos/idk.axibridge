"""Surface, fifth probes (f1 as maker): any surface written on the ball, with a pen that has pressure; paper that remembers; hands with air."""
from surface_d import *
from surface_c import _crush
import surface_d as _d


def gof(f, name, seed=1, **k): go(f, "f-" + name, seed, **k)


# ---- the ball, seen from its centre outward: which triangle is outermost, and how far out it is
@njit(cache=True)
def _hull(X, T, nl, nb, sub):
    id_ = -np.ones((nb, nl), np.int64); far = np.zeros((nb, nl))
    for t in range(len(T)):
        a, b, c = X[T[t, 0]], X[T[t, 1]], X[T[t, 2]]
        for i in range(sub + 1):
            for j in range(sub + 1 - i):
                p = a + (b - a) * i / sub + (c - a) * j / sub; r = np.sqrt((p**2).sum()) + 1e-9; u = int((np.arctan2(p[1], p[0]) / (2 * np.pi) + .5) * nl) % nl; v = min(int(np.arccos(max(-1., min(1., p[2] / r))) / np.pi * nb), nb - 1)
                if r > far[v, u]: far[v, u] = r; id_[v, u] = t
    return id_, far


def ball2(seed, W, H, R=40., step=3.2, stiff=.12, steps=260, depth=.3, memory=None, keep=0.):
    """As ball(), but the paper can remember: `memory` is the seed of an earlier crumple, `keep` how much of its relief comes back."""
    r = rg(seed); nx, ny = int(W / step) + 1, int(H / step) + 1; u, v = np.meshgrid(np.linspace(0, W, nx), np.linspace(0, H, ny)); uv = np.c_[u.ravel(), v.ravel()]; id = np.arange(nx * ny).reshape(ny, nx); E = []
    for dx, dy, k in ((1, 0, 1.), (0, 1, 1.), (1, 1, .9), (-1, 1, .9), (2, 0, stiff), (0, 2, stiff), (4, 0, stiff * .6), (0, 4, stiff * .6)):
        a = id[:ny - dy, max(0, -dx):nx - max(0, dx)]; b = id[dy:, max(0, dx):nx - max(0, -dx)]; E.append(np.c_[a.ravel(), b.ravel(), np.full(a.size, k)])
    E = np.vstack(E); I, J = E[:, 0].astype(int), E[:, 1].astype(int); D = np.hypot(*(uv[I] - uv[J]).T); x, y = uv[:, 0] / W, uv[:, 1] / H
    z = lambda s: nz(s + 5, 6, 7.)(x, y); l = lambda s: nz(s + 8, 9, 11.)(x, y); m = seed if memory is None else memory
    Z = (1 - keep) * z(seed) + keep * z(m); Lm = (1 - keep) * l(seed) + keep * l(m); X = np.c_[uv - [W / 2, H / 2], 14 * Z]; sh = rg(m if keep > .5 else seed).permutation(len(I))
    q = np.linalg.qr(rg(m if keep > .5 else seed).normal(size=(3, 3)))[0]
    if memory is not None: a = (1 - keep) * 3.; c, s = np.cos(a), np.sin(a); q = q @ A([[c, s, 0], [-s, c, 0], [0, 0, 1.]]) @ np.linalg.qr(np.eye(3) + (1 - keep) * r.normal(size=(3, 3)))[0]
    X = _crush(X @ q, I[sh], J[sh], D[sh], E[sh, 2], A([np.hypot(W, H) / 2, R]), 1 - depth * np.clip(.5 + .6 * Lm, 0, 1), steps, seed if keep < .5 else m)
    a, b, c, d = id[:-1, :-1].ravel(), id[:-1, 1:].ravel(), id[1:, :-1].ravel(), id[1:, 1:].ravel(); return X, np.vstack([np.c_[a, b, c], np.c_[b, d, c]]), uv


def dashes(p, press, r, grain=1.6, d=.2):
    """Where the pen presses fully the line is whole; where it barely touches it breaks up."""
    n = len(p); m = int(n * d / grain) + 3; th = np.interp(np.arange(n) * d, np.arange(m) * grain, r.random(m)); return [q for on, q in pieces(p, press > th) if on and len(q) > 2]


def press_on_ball(X, T, uv, ll, r, reach=.0, soft=4., graze=.0, sub=34):
    """Write strokes given as (longitude, latitude) on the outside of the ball. The pen rides at a fixed height: it presses the high
    paper and loses the low. reach = how far below the highest paper the pen still presses fully (as a quantile of height), soft = mm over
    which it fades. Returns (piece on the open sheet, face up?, stroke index)."""
    nl, nb = 1000, 500; id_, far = _hull(X, T, nl, nb, sub); top = np.quantile(far[far > 0], 1 - reach) if reach < 1 else 0.; out = []
    for j, s in enumerate(ll):
        lon = s[:, 0] % (2 * np.pi); la = np.clip(s[:, 1], .01, np.pi - .01); d = np.c_[np.sin(la) * np.cos(lon - np.pi), np.sin(la) * np.sin(lon - np.pi), np.cos(la)]
        t = id_[np.minimum((la / np.pi * nb).astype(int), nb - 1), (lon / 2 / np.pi * nl).astype(int) % nl]; ok = t >= 0; tt = np.where(ok, t, 0); a, b, c_ = X[T[tt, 0]], X[T[tt, 1]], X[T[tt, 2]]; N = np.cross(b - a, c_ - a); dn = (d * N).sum(1)
        sc = (a * N).sum(1) / np.where(abs(dn) < 1e-9, 1e-9, dn); q = d * sc[:, None] - a; e1, e2 = b - a, c_ - a; d11, d12, d22 = (e1**2).sum(1), (e1 * e2).sum(1), (e2**2).sum(1); g1, g2 = (q * e1).sum(1), (q * e2).sum(1); de = d11 * d22 - d12**2 + 1e-12
        y, z = (d22 * g1 - d12 * g2) / de, (d11 * g2 - d12 * g1) / de; ok &= (y > -.25) & (z > -.25) & (y + z < 1.25); o = uv[T[tt, 0]] + y[:, None] * (uv[T[tt, 1]] - uv[T[tt, 0]]) + z[:, None] * (uv[T[tt, 2]] - uv[T[tt, 0]]); up = dn > 0
        cs = abs(dn) / (np.sqrt((N**2).sum(1)) + 1e-12); pr = np.clip(1 - (top - abs(sc)) / max(soft, 1e-6), 0, 1) if reach < 1 else np.ones(len(o)); pr = pr * np.clip((cs - graze * .5) / max(graze, 1e-6), 0, 1) if graze > 0 else pr
        jump = np.r_[True, np.hypot(*np.diff(o, axis=0).T) > 1.1]; key = np.cumsum(jump | np.r_[True, ok[1:] != ok[:-1]] | np.r_[True, up[1:] != up[:-1]])
        for _, idx in pieces(np.arange(len(o)), key):
            if ok[idx[0]] and len(idx) > 4: out += [(q_, up[idx[0]], j) for q_ in dashes(o[idx], pr[idx], r)]
    return out


def to_ball(strokes, w, h, R, lat=(.35, np.pi - .35), x0=0., y0=0.):
    """A flat drawing w wide (once round the ball) and h tall (from near one pole to near the other), as longitude and latitude."""
    return [np.c_[(p[:, 0] - x0) / w * 2 * np.pi, lat[0] + (p[:, 1] - y0) / h * (lat[1] - lat[0])] for p in (res(q, .2) for q in strokes)]


# ---- what gets written
def w_crowd(seed, R, mark=3., gap=3.3, **k):
    c = 2 * np.pi * R; h = (np.pi - .7) * R; n = int(c / mark); s, _ = crowded(seed, n=n, gap=gap, size=(c + 12, h + 14), **k); return to_ball(s, c, h - gap, R, x0=6, y0=9)


def w_until(seed, R, **k):
    c = 2 * np.pi * R; h = (np.pi - .7) * R; s, _ = strokes_until(seed, c + 14, h + 12, **k); return to_ball([p for p in s if p is not None and len(p) > 1], c, h, R, x0=7, y0=6)


def w_after(seed, R, **k):
    c = 2 * np.pi * R; h = (np.pi - .7) * R; s, _ = strokes_after(seed, c + 10, h + 9, **k); return to_ball([p for p in s if p is not None and len(p) > 1], c, h, R, x0=5, y0=5)


def w_rows(seed, R, w=5., gap=4.4):
    r = rg(seed); c = 2 * np.pi * R; h = (np.pi - .7) * R; return to_ball([wrist(p, 3., 2.) for p in rows(invent(r, 3), c, h, w, w * .75, gap)], c, h, R)


WRITE = dict(crowd=w_crowd, until=w_until, after=w_after, rows=w_rows)


def crumple(seed, write="crowd", times=1, R=40., reach=.5, soft=5., graze=0., keep=0., pens=(INK, RED, BLUE), back=None, stiff=.12, depth=.3, resist=0., same=False, wk=None):
    """Screwed into a ball, a surface written round the outside by a pen riding at one height, opened flat. `times` crumples, one pen each.
    keep = how much the paper remembers its first creases. resist = the later pen will not take where an earlier one already lies (mm)."""
    r = rg(seed); W, H = 218, 300; out = []; laid = None; wk = wk or {}
    for i in range(times):
        X, T_, uv = ball2(seed + 100 * i, W, H, R, stiff=stiff, depth=depth, memory=seed if i else None, keep=keep if i else 0.)
        o = press_on_ball(X, T_, uv, WRITE[write](seed if same else seed + 7 * i, R, **wk), r, reach, soft, graze); o = [(q, up) for q, up, _ in o if up or back]
        if resist > 0 and laid is not None:
            from scipy.spatial import cKDTree
            tr = cKDTree(laid); o = [(z, up) for q, up in o for on, z in pieces(q, tr.query(q)[0] > resist) if on and len(z) > 2]
        out += [dict(p=q, c=pens[i % len(pens)] if up else back) for q, up in o]; pts = np.vstack([q for q, _ in o]) if o else np.zeros((0, 2)); laid = pts if laid is None else np.vstack([laid, pts])
    return out, (W, H)


def w_lines(seed, R, gap=1.6):
    c = 2 * np.pi * R; h = (np.pi - .7) * R; return to_ball([A([[0, y], [c, y]]) for y in np.arange(0, h, gap)], c, h, R)


WRITE["lines"] = w_lines


# ---- pleats (straight folds), with a real surface written across the packet
def pleated(seed, write="crowd", bare=(.5, .8), back=RED, mark=3., gap=3.3, pleats=(3, 9), halves=(1, 4), **wk):
    """Folded flat until only part of it faces out; a surface written across the packet; opened. bare = how much stays unwritten."""
    W, H = 218, 300
    for t in range(600):
        r = rg([seed, t]); S = creased(r, W, H, r.integers(*pleats), (6, 30), r.integers(*halves)); lo, hi = packet(S); k = 2; im = Image.new("L", tuple(int(v) for v in (hi - lo) * k + 2)); d = ImageDraw.Draw(im); [d.polygon([tuple(v) for v in (P - lo) * k], fill=1) for P, *_ in S]; seen = np.asarray(im).sum() / k**2 / W / H
        if 1 - bare[1] < seen < 1 - bare[0]: break
    w, h = hi - lo
    if write == "crowd": L, _ = crowded(seed, n=max(8, int(w / mark)), gap=gap, size=(w + 12, h + 14), **wk); L = [p + lo - [6, 9] for p in L]
    elif write == "until": L, _ = strokes_until(seed, w + 14, h + 12, **wk); L = [p + lo - 7 for p in L if p is not None and len(p) > 1]
    else: L, _ = strokes_after(seed, w + 10, h + 9, **wk); L = [p + lo - 5 for p in L if p is not None and len(p) > 1]
    print("   bare", round(1 - seen, 3)); return [dict(p=q, c=INK if up else back) for _, q, up in written(S, L)[0] if up or back], (W, H)


# ---- rows undone from one end, and the thread pulled away (no heaps)
def pulled(seed, w=3.4, gap=3.5, hands=3, keep=.55, wild=.25, ripple=.5):
    """Each row is unpicked from the right as far as a ragged front; its thread is drawn taut to the hand that pulled it and off the sheet."""
    r = rg(seed); W, H = 300, 218; act = invent(r, 3) * [1, .9]; ys = np.arange(9, H - 6, gap); m = len(ys); f = nz(seed + 1, 5, 5.); y = ys / H
    fr = W * (keep + wild * f(0 * y, y * 1.6)) + np.cumsum(r.normal(0, 3., m)); fr = np.clip(fr + r.exponential(8, m) * r.choice([-1, 1], m), W * .15, W - 12); whole = r.random(m) < .08; out = []
    cut = np.sort(r.choice(np.arange(2, m - 1), hands - 1, False)); g = np.searchsorted(cut, np.arange(m), "right"); C = [A([np.clip(fr[g == h].max() + r.uniform(20, 70), 0, W - 15), ys[g == h].mean() + r.uniform(-25, 25)]) for h in range(hands)]; away = [r.uniform(-.5, .5) for _ in range(hands)]
    for j in range(m):
        n = int(((W - 8 if whole[j] else fr[j]) - 6) / w); P = wrist(np.vstack([act * [w, w * .8] + [6 + i * w, ys[j]] for i in range(n)]), 3., 2.)
        if whole[j]: out.append(P); continue
        c = C[g[j]]; e = P[-1]; d = np.hypot(*(c - e)); t = np.linspace(0, 1, max(8, int(d / .4)))[:, None]; nrm = A([-(c - e)[1], (c - e)[0]]) / (d + 1e-9); s = t[:, 0] * d
        a = e + (c - e) * t + nrm * (ripple * w * .5 * np.exp(-s / (d * .35 + 1)) * np.sin(2 * np.pi * s / (w * 1.9)))[:, None]; u = A([np.cos(away[g[j]]), np.sin(away[g[j]])]); far = (W + 5 - c[0]) / max(u[0], .2)
        b = c + u * np.linspace(0, far, 40)[:, None] + A([0, 1.]) * (np.linspace(0, 1, 40)**1.5 * (j - np.flatnonzero(g == g[j]).mean()) * .9)[:, None]; out.append(np.vstack([P, a[1:], b[1:]]))
    return out, (W, H)


if __name__ == "__main__":
    import sys
    P = dict(
        e01_crowd_ball=(crumple, 1, {}),
        e02_crowd_ball_whole=(crumple, 1, dict(reach=1.)),
        e03_crowd_ball_light=(crumple, 2, dict(reach=.15, soft=7.)),
        e04_until_ball=(crumple, 3, dict(write="until", wk=dict(bend=.012))),
        e05_after_ball=(crumple, 4, dict(write="after")),
        e06_crowd_twice_remembered=(crumple, 5, dict(times=2, keep=.8)),
        e07_crowd_twice_resist=(crumple, 6, dict(times=2, keep=.6, resist=1.2, same=True)),
        e08_crowd_twice_stranger=(crumple, 7, dict(times=2, keep=0.)),
        e09_rubbing=(crumple, 8, dict(write="lines", reach=.25, soft=9., graze=.5)),
        e10_rubbing_twice=(crumple, 9, dict(write="lines", times=2, keep=.7, reach=.3, soft=8.)),
        e11_pleated_crowd=(pleated, 1, {}),
        e12_pleated_crowd_bare=(pleated, 2, dict(bare=(.8, .93))),
        e13_pleated_until=(pleated, 3, dict(write="until", bend=.012, bare=(.6, .85))),
        e14_pulled=(pulled, 1, {}),
        e15_pulled_one_hand=(pulled, 2, dict(hands=1, keep=.4, wild=.4)),
        e16_tied_air=(tied, 1, dict(gap=11., w=7.5)),
        e17_tied_air_short=(tied, 2, dict(gap=14., w=9., rope=60.)),
        e18_tied_air_long=(tied, 3, dict(gap=9., w=6., rope=150., k=.008)),
    )
    for n, (f, s, k) in P.items():
        if len(sys.argv) < 2 or n[:3] in sys.argv[1:]: gof(f, n, s, **k)
