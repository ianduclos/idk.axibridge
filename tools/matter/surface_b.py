"""Surface, second probes: the eye's requests, and two repairs."""
import heapq
from surface_a import *
from fill_honey import coil


def open_sheet(seed, pleats=6, wide=(4, 15), w=5., gap=4.2, act=None, back=None):
    """Rows written on a pleated sheet, then opened."""
    r = rg(seed); W, H = 218, 300; S = leaves(W, H)
    for _ in range(pleats):
        V = np.vstack([q[0] for q in S]); a = r.uniform(0, 2 * np.pi); n = A([np.cos(a), np.sin(a)]); u = V @ n; c = u.min() + np.ptp(u) * r.uniform(.25, .75); k = r.uniform(*wide)
        S = pleat(S, n, c, k)
    V = np.vstack([q[0] for q in S]); lo, hi = V.min(0), V.max(0); act = invent(r, 3) if act is None else act
    L = [p + lo for p in rows(act, *(hi - lo), w, w * .7, gap)]
    return [dict(p=q) if up else dict(p=q, c=back) for _, q, up in written(S, L)[0] if up or back], (W, H)


def folded_half(seed):
    """The same, but folded in half three times first, so it is written on once and answered eight times."""
    r = rg(seed); W, H = 300, 218; S = leaves(W, H)
    for a, q in ((.1, .5), (1.62, .55), (.85, .4)):
        n = A([np.cos(a), np.sin(a)]); V = np.vstack([s[0] for s in S]) @ n; S = fold(S, n, V.min() + np.ptp(V) * q * .8)
    V = np.vstack([q[0] for q in S]); lo, hi = V.min(0), V.max(0); L = [p + lo for p in rows(invent(r, 4), *(hi - lo), 5, 4, 4.6)]; k = []
    im = [(P, M, t, up) for P, M, t, up in S]                      # ink goes through every leaf
    for i in range(len(im)):
        for _, q, up in written([im[i]], L)[0]: k.append(dict(p=q, w=.42 if i == len(im) - 1 else .2))
    return k, (W, H)


def grown(seed, spots=5, size=2.3, vary=.22):
    """No rows. Marks are set down against marks already there, outward from a few spots."""
    r = rg(seed); W, H = 218, 300; g = {}; C = []; key = lambda p: (int(p[0] // 6), int(p[1] // 6)); heap = []; act = invent(r, 3) - [.5, -.4]
    near = lambda p, k=2: [j for a in range(-k, k + 1) for b in range(-k, k + 1) for j in g.get((int(p[0] // 6) + a, int(p[1] // 6) + b), ())]
    def put(p, rad, par, s): i = len(C); C.append((p, rad, par, s)); g.setdefault(key(p), []).append(i); return i
    def offer(i, t):
        p, a = C[i][:2]; b = size * (1 + vary * r.uniform(-1, 1) * (C[i][3] % 2))
        for j in near(p):
            if j == i: continue
            q, c = C[j][:2]; d = q - p; l = np.hypot(*d)
            if l > a + c + 2 * b or l < 1e-6: continue
            x = (l * l + (a + b)**2 - (c + b)**2) / (2 * l); h2 = (a + b)**2 - x * x
            if h2 < 0: continue
            for s in (-1, 1): z = p + d / l * x + s * np.sqrt(h2) * A([-d[1], d[0]]) / l; heapq.heappush(heap, (np.hypot(*(z - org[C[i][3]])), r.random(), tuple(z), b, i))
    org = r.uniform([25, 25], [W - 25, H - 25], (spots, 2))
    for s in range(spots): a = r.uniform(0, 6.3); u = A([np.cos(a), np.sin(a)]) * size; i = put(org[s] - u, size, -1, s); j = put(org[s] + u, size, i, s); offer(j, 0)
    while heap:
        _, _, z, b, i = heapq.heappop(heap); z = A(z)
        if not (5 < z[0] < W - 5 and 5 < z[1] < H - 5) or any(np.hypot(*(C[j][0] - z)) < C[j][1] + b - 1e-3 for j in near(z)): continue
        offer(put(z, b, i, C[i][3]), 0)
    out = []
    for p, a, par, s in C:
        d = p - (C[par][0] if par >= 0 else org[s]); t = np.arctan2(d[1], d[0]); R = A([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]]); out.append(act * 2 * a @ R + p)
    return out, (W, H)


def ladder(seed, w=4.2, h=3.3, drops=9):
    """Knit. Now and then a stitch is let go and everything under it in that column runs."""
    r = rg(seed); W, H = 218, 300; nx, ny = int((W - 10) / w), int((H - 12) / h); run = np.zeros((ny, nx)); t = np.linspace(0, 1, 26)
    for _ in range(drops): i, j = r.integers(1, nx - 1), int(r.uniform(.02, .8) * ny); e = min(ny, j + int(r.uniform(.15, .9) * ny)); run[j:e, i] = np.minimum(1, np.minimum(np.arange(e - j) / 9 + .1, np.arange(e - j)[::-1] / 4 + .2))
    out = []
    for j in range(ny):
        q = 1 + 1.9 * run[j]; q = q / q.sum() * (W - 10); x = np.r_[0, np.cumsum(q)] + 5; P = []
        for i in range(nx):
            k = 1 - run[j, i]; u = np.c_[t + .33 * np.sin(4 * np.pi * t) * k * .75, -(.5 - .5 * np.cos(2 * np.pi * t)) * 1.75 * k + .12 * (1 - k) * np.sin(2 * np.pi * t)]; P.append(u * [q[i], h] + [x[i], 0])
        out.append(np.vstack(P) + [0, 9 + (j + .7) * h])
    return out, (W, H)


def one_line(seed, gap=4.3, w=4.):
    """One line, never lifted, winding in from the edge. Its act turns into another so slowly that no place is where it changed."""
    r = rg(seed); W, H = 218, 300; from_ = [invent(r, n) for n in (2, 5, 3, 7)]; ev = lambda a: np.stack([np.interp(np.linspace(0, 1, 60), np.linspace(0, 1, len(res(a, .02))), res(a, .02)[:, k]) for k in (0, 1)], 1); E = [ev(a) for a in from_]
    x0, y0, x1, y1 = 8, 8, W - 8, H - 8; C = [(x0, y1), (x0, y0)]
    while x1 - x0 > 2 * gap and y1 - y0 > 2 * gap: C += [(x1, y0), (x1, y1), (x0 + gap, y1), (x0 + gap, y0 + gap)]; x0 += gap; y0 += gap; x1 -= gap; y1 -= gap
    C = res(A(C, float), w); T_ = np.diff(C, axis=0); T_ /= np.hypot(*T_.T)[:, None]; n = len(T_); P = []
    for i in range(n): u = (i / n) * (len(E) - 1); k = int(u); a = E[k] * (1 - (u - k)) + E[k + 1] * (u - k); a = a * [w, w * .8]; P.append(C[i] + a[:, :1] * T_[i] + a[:, 1:] * A([-T_[i][1], T_[i][0]]))
    return [np.vstack(P)], (W, H)


def parted(seed, base=tapped, n=5, far=7., pens=None, k=3.):
    """One finished surface drawn several times. The copies lie exactly on each other, except where they don't."""
    s, (W, H) = base(seed); r = rg(seed); g = moods(seed + 9, k); a, b = nz(seed + 10, 4, 2.), nz(seed + 11, 4, 2.); out = []
    for i in range(n):
        for p in s:
            q = res(p, .6); x, y = q[:, 0] / W, q[:, 1] / H; m = np.maximum(0, g(x, y) - .25)**1.5 * far * (i - (n - 1) / 2) / n * 2.4; q = q + np.c_[a(x, y), b(x, y)] * m[:, None]; out.append(dict(p=q, w=.3, c=pens[i % len(pens)] if pens else INK))
    return out, (W, H)


def owed(seed, w=3.6, big=8.):
    """The line that a hole has cost is paid back inside it, at the wrong size."""
    r = rg(seed); W, H = 300, 218; D = mask(scatter(r, 1, W, H, .62, .7), W, H); act = invent(r, 4); inside = lambda q: D[np.clip((q[:, 1] * 2).astype(int), 0, D.shape[0] - 1), np.clip((q[:, 0] * 2).astype(int), 0, D.shape[1] - 1)] < 0; out = []; lost = 0
    for p in rows(act, W - 12, H - 12, w, w * .8, w * .95, 6, 6):
        q = res(p, .2)
        for on, z in pieces(q, inside(q)):
            if on: lost += len(z) * .2
            else: out.append(z)
    j = 0
    while lost > 0 and j < 40:
        o = r.normal(0, 1.1, 2); j += 1
        for p in rows(act, W, H, w * big, w * .8 * big, w * .95 * big, -10, -10):
            for on, z in pieces(q := res(p + o, .2), inside(q)):
                if on and lost > 0: out.append(z); lost -= len(z) * .2
    return out, (W, H)


def four_doors(seed, gap=2.6, k=5, r0=1.):
    """Lines come in from all four edges at once and want the same place. None may cross."""
    r = rg(seed); W, H = 300, 218; O = np.zeros((H * k + 9, W * k + 9), np.int32); G = r.uniform([110, 80], [190, 140]); e = np.arange(6, W - 5, gap); f = np.arange(6 + gap, H - 6 - gap, gap)
    S = np.vstack([np.c_[e, 0 * e + 5], np.c_[e, 0 * e + H - 5], np.c_[0 * f + 5, f], np.c_[0 * f + W - 5, f]]); D = np.vstack([np.c_[0 * e, 0 * e + 1], np.c_[0 * e, 0 * e - 1], np.c_[0 * f + 1, 0 * f], np.c_[0 * f - 1, 0 * f]]); th = np.arctan2(D[:, 1], D[:, 0]); n = len(S); pos = S.copy(); tr = [[p.copy()] for p in S]; live = np.ones(n, bool)
    fan = np.r_[0, np.ravel([[a, -a] for a in np.arange(.12, 2.2, .12)])]
    def free(i, q, a):
        for l in (.6, 1.1, 1.6):
            for z in (-.5, 0, .5):
                u, v = int((q[0] + np.cos(a + z) * l) * k), int((q[1] + np.sin(a + z) * l) * k)
                if not (20 < u < W * k - 20 and 20 < v < H * k - 20) or O[v, u] not in (0, i + 1): return False
        return True
    age = {}
    for t in range(1600):
        for i in r.permutation(np.flatnonzero(live)):
            q = pos[i]; want = np.arctan2(*(G - q)[::-1]); d = (want - th[i] + np.pi) % (2 * np.pi) - np.pi; a0 = th[i] + np.clip(d, -.06, .06); s = 1 if (i % 2) else -1
            for z in fan:
                if free(i, q, a0 + z * s): break
            else: live[i] = False; continue
            th[i] = a0 + z * s; pos[i] = q + .5 * A([np.cos(th[i]), np.sin(th[i])]); u, v = int(pos[i][0] * k), int(pos[i][1] * k); O[v - 1:v + 2, u - 1:u + 2] = i + 1; tr[i].append(pos[i].copy())
        if not live.any(): break
    return [A(q) for q in tr if len(q) > 2], (W, H)


def unpicked(seed, w=3.4, gap=3.6):
    """A surface being undone from the right. The freed thread keeps the kinks of what it was."""
    r = rg(seed); W, H = 300, 218; act = invent(r, 4) * [1, .9]; L = np.hypot(*np.diff(act, axis=0).T).sum(); f = nz(seed + 1, 4, 5.); out = []; t = np.linspace(0, 1, 40); a = res(act, .02); s = np.linspace(0, 1, len(a)); a = np.c_[np.interp(t, s, a[:, 0]), np.interp(t, s, a[:, 1])]
    fr = W * .5
    for j, y in enumerate(np.arange(9, H - 5, gap)):
        fr = np.clip(fr + r.normal(0, 14) + (W * .55 - fr) * .05 + 25 * f(.5, y / H) * .3, 30, W - 20); n = int((fr - 6) / w); P = [a * [w, w * .8] + [6 + i * w, y] for i in range(n)]; m = int((W - 6 - 6 - n * w) / w); p = P[-1][-1].copy(); th = 0.; wob = r.uniform(0, 6.3); C = []; total = m * w * L; d = np.diff(a, axis=0) * w; ang = np.arctan2(d[:, 1], d[:, 0]); st = np.hypot(*d.T)
        for i in range(m):
            loose = min(1, (i + 1) / 5); wob += r.uniform(.25, .75)
            th = 1.45 * loose * np.sin(wob) * (1 + .5 * np.sin(wob * .37 + j)); g = ang * (1 - loose * .72) + th
            q = p + np.cumsum(np.c_[np.cos(g), np.sin(g)] * st[:, None], 0); C.append(q); p = q[-1].copy()
        q = np.vstack(C) if C else np.zeros((0, 2))
        if len(q): q[:, 0] = q[0, 0] + (q[:, 0] - q[0, 0]) * min(1.0, (W - 8 - q[0, 0]) / max(1, np.ptp(q[:, 0])))
        out.append(np.vstack(P + [q]))
    return out, (W, H)


def too_long2(seed, m=34, n=700, most=2.7, rad=2.2):
    r = rg(seed); W, H = 300, 218; d = (W - 12) / (n - 1); f = moods(seed + 1, 4.); Y = np.linspace(8, H - 8, m); X = np.linspace(6, W - 6, n)
    P = np.stack(np.broadcast_arrays(X[None], Y[:, None]), -1).astype(float).copy(); u = np.linspace(0, 1, n)
    for i in range(m): P[i, :, 1] += sum(r.normal(0, .12) * np.sin(2 * np.pi * (k * u + r.random())) for k in range(12, 26))
    g = f(P[..., 0] / W, P[..., 1] / H)[:, 1:]; return list(pack(P, d * (1 + (most - 1) * g), rad, d, 2600, seed, .5, 7)), (W, H)


if __name__ == "__main__":
    C = dict(b01_opened=open_sheet, b02_halves=folded_half, b03_grown=grown, b04_ladder=ladder, b05_one_line=one_line, b06_parted=parted, b08_owed=owed, b09_four_doors=four_doors, b10_unpicked=unpicked, b11_too_long=too_long2)
    for n, f in C.items(): go(f, "o-" + n, 2)
    go(lambda s: parted(s, until, 3, 9., [INK, RED, BLUE]), "o-b07_parted_pens", 3)
