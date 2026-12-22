"""PEGS: anything that moves in the plane is a peg, and an elastic line that may not pass through pegs remembers how they moved.

The line is never simulated. It is a list of whole numbers: how often it crosses each edge of a triangulation of the pegs.
When a peg passes between two others, one edge flips and one number changes: new = max(a + c, b + d) - old. That is exact, however long the line gets.
Only at the end is a line drawn: the shortest one with these numbers whose strands may not lie closer than a given pitch (a convex problem).
Several lines that start apart stay apart for ever, so colours can be stirred together and never cross.

  P = Pegs(xy, frame)            pegs at rest inside a wide frame
  k = P.loop({3, 4, 5})          a line round these pegs; needs neighbours in a chain, see loop()
  P.move(xy2) / P.path(list)     straight moves of all pegs at once
  P.lay(pitch)                   -> list of (colour index, closed polyline)
"""
import numpy as np
from scipy.spatial import Delaunay
A = np.array

def cross(a, b, c): return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
def key(a, b): return (a, b) if a < b else (b, a)

class Pegs:
    def __init__(s, xy, frame):
        "frame: (x0, y0, x1, y1), a wide box no peg ever leaves. Its corners are pegs too, which no line goes round."
        x0, y0, x1, y1 = frame; s.n = len(xy); s.p = np.vstack([A(xy, float), [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]])
        s.T = {}; s.w = {}; s.flips = 0
        for t in Delaunay(s.p).simplices:
            a, b, c = map(int, t)
            if cross(*s.p[[a, b, c]]) < 0: b, c = c, b
            s._add(a, b, c)
        s.k = 0; s.many = {}
    def _add(s, a, b, c): s.T[a, b] = c; s.T[b, c] = a; s.T[c, a] = b
    def _del(s, a, b, c):
        for e in ((a, b), (b, c), (c, a)): del s.T[e]
    def edges(s): return {key(*e) for e in s.T}
    def tris(s): return {tuple(np.roll((a, b, c), -int(np.argmin((a, b, c))))) for (a, b), c in s.T.items()}
    def loop(s, inside):
        "The boundary of a small neighbourhood of a connected group of pegs. Exact when the group has no hole; the group must be connected by edges."
        inside = set(inside); s.k += 1
        for e in s.edges(): s.w.setdefault(e, []).append(int((e[0] in inside) != (e[1] in inside)))
        return s.k - 1
    def flip(s, a, b):
        "Replace the edge a-b by the other diagonal."
        c, d = s.T[a, b], s.T[b, a]; g = lambda i, j: s.w[key(i, j)]
        new = [max(ac + bd, bc + ad) - ab for ab, ac, bd, bc, ad in zip(g(a, b), g(a, c), g(b, d), g(b, c), g(a, d))]
        # max must be taken on the sum of all lines, and then each line alone is still right, because they are disjoint
        s._del(a, b, c); s._del(b, a, d); del s.w[key(a, b)]; s._add(a, d, c); s._add(d, b, c); s.w[key(c, d)] = new; s.flips += 1
    def move(s, xy, most=10 ** 6):
        "All pegs go straight to xy together. They may not leave the frame."
        z = A(xy, float); lo, hi = s.p[s.n:].min(0), s.p[s.n:].max(0)
        if (z <= lo).any() or (z >= hi).any(): raise ValueError("a peg would leave the frame")
        p0 = s.p.copy(); v = np.zeros_like(p0); v[:s.n] = A(xy, float) - p0[:s.n]; t = 0.
        def root(a, b, c, t):
            u, w = p0[b] - p0[a], p0[c] - p0[a]; du, dw = v[b] - v[a], v[c] - v[a]
            q = [du[0] * dw[1] - du[1] * dw[0], u[0] * dw[1] - u[1] * dw[0] + du[0] * w[1] - du[1] * w[0], u[0] * w[1] - u[1] * w[0]]
            best = 9.
            if abs(q[0]) < 1e-14: r = [-q[2] / q[1]] if abs(q[1]) > 1e-14 else []
            else:
                D = q[1] ** 2 - 4 * q[0] * q[2]
                if D < 0: return best
                D = D ** .5; z = -.5 * (q[1] + (D if q[1] >= 0 else -D)); r = [z / q[0]] + ([q[2] / z] if z else [])
            for x in r:
                if t - 1e-9 <= x <= 1 and 2 * q[0] * x + q[1] < 0: best = min(best, x)   # area going from + to -
            return best
        ev = {f: root(*f, 0.) for f in s.tris()}
        while most:
            f = min(ev, key=ev.get); t1 = ev[f]
            if t1 > 1: break
            t = max(t, t1); q = p0 + v * t; a, b, c = f
            L = [(np.hypot(*(q[i] - q[j])), i, j, k) for i, j, k in ((a, b, c), (b, c, a), (c, a, b))]; _, i, j, m = max(L)   # longest side; m lies on it
            d = s.T[j, i]; old = [f, tuple(np.roll((j, i, d), -int(np.argmin((j, i, d)))))]; s.flip(i, j)
            for o in old: ev.pop(tuple(int(x) for x in o), None) if tuple(int(x) for x in o) in ev else ev.pop(o, None)
            for n in ((i, d, m), (d, j, m)): n = tuple(int(x) for x in np.roll(n, -int(np.argmin(n)))); ev[n] = root(*n, t)
            most -= 1
        s.p = p0 + v; return s
    def path(s, steps):
        for q in steps: s.move(q)
        return s
    def bad(s): return sum(cross(*s.p[list(t)]) <= 0 for t in s.tris())
    def total(s, k=None): return sum(sum(w) if k is None else w[k] for w in s.w.values())
    def rule(s, above, copies=1):
        "An open line from the left side of the frame to the right, passing under the pegs in `above` and over the others."
        up = set(above) | {s.n, s.n + 1}; s.k += 1
        for e in s.edges(): s.w.setdefault(e, []).append(copies * int((e[0] in up) != (e[1] in up)))
        s.many[s.k - 1] = copies; return s.k - 1
    def trace(s):
        "Follow every strand through the triangles. -> [[(edge, index from its lower end)]], strands per edge. A closed strand repeats its first entry at the end."
        W = {e: sum(w) for e, w in s.w.items()}; seen = set(); out = []; rim = {key(*e) for e in s.T if e[::-1] not in s.T}
        for e0 in sorted(W, key=lambda e: e not in rim):
            for i0 in range(W[e0]):
                if (e0, i0) in seen: continue
                a, b = e0 if e0 in s.T else e0[::-1]; i = i0 if a < b else W[e0] - 1 - i0; way = []        # crossing into the triangle left of (a, b), i counts from a
                while True:
                    e = key(a, b); j = i if a < b else W[e] - 1 - i
                    way.append((e, j))
                    if len(way) > 1 and (way[-1] == way[0] or (a, b) not in s.T): break
                    seen.add((e, j)); c = s.T[a, b]; x, y, z = W[e], W[key(b, c)], W[key(c, a)]; near = (x + z - y) // 2   # arcs round a
                    if i < near: b = c                                       # leave through a-c, same count from a
                    else: a, i = c, y - 1 - (x - 1 - i)                      # leave through c-b, counted from b
                seen.add(way[-1]); out.append(way)
        return out, W

from numba import njit
@njit(cache=True)
def _iso(x, w, lo, hi):
    n = len(x); v = np.empty(n); q = np.empty(n); c = np.empty(n, np.int64); m = 0
    for i in range(n):
        v[m] = x[i]; q[m] = w[i]; c[m] = 1; m += 1
        while m > 1 and v[m - 2] > v[m - 1]:
            z = q[m - 2] + q[m - 1]; v[m - 2] = (v[m - 2] * q[m - 2] + v[m - 1] * q[m - 1]) / z; q[m - 2] = z; c[m - 2] += c[m - 1]; m -= 1
    k = 0
    for j in range(m):
        for _ in range(c[j]): x[k] = min(max(v[j], lo), hi); k += 1

@njit(cache=True)
def _pull(s, first, o, u, L, prv, nxt, edge, gap, r0, sweeps, slack, still):
    "Shortest line under the order and the gaps: blocks of one edge at a time, each solved exactly (weighted isotonic regression)."
    E = len(first) - 1; mv = 0.
    for it in range(sweeps):
        mv = 0.
        for e in range(E):
            a, b = first[e], first[e + 1]; n = b - a
            if n == 0 or still[e]: continue
            x = np.empty(n); w = np.empty(n); off = np.empty(n); z = 0.
            for i in range(n):
                off[i] = z; z += gap[a + i]
            z -= gap[b - 1]
            for i in range(n):
                k = a + i; px = o[e, 0] + s[k] * u[e, 0]; py = o[e, 1] + s[k] * u[e, 1]; num = 0.; den = 0.
                for q in (prv[k], nxt[k]):
                    f = edge[q]; X = o[f, 0] + s[q] * u[f, 0]; Y = o[f, 1] + s[q] * u[f, 1]; h = 1. / (np.sqrt((X - px) ** 2 + (Y - py) ** 2) + slack)
                    num += h * ((X - o[e, 0]) * u[e, 0] + (Y - o[e, 1]) * u[e, 1]); den += h
                x[i] = num / den - off[i]; w[i] = den
            _iso(x, w, r0[e, 0], max(r0[e, 0], L[e] - r0[e, 1] - z))
            for i in range(n):
                y = x[i] + off[i]; mv = max(mv, abs(y - s[a + i])); s[a + i] = y
        if mv < 1e-3: break
    return mv, it

def even(P):
    "Before drawing: flip to a better shaped (Delaunay) triangulation of the same pegs. Exact, the line does not change."
    todo = list(P.edges()); n = 0
    while todo and n < 5000:
        a, b = todo.pop()
        if (a, b) not in P.T or (b, a) not in P.T: continue
        c, d = P.T[a, b], P.T[b, a]; pa, pb, pc, pd = P.p[[a, b, c, d]]
        if cross(pc, pd, pb) <= 0 or cross(pd, pc, pa) <= 0: continue
        m = A([[*(q - pd), ((q - pd) ** 2).sum()] for q in (pa, pb, pc)])
        if np.linalg.det(m) > 1e-9 * np.abs(m).max() ** 2: P.flip(a, b); n += 1; todo += [key(a, c), key(c, b), key(a, d), key(d, b)]
    return P

def lay(P, pitch=.8, r0=2., sweeps=3000, rounds=6, slack=.3, fan=24., smooth=True, ends=None):
    """The shortest line. Strands keep `pitch` between them on every triangle edge and on extra rails that fan out round each peg, one per `fan` degrees.
    Where an edge is too short for all its strands they are pressed together: those edges are counted as `tight`, `worst` is the smallest share of the pitch left.
    r0: size of a peg, a number or one per peg. ends: (y0, y1) between which open lines start and stop, evenly; 'free' lets them slide."""
    if smooth: even(P)
    if P.total() > 60000: raise ValueError(f'{P.total()} strands: too much line to lay')
    way, W = P.trace(); p = P.p; rad = np.full(len(p), float(r0)) if np.isscalar(r0) else np.r_[r0, np.zeros(4)]
    rails = {}; R = []; cnt = []                                   # rail name -> number; R: origin, direction, length, start, end margin
    def rail(name, a, b, n, open_=False):
        L = np.hypot(*(b - a)); rails[name] = len(R); R.append((*a, *((b - a) / L), L, *open_)); cnt.append(n)
    for (i, j), n in W.items():
        if n: L = np.hypot(*(p[i] - p[j])); rail((i, j), p[i], p[j], n, (min(rad[i], .45 * L), min(rad[j], .45 * L)))
    turn = {}
    for t in P.tris():
        for q in range(3):
            u, v, w = t[q], t[(q + 1) % 3], t[(q + 2) % 3]; n = (W[key(u, v)] + W[key(u, w)] - W[key(v, w)]) // 2
            if not n: continue
            a, b = p[v] - p[u], p[w] - p[u]; ang = np.arctan2(a[0] * b[1] - a[1] * b[0], a @ b); m = int(np.degrees(ang) / fan); t0 = np.arctan2(a[1], a[0]); turn[u, v, w] = m
            for h in range(m):
                z = t0 + ang * (h + 1) / (m + 1); d = A([np.cos(z), np.sin(z)]); c = p[w] - p[v]; far = (a[0] * c[1] - a[1] * c[0]) / (d[0] * c[1] - d[1] * c[0]); rail((u, v, w, h), p[u], p[u] + d * far, n, (min(rad[u], .45 * far), 0.))
    R = A(R); o, u, L, mar = R[:, :2], R[:, 2:4], R[:, 4], R[:, 5:7]; n = A(cnt); first = np.r_[0, np.cumsum(n)]; N = first[-1]; prv = np.zeros(N, int); nxt = np.zeros(N, int); edge = np.repeat(np.arange(len(R)), n); ids = []
    for w in way:
        i = []; k = len(w); loop = w[0] == w[-1]
        for z in range(k - 1):
            (e, j), (f, g) = w[z], w[z + 1]; i.append(first[rails[e]] + j); c = (set(e) & set(f)).pop(); v = e[0] + e[1] - c; x = f[0] + f[1] - c; d = j if e[0] == c else W[e] - 1 - j
            if (c, v, x) in turn and P.T[c, v] == x: i += [first[rails[c, v, x, h]] + d for h in range(turn[c, v, x])]
            else: i += [first[rails[c, x, v, h]] + d for h in range(turn[c, x, v])[::-1]]
        if not loop: i.append(first[rails[w[-1][0]]] + w[-1][1])
        i = A(i); nxt[i] = np.roll(i, -1); prv[i] = np.roll(i, 1)
        if loop: i = np.r_[i, i[0]]
        else: nxt[i[-1]] = i[-2]; prv[i[0]] = i[1]
        ids.append(i)
    room = L - mar.sum(1); g = np.full(N, float(pitch)); s = mar[edge, 0] + np.minimum((np.arange(N) - first[edge]) * pitch, (np.arange(N) - first[edge] + .5) / n[edge] * room[edge]); f = np.ones(len(n)); still = np.zeros(len(R), bool)
    for e in list(rails):
        if ends != 'free' and len(e) == 2 and (e not in P.T or e[::-1] not in P.T):
            r = rails[e]; still[r] = True; y0, y1 = ends or (o[r, 1] + .05 * L[r], o[r, 1] + .95 * L[r]); s[first[r]:first[r + 1]] = np.linspace(y0, y1, n[r]) - o[r, 1]
    fans = [(k, rails[k]) for k in rails if len(k) == 4]
    def limits():
        "A fan may bulge at most halfway towards the bundles of the other two corners."
        for (a, b, c, h), r in fans:
            nb = (W[key(a, b)] + W[key(b, c)] - W[key(a, c)]) // 2; nc = (W[key(a, c)] + W[key(b, c)] - W[key(a, b)]) // 2; na = n[r]
            def spot(i, j, k):   # the k-th strand counted from i on the edge i-j
                e = key(i, j); q = first[rails[e]] + (k if i < j else W[e] - 1 - k); return o[rails[e]] + s[q] * u[rails[e]]
            def hit(P1, P2):
                d = P2 - P1; z = u[r, 0] * d[1] - u[r, 1] * d[0]
                if abs(z) < 1e-12: return np.inf
                v = P1 - o[r]; t = (v[0] * d[1] - v[1] * d[0]) / z; m = (v[0] * u[r, 1] - v[1] * u[r, 0]) / z; return t if -1e-9 <= m <= 1 + 1e-9 and t > 0 else np.inf
            mine = hit(spot(a, b, na - 1), spot(a, c, na - 1)); far = L[r]
            if nb: far = min(far, hit(spot(b, a, nb - 1), spot(b, c, nb - 1)))
            if nc: far = min(far, hit(spot(c, a, nc - 1), spot(c, b, nc - 1)))
            top = mine + .45 * (far - mine) if np.isfinite(mine) and far > mine else min(mine, far); mar[r, 1] = L[r] - min(top, L[r]); mar[r, 0] = min(mar[r, 0], .9 * top)
    for rnd in range(rounds + 8):
        limits(); room = L - mar.sum(1); tot = np.add.reduceat(g, first[:-1]) - g[first[1:] - 1]; f = np.minimum(1., room * .999 / np.maximum(tot, 1e-9)); mv, it = _pull(s, first, o, u, L, prv, nxt, edge, g * f[edge], mar, sweeps, slack, still)
        X = o[edge] + s[:, None] * u[edge]; d = X[nxt] - X[prv]; d /= np.maximum(1e-9, np.hypot(*d.T))[:, None]; sn = np.abs(d[:, 0] * u[edge, 1] - d[:, 1] * u[edge, 0]); g = (.5 * g + .5 * pitch / np.clip(sn, .22, 1)) if rnd < rounds else g
    X = o[edge] + s[:, None] * u[edge]; out = []; names = {}
    for k in range(P.k):
        m = P.many.get(k, 1); z = frozenset((e, v[k] // m) for e, v in P.w.items() if v[k])
        if z: names.setdefault(z, []).extend([k] * m)
    for w, i in zip(way, ids):
        c = {}
        for e, _ in (w[:-1] if w[0] == w[-1] else w): c[e] = c.get(e, 0) + 1
        k = names.get(frozenset(c.items()), []); out.append(((k.pop(0) if len(k) > 1 else k[0]) if k else -1, X[i]))
    P.info = dict(strands=int(N), loops=len(way), tight=int((f < .98).sum()), worst=round(float(f.min()), 2), rails=len(R), left=round(float(mv), 3), metres=round(float(sum(np.hypot(*np.diff(q, axis=0).T).sum() for _, q in out)) / 1000, 1)); return out

def soften(q, m=5):
    "Corners rounded: a parabola from middle to middle. Neighbours stay neighbours."
    shut = np.allclose(q[0], q[-1]); z = q[:-1] if shut else q; a = (np.roll(z, 1, 0) + z) / 2; b = (z + np.roll(z, -1, 0)) / 2; t = np.linspace(0, 1, m, endpoint=False)[None, :, None]
    o = (a[:, None] * (1 - t) ** 2 + 2 * z[:, None] * t * (1 - t) + b[:, None] * t * t)
    if shut: o = o.reshape(-1, 2); return np.vstack([o, o[:1]])
    return np.vstack([q[:1], o[1:-1].reshape(-1, 2), (q[-2:-1] + q[-1:]) / 2, q[-1:]])

def swell(P, pitch=.8, r0=2., rounds=40, step=.4, box=None, grow=1.15):
    """The line needs room, so it moves its pegs: an edge crossed by many strands pushes its ends apart until they fit. Every push is an ordinary move, so the line stays exact.
    A push that would tangle it further (more than `grow` times the first count, in all) is taken back and tried at half strength. box: (x0, y0, x1, y1) pegs stay inside.
    -> rounds used, total overcrowding before and after (mm missing over all edges)"""
    top = P.total() * grow; miss = lambda: sum(max(0., (sum(w) - 1) * pitch + 2 * r0 - np.hypot(*(P.p[a] - P.p[b]))) for (a, b), w in P.w.items() if max(a, b) < P.n); m0 = m = miss(); r = np.random.default_rng(0)
    for z in range(rounds):
        even(P); d = np.zeros((P.n, 2)); c = np.zeros(P.n) + 1e-9
        for (a, b), w in P.w.items():
            v = P.p[b] - P.p[a]; L = np.hypot(*v); q = (sum(w) - 1) * pitch * 1.1 + 2 * r0 - L
            if max(a, b) >= P.n or q <= 0: continue
            f = v / max(L, 1e-6) * min(q, 60.) * .5; d[a] -= f; d[b] += f; c[a] += 1; c[b] += 1
        q = P.p[:P.n] + step * d / c[:, None] ** .5
        if box: x0, y0, x1, y1 = box; q = np.c_[np.clip(q[:, 0], x0, x1), np.clip(q[:, 1], y0, y1)]
        old = P.p.copy(), dict(P.T), dict(P.w); P.move(q + r.uniform(-.05, .05, q.shape)); m1 = miss()
        if P.total() > top or m1 > m: P.p, P.T, P.w = old; step *= .5
        else: m = m1
        if step < .01 or m < 1: break
    return z, round(m0), round(m)

def ruled(P, copies=1):
    "A ruled sheet: one line (or `copies` side by side) between every two pegs that are neighbours in height, and one above and below them all."
    o = [int(i) for i in np.argsort(P.p[:P.n, 1])]; return [P.rule(o[:k], copies) for k in range(P.n + 1)]

# ---- ways of moving
def half(p, i, j, sign=1, m=10):
    "Pegs i and j change places by a half turn about their middle. sign +1: anticlockwise in x-right, y-up terms."
    p = A(p, float); c = (p[i] + p[j]) / 2; out = []
    for t in np.linspace(0, np.pi, m + 1)[1:]:
        q = p.copy(); r = A([[np.cos(t), -sign * np.sin(t)], [sign * np.sin(t), np.cos(t)]]); q[i] = c + r @ (p[i] - c); q[j] = c + r @ (p[j] - c); out.append(q)
    return out

def tight_word(P, c):
    "Any drawn line (many points): the edges it crosses, in order, with every there-and-straight-back taken out. That is the line pulled tight."
    X = []
    for (i, j) in P.edges():
        a, b = P.p[i], P.p[j]; g = (b[0] - a[0]) * (c[:, 1] - a[1]) - (b[1] - a[1]) * (c[:, 0] - a[0]); k = np.flatnonzero((g[:-1] > 0) != (g[1:] > 0)); f = g[k] / (g[k] - g[k + 1]); q = c[k] + f[:, None] * (c[k + 1] - c[k]); v = (q - a) @ (b - a) / ((b - a) @ (b - a)); m = (v > 0) & (v < 1); X += [(x, (i, j)) for x in (k + f)[m]]
    st = []
    for _, e in sorted(X):
        if st and st[-1] == e: st.pop()
        else: st.append(e)
    if np.allclose(c[0], c[-1]):
        while len(st) > 1 and st[0] == st[-1]: st = st[1:-1]
    return st

def take_in(P, curves):
    "Hand drawn lines to a set of pegs (fresh, nothing on it yet). Lines must not cross themselves or each other. Open ones must run from frame edge to frame edge."
    for c in curves:
        c = A(c, float)
        if not np.allclose(c[0], c[-1]): c = np.vstack([c[0] + (c[0] - c[1]) / np.hypot(*(c[0] - c[1])), c, c[-1] + (c[-1] - c[-2]) / np.hypot(*(c[-1] - c[-2]))])   # poke out of the frame
        w = tight_word(P, c); s = P.k; P.k += 1; P.many[s] = 1
        for e in P.edges(): P.w.setdefault(e, []).append(w.count(e))
    return P

def without(P, L, gone):
    "Pull pegs out of a finished tangle. L: lines as laid. Whatever only these pegs were holding falls straight. -> new Pegs, to be laid again. Line k of the new one is L[k]."
    f = P.p[P.n:]; keep = [i for i in range(P.n) if i not in set(gone)]; Q = Pegs(P.p[keep], (*f[0], *f[2])); return take_in(Q, [z for _, z in L])
