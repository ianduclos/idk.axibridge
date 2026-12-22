"""Surface, third probes: paper that was elsewhere, faults that travel, and hands with a wrist."""
import heapq
from surface_b import *
from fill_core import heavyf
from fill_honey import coil


def wrist(P, m=3., late=1., z=.9):
    """Corners followed by a hand with some weight that sees a little late."""
    P = np.ascontiguousarray(P, float); n = len(P); o = np.ones(n); return heavyf(P, m * o, late * o, z * o, still=.9, give=130)


# ---- strokes that stop at what they meet
@njit(cache=True)
def _until(c, a0, bend, on, W, H, k, steps, every):
    n = len(c); O = np.zeros((int(H * k) + 4, int(W * k) + 4), np.int32); pos = np.empty((2, n, 2)); a = np.empty((2, n)); live = np.ones((2, n), np.bool_); tr = np.zeros((2, n, steps // every + 2, 2)); m = np.ones((2, n), np.int64)
    for i in range(n):
        for e in range(2): pos[e, i] = c[i]; a[e, i] = a0[i] + e * np.pi; live[e, i] = on[i]; tr[e, i, 0] = c[i]
    for t in range(1, steps + 1):
        any_ = False
        for e in range(2):
            for i in range(n):
                if not live[e, i]: continue
                a[e, i] += bend[i]; x = pos[e, i, 0] + np.cos(a[e, i]) / k; y = pos[e, i, 1] + np.sin(a[e, i]) / k; u = int(x * k); v = int(y * k)
                stop = not (3 < x < W - 3 and 3 < y < H - 3) or (O[v, u] != 0 and O[v, u] != i + 1)
                if not stop: O[v, u] = i + 1; pos[e, i, 0] = x; pos[e, i, 1] = y; any_ = True
                else: live[e, i] = False
                if stop or t % every == 0: tr[e, i, m[e, i]] = pos[e, i]; m[e, i] += 1
        if not any_: break
    return tr, m


def strokes_until(seed, W, H, gap=4.4, reach=60, bend=.004, off=(), swirl=2.4, kf=2.6, k=6):
    """The strokes, by number; those in `off` were never begun."""
    f = nz(seed + 1, 4, kf); c = A([(x, y) for y in np.arange(7, H - 5, gap) for x in np.arange(7, W - 5, gap)]); n = len(c); on = np.ones(n, bool); on[list(off)] = False
    a = swirl * f(c[:, 0] / W, c[:, 1] / H) + (np.arange(n) % 2) * 1.2; tr, m = _until(c, a, np.full(n, bend) * np.where(np.arange(n) % 2, 1, 1), on, float(W), float(H), float(k), int(reach * k), 4)
    return [np.vstack([tr[1, i, :m[1, i]][::-1], tr[0, i, 1:m[0, i]]]) if on[i] else None for i in range(n)], c


def creased(r, W, H, pleats, wide, halves=0):
    S = leaves(W, H)
    for z in range(halves + pleats):
        V = np.vstack([q[0] for q in S]); a = r.uniform(0, 2 * np.pi); n = A([np.cos(a), np.sin(a)]); u = V @ n; c = u.min() + np.ptp(u) * r.uniform(.22, .78)
        S = fold(S, n, u.min() + np.ptp(u) * r.uniform(.2, .45)) if z < halves else pleat(S, n, c, r.uniform(*wide))
    return S


def packet(S): V = np.vstack([q[0] for q in S]); return V.min(0), V.max(0)


def ghosts(seed, pleats=7, wide=(5, 17), bend=.012, back=RED, **k):
    """Strokes stopped by strokes that are now somewhere else: grown on the folded sheet, then opened."""
    r = rg(seed); W, H = 218, 300; S = creased(r, W, H, pleats, wide); lo, hi = packet(S); w, h = hi - lo + 14
    L, _ = strokes_until(seed, w, h, bend=bend, **k); return [dict(p=q, c=INK if up else back) for _, q, up in written(S, [p + lo - 7 for p in L if len(p) > 1])[0]], (W, H)


def butterfly(seed, runs=2, bend=.012, pens=(RED, BLUE, OLIVE, ORANGE, PURPLE), drop=1, **k):
    """The same surface made again, once with one stroke missing. What agrees is one dark line; what differs is seen twice."""
    r = rg(seed); W, H = 300, 218; base, c = strokes_until(seed, W, H, bend=bend, **k); out = []; same = np.ones(len(base), bool); n = len(base); eq = lambda a, b: a is not None and b is not None and len(a) == len(b) and abs(a - b).max() < .2
    hit = [np.argsort(np.hypot(*(c - r.uniform([20, 20], [W - 20, H - 20])).T))[:drop] for _ in range(runs - 1)]; other = [strokes_until(seed, W, H, bend=bend, off=h, **k)[0] for h in hit]
    for i in range(n):
        d = [j for j, o in enumerate(other) if not eq(base[i], o[i])]
        for j in d:
            if other[j][i] is not None and len(other[j][i]) > 1: out.append(dict(p=other[j][i], c=pens[(j + 1) % len(pens)], w=.38))
        if len(base[i]) > 1: out.append(dict(p=base[i], c=pens[0] if d else INK, w=.38 if d else .28))
    print("   differ", sum(1 for i in range(n) if any(not eq(base[i], o[i]) for o in other)), "of", n); return out, (W, H)


def scraps(seed, bare=(.86, .95), w=5., gap=4.4, back=RED):
    """Folded until almost nothing of it faces out; written on; opened."""
    W, H = 218, 300
    for t in range(400):
        r = rg([seed, t]); S = creased(r, W, H, r.integers(3, 9), (6, 30), r.integers(1, 4)); lo, hi = packet(S); k = 2; im = Image.new("L", tuple(int(v) for v in (hi - lo) * k + 2)); d = ImageDraw.Draw(im); [d.polygon([tuple(v) for v in (P - lo) * k], fill=1) for P, *_ in S]; seen = np.asarray(im).sum() / k**2 / W / H
        if 1 - bare[1] < seen < 1 - bare[0]:
            L = [wrist(p + lo, 3., 2.) for p in rows(invent(r, 3), *(hi - lo), w, w * .75, gap)]; o = written(S, L)[0]
            if len({(round(q[0][0] / 40), round(q[0][1] / 40)) for _, q, _ in o}) > 9: break
    print("   bare", round(1 - seen, 3)); return [dict(p=q, c=INK if up else back) for _, q, up in o], (W, H)


def pooled(seed, pleats=6, wide=(4, 15), w=4.6, run=9.):
    """In the white: what the pen did at the edge of the fold, where it dropped off and ran along the crease."""
    r = rg(seed); W, H = 218, 300; S = creased(r, W, H, pleats, wide); lo, hi = packet(S); L = [wrist(p + lo, 3., 2.) for p in rows(invent(r, 3), *(hi - lo), w, w * .75, w * .9)]; out = []
    E = [];
    for P, M, t, up in S: Q = P @ M.T + t; E += [(a, b, Q.mean(0)) for a, b in zip(Q, np.roll(Q, -1, 0))]
    a = A([e[0] for e in E]); b = A([e[1] for e in E]); m = A([e[2] for e in E]); d = b - a; l = np.hypot(*d.T); u = d / l[:, None]
    for _, q, up in written(S, L)[0]:
        out.append(q)
        for p, g in ((q[-1], q[-1] - q[-2]), (q[0], q[0] - q[1])):
            s = np.einsum("ij,ij->i", p - a, u); s_ = np.clip(s, 0, l); D = np.hypot(*(a + u * s_[:, None] - p).T); i = D.argmin()
            if D[i] > .4 or min(p[0], p[1], W - p[0], H - p[1]) < 4: continue
            nn = A([-u[i][1], u[i][0]]); nn = nn if (p - m[i]) @ nn > 0 or g @ nn > 0 else -nn; nn = nn if g @ nn > 0 else -nn; k = r.exponential(run) * r.choice([-1, 1]); t = np.linspace(0, 1, 30)[:, None]; e = np.clip(s_[i] + k * t, 0, l[i])
            out.append(a[i] + u[i] * e + nn * (.25 + r.exponential(.7) * np.sin(np.pi * t)**.5 * (1 - t * .4)))
    return out, (W, H)


# ---- crumpled into a ball, written on the outside, flattened
@njit(cache=True)
def _crush(X, I, J, D, K, R, lim, steps, seed):
    np.random.seed(seed); V = np.zeros_like(X); n = len(X)
    for t in range(steps):
        g = min(1., t / (steps * .8)); rad = R[0] + (R[1] - R[0]) * g**.6; Q = X + V * .92
        for i in range(n):
            for q in range(3): Q[i, q] += np.random.normal() * .06 * (1 - g)
        for z in range(14):
            for e in range(len(I)):
                i, j = I[e], J[e]; dx = Q[j] - Q[i]; l = np.sqrt((dx**2).sum()) + 1e-9; c = .5 * K[e] * (l - D[e]) / l
                if K[e] < .5 and l > D[e]: continue
                for q in range(3): Q[i, q] += dx[q] * c; Q[j, q] -= dx[q] * c
            for i in range(n):
                l = np.sqrt((Q[i]**2).sum())
                m = rad * (1 - (1 - lim[i]) * g)
                if l > m:
                    for q in range(3): Q[i, q] *= m / l
        V = Q - X; X = Q
    return X


@njit(cache=True)
def _outer(X, T, nl, nb, sub):
    """For every direction, the outermost triangle."""
    id_ = -np.ones((nb, nl), np.int64); far = np.zeros((nb, nl))
    for t in range(len(T)):
        a, b, c = X[T[t, 0]], X[T[t, 1]], X[T[t, 2]]
        for i in range(sub + 1):
            for j in range(sub + 1 - i):
                p = a + (b - a) * i / sub + (c - a) * j / sub; r = np.sqrt((p**2).sum()) + 1e-9; u = int((np.arctan2(p[1], p[0]) / (2 * np.pi) + .5) * nl) % nl; v = min(int(np.arccos(max(-1., min(1., p[2] / r))) / np.pi * nb), nb - 1)
                if r > far[v, u]: far[v, u] = r; id_[v, u] = t
    return id_


def ball(seed, W, H, R=40., step=3.2, stiff=.12, steps=260, depth=.3):
    r = rg(seed); nx, ny = int(W / step) + 1, int(H / step) + 1; u, v = np.meshgrid(np.linspace(0, W, nx), np.linspace(0, H, ny)); uv = np.c_[u.ravel(), v.ravel()]; id = np.arange(nx * ny).reshape(ny, nx); E = []
    for dx, dy, k in ((1, 0, 1.), (0, 1, 1.), (1, 1, .9), (-1, 1, .9), (2, 0, stiff), (0, 2, stiff), (4, 0, stiff * .6), (0, 4, stiff * .6)):
        a = id[:ny - dy, max(0, -dx):nx - max(0, dx)]; b = id[dy:, max(0, dx):nx - max(0, -dx)]; E.append(np.c_[a.ravel(), b.ravel(), np.full(a.size, k)])
    E = np.vstack(E); I, J = E[:, 0].astype(int), E[:, 1].astype(int); D = np.hypot(*(uv[I] - uv[J]).T); f = nz(seed + 5, 6, 7.); X = np.c_[uv - [W / 2, H / 2], 14 * f(uv[:, 0] / W, uv[:, 1] / H)]; sh = r.permutation(len(I))
    q = np.linalg.qr(r.normal(size=(3, 3)))[0]; X = _crush(X @ q, I[sh], J[sh], D[sh], E[sh, 2], A([np.hypot(W, H) / 2, R]), 1 - depth * np.clip(.5 + .6 * nz(seed + 8, 9, 11.)(uv[:, 0] / W, uv[:, 1] / H), 0, 1), steps, seed)
    a, b, c, d = id[:-1, :-1].ravel(), id[:-1, 1:].ravel(), id[1:, :-1].ravel(), id[1:, 1:].ravel(); return X, np.vstack([np.c_[a, b, c], np.c_[b, d, c]]), uv


def write_on_ball(X, T, uv, act, w, gap, R):
    """Rows round the ball from pole to pole. Returns what each stroke left on the open sheet, and on which face."""
    nl, nb = 1000, 500; id_ = _outer(X, T, nl, nb, 34); out = []
    for lat in np.arange(gap / R * .8, np.pi - gap / R * .5, gap / R):
        c = 2 * np.pi * R * np.sin(lat); n = max(3, int(c / w)); P = np.vstack([act * [w, w * .75] + [i * w, 0] for i in range(n)]); p = res(wrist(P, 3., 2.), .2); lon = p[:, 0] / (n * w) * 2 * np.pi; la = np.clip(lat + p[:, 1] / R, .01, np.pi - .01)
        d = np.c_[np.sin(la) * np.cos(lon - np.pi), np.sin(la) * np.sin(lon - np.pi), np.cos(la)]; t = id_[np.minimum((la / np.pi * nb).astype(int), nb - 1), (lon / 2 / np.pi * nl).astype(int) % nl]
        ok = t >= 0; tt = np.where(ok, t, 0); a, b, c_ = X[T[tt, 0]], X[T[tt, 1]], X[T[tt, 2]]; N = np.cross(b - a, c_ - a); dn = (d * N).sum(1); s = (a * N).sum(1) / np.where(abs(dn) < 1e-9, 1e-9, dn); q = d * s[:, None] - a
        e1, e2 = b - a, c_ - a; d11, d12, d22 = (e1**2).sum(1), (e1 * e2).sum(1), (e2**2).sum(1); g1, g2 = (q * e1).sum(1), (q * e2).sum(1); de = d11 * d22 - d12**2 + 1e-12; y, z = (d22 * g1 - d12 * g2) / de, (d11 * g2 - d12 * g1) / de
        ok &= (y > -.25) & (z > -.25) & (y + z < 1.25); o = uv[T[tt, 0]] + y[:, None] * (uv[T[tt, 1]] - uv[T[tt, 0]]) + z[:, None] * (uv[T[tt, 2]] - uv[T[tt, 0]]); up = dn > 0
        jump = np.r_[True, np.hypot(*np.diff(o, axis=0).T) > 1.1]; key = np.cumsum(jump | np.r_[True, ok[1:] != ok[:-1]] | np.r_[True, up[1:] != up[:-1]])
        for _, idx in pieces(np.arange(len(o)), key):
            if ok[idx[0]] and len(idx) > 4: out.append((o[idx], up[idx[0]]))
    return out


def crumpled(seed, R=40., w=5., gap=4.4, pens=(INK,), back=None, stiff=.12):
    """The impossible one. Screwed into a ball, written on round the outside, opened flat. Once for each pen."""
    r = rg(seed); W, H = 218, 300; out = []
    for i, c in enumerate(pens):
        X, T_, uv = ball(seed + 100 * i, W, H, R, stiff=stiff); o = write_on_ball(X, T_, uv, invent(r, 3), w, gap, R)
        out += [dict(p=q, c=c if up else back) for q, up in o if up or back]
    return out, (W, H)


if __name__ == "__main__":
    import sys
    P = dict(
        c01_ghosts=(ghosts, 4, {}), c02_ghosts_curl=(ghosts, 6, dict(pleats=9, bend=.03, gap=3.6)),
        c03_butterfly=(butterfly, 3, {}), c04_butterfly_long=(butterfly, 5, dict(bend=.006, reach=140, gap=5.2)), c05_butterfly_five=(butterfly, 8, dict(runs=5, bend=.02, reach=90)),
        c06_scraps=(scraps, 1, {}), c07_scraps=(scraps, 2, {}), c08_scraps=(scraps, 3, {}), c09_pooled=(pooled, 2, {}),
        c10_crumpled=(crumpled, 1, {}), c11_crumpled_twice=(crumpled, 2, dict(pens=(INK, RED))), c12_crumpled_back=(crumpled, 3, dict(back=BLUE, R=34.)))
    for n, (f, s, k) in P.items():
        if len(sys.argv) < 2 or n[:3] in sys.argv[1:]: go(f, "o-" + n, s, **k)
