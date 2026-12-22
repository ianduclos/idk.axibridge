"""COUNTING as a material (Matter r13, stats). Each part destroys, keeps or moves an exact statistic of a drawing.

  turns / walk       a line as a list of small turns, and back
  letters            turns as a small alphabet, equal counts per letter
  euler_shuffle      another line with exactly the same count of every k-long movement (Altschul & Erickson 1985, trees by Wilson 1996)
  untidy_sort        the same turns, sorted inside windows
  same_echo          two different drawings with exactly the same autocorrelation (A*B and A*(-B), homometric)
  Seen               a pen that looks around itself, finds the moment in another drawing that looked most alike, and does what was done there
"""
import sys, time, json, pickle
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy import ndimage as nd
import numba as nb
sys.path[:0] = [str(Path(__file__).resolve().parent)]
from between import *
T = "r13-stats"; WORK = OUT / T / "work"; WORK.mkdir(parents=True, exist_ok=True)

def look(name, s, size, px=1500, box=None):
    if box:
        x, y, w, h = box; s = [{**q, "p": q["p"] - [x, y]} for q in s if q["p"][:, 0].max() > x and q["p"][:, 0].min() < x + w and q["p"][:, 1].max() > y and q["p"][:, 1].min() < y + h]; size = (w, h)
    draw(s, size, px).save(WORK / f"{name}.jpg", quality=88)
def run(space):
    "python r13_stats_x.py [save] a01 ...  Each function returns (strokes, size); its docstring is the why."
    a = sys.argv[1:]; final = "save" in a
    for k, f in list(space.items()):
        if k[:3] in a and k[3:4] == "_" and callable(f):
            t0 = time.time(); s, size = f(); t = ink_time(s); n = k.replace("_", "-"); print(n, len(s), t, round(time.time() - t0, 1), "s", flush=True)
            if final: save(n, s, size, params=dict(why=f.__doc__, ink=t), thread=T, px=5000)
            else: look(n, s, size)

# ---- a line as turns
def turns(p, d=1.):
    "Resample to steps of d; return start, first heading, turns."
    q = res(p, d); v = np.diff(q, axis=0); h = np.arctan2(v[:, 1], v[:, 0]); return q[0], h[0], (np.diff(h) + np.pi) % (2 * np.pi) - np.pi
def walk(t, d=1., at=(0, 0), head=0.):
    h = head + np.r_[0, np.cumsum(t)]; return np.vstack([at, A(at) + np.cumsum(np.c_[np.cos(h), np.sin(h)] * d, 0)])
def letters(t, n=12):
    "Equal-count bins. Returns symbols."
    r = np.argsort(np.argsort(t, kind="stable")); return (r * n // len(t)).astype(int)
def kcount(s, k):
    from collections import Counter
    return Counter(tuple(s[i:i + k]) for i in range(len(s) - k + 1))

def euler_shuffle(s, k=2, seed=0):
    """Order of indices so that s[order] has exactly the same number of every k-long word, first and last (k-1)-word fixed.
    Every (k-1)-word is a place, every letter a road between places; a random Euler tour over the same roads."""
    r = np.random.default_rng(seed); s = [int(x) for x in s]; n = len(s); k1 = k - 1
    w = [tuple(s[i:i + k1]) for i in range(n - k1 + 1)]; ids = {}; v = [ids.setdefault(x, len(ids)) for x in w]
    out = [[] for _ in ids]
    for i in range(len(v) - 1): out[v[i]].append(i)          # road i goes v[i] -> v[i+1], carrying letter i+k1
    root = v[-1]; last = {}; inside = {root}                  # Wilson: loop-erased random walks to the root
    for u in range(len(ids)):
        x = u
        while x not in inside: last[x] = out[x][r.integers(len(out[x]))]; x = v[last[x] + 1]
        x = u
        while x not in inside: inside.add(x); x = v[last[x] + 1]
    for u in range(len(ids)):
        r.shuffle(out[u])
        if u in last: out[u].remove(last[u]); out[u].append(last[u])
    at = v[0]; order = list(range(k1)); ptr = [0] * len(ids)
    for _ in range(len(v) - 1): e = out[at][ptr[at]]; ptr[at] += 1; order.append(e + k1); at = v[e + 1]
    return A(order)

def untidy_sort(t, win):
    "The same turns, sorted from most left to most right inside every window of win steps, alternately up and down."
    t = t.copy()
    for j, i in enumerate(range(0, len(t), win)): t[i:i + win] = np.sort(t[i:i + win])[::1 if j % 2 else -1]
    return t

# ---- the same echo
def same_echo(mark, places):
    "mark: list of lines around 0; places: points. Two drawings, A*B and A*(-B), whose autocorrelations are the same."
    c = places.mean(0); return [[m + b for b in places for m in mark], [m + 2 * c - b for b in places for m in mark]]
def echo(lines, W, H, k=2.):
    im = Image.new("F", (int(W * k), int(H * k)), 0); d = ImageDraw.Draw(im); a = np.zeros((int(H * k), int(W * k)))
    for p in lines:
        q = np.floor(res(p, .5) * k + 1e-6).astype(int); np.add.at(a, (q[:, 1] % a.shape[0], q[:, 0] % a.shape[1]), 1.)
    return np.abs(np.fft.fft2(a)) ** 2

# ---- the pen that has been here before
@nb.njit(cache=True)
def _whisk(when, what, x, y, h, now, blind, n, reach, k, out):
    "n whiskers round the pen: how near the older ink is in that direction (1 touching, 0 none), and how that ink runs relative to the pen."
    H, W = when.shape
    for i in range(n):
        a = h + (i + .5) / n * 2 * np.pi - np.pi; c, s = np.cos(a), np.sin(a); r = 1.5; out[i] = 0.; out[n + i] = 0.; out[2 * n + i] = 0.
        while r < reach * k:
            cx = int(x * k + c * r); cy = int(y * k + s * r); r += .7
            if cx < 0 or cy < 0 or cx >= W or cy >= H: break
            t = when[cy, cx]
            if t > 0 and t < now - blind:
                v = 1 - r / (reach * k); d = 2 * (what[cy, cx] - h); out[i] = v; out[n + i] = v * np.cos(d); out[2 * n + i] = v * np.sin(d); break
@nb.njit(cache=True)
def _stamp(when, what, x0, y0, x1, y1, now, k):
    H, W = when.shape; L = np.hypot(x1 - x0, y1 - y0) * k; m = int(L * 1.5) + 1; a = np.arctan2(y1 - y0, x1 - x0)
    for j in range(m + 1):
        cx = int((x0 + (x1 - x0) * j / m) * k); cy = int((y0 + (y1 - y0) * j / m) * k)
        if 0 <= cx < W and 0 <= cy < H and (when[cy, cx] == 0 or when[cy, cx] < now - 14): when[cy, cx] = now; what[cy, cx] = a
LAGS = np.array([1, 2, 3, 5, 8, 12, 18])
@nb.njit(cache=True)
def _past(px, py, h, step, out, o):
    "Where the pen was some steps ago, seen from now. Lags before the stroke began repeat its start."
    c, s = np.cos(h), np.sin(h); n = len(px) - 1
    for j in range(len(LAGS)):
        i = max(0, n - LAGS[j]); dx, dy = px[i] - px[n], py[i] - py[n]; z = 1. / (step * LAGS[j] ** .5); out[o + 2 * j] = (dx * c + dy * s) * z; out[o + 2 * j + 1] = (-dx * s + dy * c) * z
@nb.njit(cache=True)
def _learn(P, S0, W, H, k, step, n, reach, blind):
    "P: all points in order, S0: index where each stroke starts (and the end)."
    N = len(P); F = np.zeros((N, 3 * n + 2 * len(LAGS) + 5)); act = np.zeros((N, 4)); when = np.zeros((int(H * k) + 1, int(W * k) + 1), np.int64); what = np.zeros((int(H * k) + 1, int(W * k) + 1)); h = 0.
    for q in range(len(S0) - 1):
        a, b = S0[q], S0[q + 1]
        for i in range(a, b):
            x, y = P[i]
            if i > a: h = np.arctan2(y - P[i - 1, 1], x - P[i - 1, 0]); _stamp(when, what, P[i - 1, 0], P[i - 1, 1], x, y, i + 1, k)
            else: h = np.arctan2(P[i + 1, 1] - y, P[i + 1, 0] - x)
            _whisk(when, what, x, y, h, i + 1, blind, n, reach, k, F[i]); _past(P[a:i + 1, 0], P[a:i + 1, 1], h, step, F[i], 3 * n); _home(F[i], 3 * n + 2 * len(LAGS), x, y, h, W, H, min(1., (i - a) / 60.))
            if i + 1 < b:
                act[i, 1] = (np.arctan2(P[i + 1, 1] - y, P[i + 1, 0] - x) - h + np.pi) % (2 * np.pi) - np.pi
            else:
                act[i, 0] = 1.
                if i + 2 < N:
                    dx, dy = P[i + 1] - P[i]; act[i, 1] = dx; act[i, 2] = dy; act[i, 3] = np.arctan2(P[i + 2, 1] - P[i + 1, 1], P[i + 2, 0] - P[i + 1, 0])
                else: act[i, 0] = 2.
    return F, act
@nb.njit(cache=True)
def _home(out, o, x, y, h, W, H, age):
    out[o] = 2 * x / W - 1; out[o + 1] = 2 * y / H - 1; out[o + 2] = np.cos(h); out[o + 3] = np.sin(h); out[o + 4] = age
@nb.njit(cache=True, fastmath=True)
def _best(F, f, w, o, last, loyal, top, r0, worst):
    "The most alike moment. The moment after the last one is favoured (loyal > 1). One of the `top` best is taken."
    N, D = F.shape; bd = np.full(top, 1e18); bi = np.full(top, -1, np.int64)
    for i in range(N):
        s = 0.; lim = bd[top - 1]
        for j in o:
            v = (F[i, j] - f[j]); s += w[j] * v * v
            if s > lim and not worst: break
        if worst: s = -s
        if s < lim:
            q = top - 1
            while q > 0 and bd[q - 1] > s: bd[q] = bd[q - 1]; bi[q] = bi[q - 1]; q -= 1
            bd[q] = s; bi[q] = i
    if 0 <= last + 1 < N:
        s = 0.
        for j in range(D): v = F[last + 1, j] - f[j]; s += w[j] * v * v
        if s < bd[0] * loyal + 1e-9 and not worst: return last + 1, s
    g = min(top - 1, int(r0 * top)); return bi[g], bd[g]
@nb.njit(cache=True)
def _go(F, act, w, o, x, y, h, when, what, now0, k, step, n, reach, blind, steps, W, H, loyal, top, seed, cut, worst, last, m, lim, maxlen, ox, ow, once):
    np.random.seed(seed); X = np.zeros((steps, 5)); f = np.zeros(F.shape[1]); a = 0; now = now0; bx0, by0, bx1, by1 = lim; miss = 0
    for i in range(steps):
        now += 1; X[i, 0], X[i, 1] = x, y
        if i > a: _stamp(when, what, X[i - 1, 0], X[i - 1, 1], x, y, now, k)
        _whisk(when, what, x, y, h, now, blind, n, reach, k, f); f[:n] *= cut; f[n:2 * n] *= cut; f[2 * n:3 * n] *= cut
        _past(X[a:i + 1, 0], X[a:i + 1, 1], h, step, f, 3 * n); _home(f, 3 * n + 2 * len(LAGS), x - ox, y, h, ow, H, min(1., (i - a) / 60.))
        b, d = _best(F, f, w, o, last, loyal, top, np.random.random(), worst); X[i, 2] = b; X[i, 3] = d; X[i, 4] = 0.
        if b < 0: return X[:i]
        if once: F[b, o[0]] = 1e9
        up = act[b, 0] > 0 or i - a > maxlen
        if not up:
            h += act[b, 1]; x += np.cos(h) * step; y += np.sin(h) * step; last = b
            if not (bx0 < x < bx1 and by0 < y < by1): up = True
        if up:
            X[i, 4] = 1.; ok = False
            if act[b, 0] == 1.: 
                x2, y2 = x + act[b, 1], y + act[b, 2]; h2 = act[b, 3]; last = b; ok = bx0 < x2 < bx1 and by0 < y2 < by1 
            if not ok:
                for _ in range(40):
                    j = np.random.randint(len(F))
                    if act[j, 0] == 1. and j + 1 < len(F): x2, y2 = (F[j + 1, 3 * n + 2 * len(LAGS)] + 1) * ow / 2 + ox, (F[j + 1, 3 * n + 2 * len(LAGS) + 1] + 1) * H / 2; h2 = act[j, 3]; last = j; break
                    x2 = bx0 + np.random.random() * (bx1 - bx0); y2 = by0 + np.random.random() * (by1 - by0); h2 = np.random.random() * 6.28; last = -5
            x, y, h = x2, y2, h2; a = i + 1
    return X
class Seen:
    """Learns a drawing as a list of moments: what lies around the pen (whiskers), where it has just been, where on the sheet it is, and what it did next.
    go() draws: at every step it finds the most alike moment and does what was done then. No averages: every step was once drawn.
    once: every remembered moment may be used a single time, so the new drawing is made of exactly the steps of the old one.
    Weights: eyes (whiskers), body (own last steps), place (where on the sheet). blind: its own last steps, not seen as ink."""
    def __init__(s, lines, W, H, step=1.5, n=16, reach=22., eyes=1., body=1., place=.15, most=60000):
        lines = [q for q in (res(p, step) for p in lines) if len(q) > 3]; P = []; c = 0; L = [0]
        for q in lines:
            P.append(q); c += len(q); L.append(c)
            if c > most: break
        s.P = np.vstack(P); s.L = A(L); s.W, s.H, s.step, s.n, s.reach, s.k, s.blind = W, H, step, n, reach, 1.4 / step, 14
        s.F, s.act = _learn(s.P, s.L, float(W), float(H), s.k, float(step), n, float(reach), s.blind); m = len(LAGS)
        s.F = s.F.astype(np.float32); s.w = np.r_[np.full(n, eyes / n * 6), np.full(2 * n, eyes / n * 2), np.full(2 * m, body / m), place, place, place * .5, place * .5, .15]; s.o = np.argsort(-s.w * s.F.var(0))
    def sheet(s, W, H): return [np.zeros((int(H * s.k) + 1, int(W * s.k) + 1), np.int64), np.zeros((int(H * s.k) + 1, int(W * s.k) + 1)), 1]
    def ink(s, sh, lines):
        for q in lines:
            q = res(q, s.step)
            for a, b in zip(q[:-1], q[1:]): _stamp(sh[0], sh[1], a[0], a[1], b[0], b[1], sh[2], s.k)
        sh[2] += 40
    def go(s, steps, W=None, H=None, sheet=None, at=None, head=0., loyal=1.6, top=3, seed=0, cut=None, worst=False, m=4., box=None, maxlen=100000, place0=None, once=False):
        W, H = W or s.W, H or s.H; sh = sheet or s.sheet(W, H); at = s.P[0] if at is None else at; box = box or (m, m, W - m, H - m)
        X = _go(s.F.copy() if once else s.F, s.act, s.w, s.o, float(at[0]), float(at[1]), float(head), sh[0], sh[1], sh[2], s.k, float(s.step), s.n, float(s.reach), s.blind, steps, float(W), float(H), float(loyal), top, seed, np.ones(s.n) if cut is None else A(cut, float), worst, -5, m, tuple(float(v) for v in box), maxlen, *(map(float, place0) if place0 else (0., float(W))), once); sh[2] += steps + 40
        s.X = X; e = np.flatnonzero(X[:, 4] > 0); a = 0; out = []
        for b in np.r_[e, len(X) - 1]:
            if b - a > 1: out.append(X[a:b + 1, :2].copy())
            a = b + 1
        return out

def lines_of(n):
    "Lines of an earlier drawing, 'thread/name', and its size."
    d = json.loads(next((OUT / n.split("/")[0]).rglob(n.split("/")[1] + ".json")).read_text()); return [A(s["p"], float) for s in d["strokes"] if len(s["p"]) > 1], d["size"]

# ---- said before
@nb.njit(cache=True, fastmath=True)
def _match(lib, n, q, mirror):
    "Best rigid fit of the short passage q (centred, complex) among n centred passages. Returns index, mean square error, rotation."
    b, be, br = -1, 1e18, 1 + 0j; m = len(q); qq = (q.real ** 2 + q.imag ** 2).sum()
    for i in range(n):
        s = 0j; pp = 0.
        for j in range(m): z = lib[i, j]; s += z * q[j].conjugate(); pp += z.real ** 2 + z.imag ** 2
        a = abs(s); e = (pp + qq - 2 * a) / m
        if e < be: b, be, br = i, e, s / max(a, 1e-12)
    return b, be, br
def first_said(lines, m=16, step=1.2, tol=.8, most=30000):
    """Reads a drawing in the order it was drawn. A passage of m steps that was never made before stays. One that was (within tol mm, turned or not)
    is carried to the place where it was first made. Returns kept lines and carried lines (each with the number of its original)."""
    lib = np.zeros((most, m), complex); cen = np.zeros(most, complex); n = 0; keep_, carried = [], []
    for p in lines:
        q = res(p, step); z = q[:, 0] + 1j * q[:, 1]; i = 0; a = 0
        while i + m <= len(z):
            w = z[i:i + m]; c = w.mean(); b, e, r = _match(lib, n, w - c, False) if n else (-1, 9e9, 1)
            if e < tol ** 2:
                if i - a > 1: keep_.append(z[a:i + 1])
                carried.append((b, (w - c) * r + cen[b])); i += m - 1; a = i
            else:
                j = i + 4
                for k in range(max(a, i - m + 1), j - m + 1):
                    if n < most: v = z[k:k + m]; cen[n] = v.mean(); lib[n] = v - cen[n]; n += 1
                i = j
                if i + m > len(z): break
        if len(z) - a > 1: keep_.append(z[a:])
        for k in range(a, len(z) - m + 1, 2):
            if n < most: v = z[k:k + m]; cen[n] = v.mean(); lib[n] = v - cen[n]; n += 1
    f = lambda z: np.c_[z.real, z.imag]; return [f(z) for z in keep_], [(b, f(z)) for b, z in carried]
def pieces(lines):
    "The drawing cut at every crossing."
    from shapely.geometry import MultiLineString; g = shapely.unary_union(MultiLineString([p for p in lines if len(p) > 1])); return [A(x.coords) for x in getattr(g, "geoms", [g])]
def sorted_inside(p, d=.5, way=1, most=2.2):
    "The same turns from most left to most right, then turned and scaled so that both ends are where they were."
    t = turns(p, d)[2]; c = p[-1] - p[0]
    if len(t) < 6 or np.hypot(*c) < 2: return p
    q = walk(np.sort(t)[::way], d); e = q[-1]; z = complex(*c) / complex(*e) if np.hypot(*e) > 1e-6 else 99
    if not 1 / most < abs(z) < most: return None
    k = (q[:, 0] + 1j * q[:, 1]) * z; return np.c_[k.real, k.imag] + p[0]

# ---- never the same movement twice
@nb.njit(cache=True)
def _never(T, free, used, turn, d, k, look_, allow, slack_):
    """Follow the points T with steps of d and turns from `turn`, never making the same k turns in a row more than `allow` times.
    Looks `look_` turns ahead for the way that stays nearest to T. Returns points, letters, and where the pen had to lift."""
    n = len(turn); mod = n ** (k - 1); N = len(T); cap = N * slack_; X = np.zeros((cap, 2)); S = np.zeros(cap, np.int64) - 1; lift = np.zeros(cap, np.int8)
    x, y = T[0]; h = np.arctan2(T[2, 1] - T[0, 1], T[2, 0] - T[0, 0]); g = 0; word = 0; have = 0; c = 0; idx = np.zeros(look_ + 1, np.int64)
    while g < N - 2 and c < cap - 1:
        X[c, 0], X[c, 1] = x, y; c += 1
        best = 1e18; bl = -1; idx[:] = 0; xs = np.zeros(look_ + 1); ys = np.zeros(look_ + 1); hs = np.zeros(look_ + 1); ws = np.zeros(look_ + 1, np.int64); cs = np.zeros(look_ + 1); xs[0], ys[0], hs[0], ws[0] = x, y, h, word; q = 0
        while q >= 0:                                      # depth-first over the next look_ turns
            if q == look_:
                if cs[q] < best: best = cs[q]; bl = idx[0] - 1
                q -= 1; continue
            if idx[q] >= n: idx[q] = 0; q -= 1; continue
            l = idx[q]; idx[q] += 1; w = (ws[q] % mod) * n + l
            if have + q >= k - 1 and not free[g] and used[w] >= allow: continue
            a = hs[q] + turn[l]; xx = xs[q] + np.cos(a) * d; yy = ys[q] + np.sin(a) * d; j = min(N - 1, g + q + 2); cc = cs[q] + (xx - T[j, 0]) ** 2 + (yy - T[j, 1]) ** 2
            if cc >= best: continue
            q += 1; xs[q], ys[q], hs[q], ws[q], cs[q] = xx, yy, a, w, cc; 
            if q < look_: idx[q] = 0
        if bl < 0: lift[c - 1] = 1; g = min(N - 2, g + 8); x, y = T[g]; h = np.arctan2(T[g + 1, 1] - y, T[g + 1, 0] - x); have = 0; word = 0; continue
        word = (word % mod) * n + bl; have += 1; S[c] = bl
        if have >= k and not free[g]: used[word] += 1
        h += turn[bl]; x += np.cos(h) * d; y += np.sin(h) * d
        bd = 1e18; b = g                                   # the wanted point moves on with the pen
        for j in range(g, min(N, g + 6)):
            e = (T[j, 0] - x) ** 2 + (T[j, 1] - y) ** 2
            if e <= bd: bd = e; b = j
        g = max(b, g + (1 if bd > (6 * d) ** 2 else 0))
    return X[:c], S[:c], lift[:c]
def never_twice(path, turn, d=2., k=5, ahead=4, allow=1, slack=3, used=None, free=None):
    "used: an int32 array of len(turn)**k, to let several lines or pens share one stock of movements."
    # free(xy) -> bool: places where a movement may be repeated and costs nothing
    T = res(path, d); used = np.zeros(len(turn) ** k, np.int32) if used is None else used
    if len(T) < 5: return [], []
    X, S, L = _never(T, np.zeros(len(T), bool) if free is None else free(T), used, A(turn, float), d, k, ahead, allow, slack); e = np.flatnonzero(L) + 1; return [q for q in np.split(X, e) if len(q) > 2], np.split(S, e)

def spare(strokes, size, most=4., cell=.4, least=1.2):
    "Paper takes about five passes. In drawing order, the pen lifts wherever `most` passes already lie."
    a = np.zeros((int(size[1] / cell) + 3, int(size[0] / cell) + 3)); o = []
    for s in strokes:
        q = res(s["p"], cell); i = np.clip((q / cell).astype(int), 0, [a.shape[1] - 1, a.shape[0] - 1]); ok = np.zeros(len(q), bool)
        for j, (x, y) in enumerate(i):
            if a[max(0, y - 1):y + 2, max(0, x - 1):x + 2].mean() < most: ok[j] = True; a[y, x] += 1
        e = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0])); o += [{**s, "p": q[x:y]} for x, y in zip(e[::2], e[1::2]) if (y - x) * cell > least]
    return o
