"""Built (round 14): the PEGS instrument of round 13, laid for a real pen on A2.

What is new against r13_open_pegs:
  bend()   every line is laid on fans of rails a few degrees apart and then relaxed along its own length, more where it is far from a peg
           and less close to one. Bends become curves, straight runs stay straight. Points: 0.4 mm apart in a bend, few on a straight.
  trim()   the two loose ends of an open line are cut back until the line has a neighbour on both sides.
  ring()   lines that are closed from the start and have no ends at all.
  laid()   lay once, keep the result in work/ (the laying is the slow part), so that the look can be tried without laying again.
"""
import sys, time, pickle, hashlib
from r14_lib import *
from r13_open_pegs import *
from r13_open_lib import crossings, stir
from r13_open_e import sound
from scipy import ndimage as nd
from scipy.spatial import cKDTree
T = "r14-built"; WORK = OUT / T / "work"; WORK.mkdir(parents=True, exist_ok=True)
INK, RED, BLUE, YELLOW, GREEN, ORANGE = "#100F0F", "#D14D41", "#4385BE", "#D0A215", "#879A39", "#DA702C"

from r13_open_pegs import _pull
def lay(P, pitch=.8, r0=2., sweeps=700, rounds=5, more=14, slack=.3, fan=7., smooth=True, ends=None):
    """r13_open_pegs.lay, with limits() rewritten so that bundles facing each other in a triangle do not overlap. The shortest line. Strands keep `pitch` between them on every triangle edge and on extra rails that fan out round each peg, one per `fan` degrees.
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
    group = {}
    for (a, b, c, h), r in fans: group.setdefault((a, b, c), []).append(r)
    corner = [(a, b, c) for t in P.tris() for a, b, c in (t, (t[1], t[2], t[0]), (t[2], t[0], t[1])) if W[key(a, b)] + W[key(a, c)] > W[key(b, c)]]; lim = np.full(len(R), np.inf)
    def outer(a, b, c):
        "The outermost strand of the bundle that turns round corner a, as it lies now."
        m = (W[key(a, b)] + W[key(a, c)] - W[key(b, c)]) // 2 - 1; q = []
        for i, j in ((a, b), (a, c)): e = key(i, j); z = rails[e]; k = first[z] + (m if i < j else W[e] - 1 - m); q.append(o[z] + s[k] * u[z])
        g_ = group.get((a, b, c), []); return A([q[0]] + [o[z] + s[first[z + 1] - 1] * u[z] for z in g_] + [q[1]])
    def limits(final=False):
        "A bundle may bulge at most to the middle between itself and what it really faces, the other two bundles of its triangle as they lie now."
        out = {x: outer(*x) for x in corner}
        for (a, b, c), g_ in group.items():
            face = [out[x] for x in ((b, c, a), (c, a, b)) if x in out]
            for r in g_:
                far = L[r]
                for q in face:
                    d = np.diff(q, axis=0); v = q[:-1] - o[r]; z = u[r, 0] * d[:, 1] - u[r, 1] * d[:, 0]; z = np.where(np.abs(z) < 1e-12, 1e-12, z); t = (v[:, 0] * d[:, 1] - v[:, 1] * d[:, 0]) / z; m = (v[:, 0] * u[r, 1] - v[:, 1] * u[r, 0]) / z; t = t[(m >= -1e-9) & (m <= 1 + 1e-9) & (t > 0)]
                    if len(t): far = min(far, t.min())
                mine = s[first[r + 1] - 1]; want = mine + .4 * (far - mine) - (.25 * pitch if far < L[r] else 0) * (far - mine < .5 * pitch)
                top = max(.05 * L[r], min(want, L[r])); mar[r, 1] = L[r] - top; mar[r, 0] = min(rad[int(np.argmin(np.hypot(*(p - o[r]).T)))], .45 * L[r], .9 * top)
    for rnd in range(rounds + more):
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

def laid(tag, P, pitch, r0=2., fan=7., again=False, **k):
    "lay(), remembered. Returns [(name of the line, points)]."
    r = np.asarray(r0, float); h = hashlib.md5(repr((sorted((e, tuple(w)) for e, w in P.w.items()), P.p.round(4).tolist(), pitch, r.tolist(), fan, sorted(k.items()))).encode()).hexdigest()[:10]; f = WORK / f"laid-{tag}-{h}.pkl"
    if f.exists() and not again: L, P.info = pickle.loads(f.read_bytes()); return L
    t = time.time(); k = dict(dict(ends="free"), **k); L = lay(P, pitch, r0, fan=fan, **k); f.write_bytes(pickle.dumps((L, P.info))); print(tag, P.info, round(time.time() - t, 1), "s", flush=True); return L

def even_steps(q, d):
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; k = np.r_[True, np.diff(L) > 1e-9]; q, L = q[k], L[k]; t = np.linspace(0, L[-1], max(3, int(L[-1] / d) + 1)); return np.c_[np.interp(t, L, q[:, 0]), np.interp(t, L, q[:, 1])]

def bend(q, pegs, soft=7., share=.33, step=.5, least=.6):
    """Relax a laid line along its own length: a Gaussian whose reach is `share` of the distance to the nearest peg, at most `soft` mm.
    Neighbouring strands get nearly the same reach, so they stay neighbours."""
    shut = np.allclose(q[0], q[-1]); q = even_steps(q, step); tree = cKDTree(pegs); s = np.clip(share * tree.query(q)[0], least, soft)
    u = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T) * 2 / (s[1:] + s[:-1]))]; n = max(8, int(u[-1] / .12)); t = np.linspace(0, u[-1], n + 1); z = np.c_[np.interp(t, u, q[:, 0]), np.interp(t, u, q[:, 1])]; g = 1 / (u[-1] / n)
    if shut: z = nd.gaussian_filter1d(z[:-1], g, axis=0, mode="wrap"); return np.vstack([z, z[:1]])
    a, b = 2 * z[0] - z[1:][::1][: int(4 * g) + 1][::-1], 2 * z[-1] - z[:-1][::-1][: int(4 * g) + 1]; m = len(a); return nd.gaussian_filter1d(np.vstack([a, z, b]), g, axis=0, mode="nearest")[m:m + n + 1]

def spare(q, tol=.012, most=.45):
    "Few points on a straight, close points in a bend: splined to 0.2 mm, then thinned to a tolerance no pen can show."
    from scipy.interpolate import CubicSpline
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; k = np.r_[True, np.diff(L) > 1e-6]; q, L = q[k], L[k]
    if len(q) < 4: return q
    shut = np.allclose(q[0], q[-1])
    if shut: q = q.copy(); q[-1] = q[0]
    t = np.linspace(0, L[-1], int(L[-1] / .2) + 2); f = CubicSpline(L, q, bc_type="periodic" if shut else "natural"); p = f(t); d2 = f(t, 2); d1 = f(t, 1); c = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / np.maximum(np.hypot(*d1.T), 1e-6) ** 3
    c = nd.maximum_filter1d(c, 5); h = np.where(c > .004, np.minimum(most, np.sqrt(8 * tol / np.maximum(c, 1e-6))), np.minimum(8., np.sqrt(8 * tol / np.maximum(c, 1e-6))))      # sagitta rule; a real bend never coarser than `most`
    u = np.r_[0, np.cumsum(np.diff(t) * 2 / (h[1:] + h[:-1]))]; i = np.unique(np.r_[0, np.searchsorted(u, np.arange(1, int(u[-1]) + 1)), len(p) - 1]); return p[np.clip(i, 0, len(p) - 1)]

def smooth(L, P, soft=7., share=.33): return [(k, bend(q, P.p[:P.n], soft, share)) for k, q in L]

def trim(L, reach, least=20., run=12, rounds=12):
    "Open lines lose their ends as far as they have no neighbour within `reach` on both sides, again and again until nothing more goes. Closed lines are left alone."
    Q = [(k, q if np.allclose(q[0], q[-1]) else even_steps(q, 1.), np.allclose(q[0], q[-1])) for k, q in L]
    for _ in range(rounds):
        E_ = [even_steps(q, 1.) if shut else q for _, q, shut in Q]; X = np.vstack(E_); own = np.concatenate([np.full(len(q), i) for i, q in enumerate(E_)]); at = np.concatenate([np.arange(len(q)) for q in E_]); tree = cKDTree(X); out = []; gone = 0
        for i, (k, q, shut) in enumerate(Q):
            if shut: out.append((k, q, shut)); continue
            d = np.gradient(q, axis=0); d /= np.maximum(np.hypot(*d.T), 1e-9)[:, None]
            def held(j):
                nb = np.array(tree.query_ball_point(q[j], reach)); nb = nb[(own[nb] != i) | (abs(at[nb] - j) > 4 * reach)]
                if not len(nb): return False
                s = d[j, 0] * (X[nb, 1] - q[j, 1]) - d[j, 1] * (X[nb, 0] - q[j, 0]); return (s > .1).any() and (s < -.1).any()
            def first_(js):
                n = 0
                for j in js:
                    n = n + 1 if held(j) else 0
                    if n == run: return j
                return None
            a = first_(range(len(q)))
            if a is None: gone += len(q); continue
            b = first_(range(len(q) - 1, -1, -1)); a -= run - 1; b += run - 1; gone += a + len(q) - 1 - b
            if b - a > least: out.append((k, q[a:b + 1], shut))
        Q = out
        if not gone: break
    return [(k, q) for k, q, _ in Q]

def middle(S, box=(9, 9, 576, 402), fit=False):
    "Put the middle of the drawing in the middle of a window."
    X = np.vstack([s["p"] for s in S]); lo, hi = X.min(0), X.max(0); m = A([box[0] + box[2] / 2, box[1] + box[3] / 2]); print("drawing", (hi - lo).round(1), "window", box[2:]); return [{**s, "p": s["p"] - (lo + hi) / 2 + m} for s in S]

def strokes(L, w, cols): return [dict(p=spare(q), w=w, c=cols[k % len(cols)] if not callable(cols) else cols(k)) for k, q in L]

def bells(rows=7, miss=(4,), W=576., H=409.6, n=8, xs=(.30, .62, .44, .75, .28, .58, .72, .40), seed=4, pad=.125, fat=.35, wrong=(2, 3), plan=None, at=(9., 5.)):
    "Plain hunting as r13_open_f.f5 rings it; miss: the rows (from 0) where the pair `wrong` stays put. -> all positions, one array a step."
    rr = np.random.default_rng(seed); y = np.linspace(pad * H, H - pad * H, n); xx = W * A(xs); r = list(range(n)); Q = [np.c_[xx, y]]
    for t in range(rows):
        a = r[:]; r = r[:]; i = 0; p = () if t % 2 == 0 else (0, n - 1); p = wrong if t in miss else p
        while i < n:
            if i in p or i + 1 >= n: i += 1
            else: r[i], r[i + 1] = r[i + 1], r[i]; i += 2
        for h in np.linspace(0, np.pi, 9)[1:]:
            z = np.zeros((n, 2))
            for b in range(n): i, j = a.index(b), r.index(b); c = A([xx[i] + xx[j], y[i] + y[j]]) / 2; v = A([xx[i], y[i]]) - c; sg = 1 if min(i, j) % 2 == 0 else -1; z[b] = c + v * np.cos(h) + sg * fat * A([-v[1], v[0]]) * np.sin(h)
            Q.append(z + rr.normal(0, .02 * W / 900, z.shape))
    return [q + A(at) for q in Q]

def wide(q, by=300.): q = np.vstack(q) if isinstance(q, list) else q; lo, hi = q.min(0), q.max(0); return (*(lo - by), *(hi + by))
def grown(P, seed, size, taken=()):
    "A connected group of pegs, from one peg outward by shortest edges."
    g = {seed}
    while len(g) < size:
        c = [(np.hypot(*(P.p[a] - P.p[b])), b if a in g else a) for a, b in P.edges() if (a in g) != (b in g) and max(a, b) < P.n and not ({a, b} - g) & set(taken)]
        if not c: break
        g.add(min(c)[1])
    return g
def rung(Q, seeds, by=300., most=None):
    "Pegs that go through Q, with one closed ring round each group [(peg to start from, how many pegs)]. most: stop when the lines cross this many edges."
    P = Pegs(Q[0], wide(Q, by)); taken = set()
    for s, n in seeds:
        if s in taken: continue
        g = grown(P, s, n, taken); taken |= g
        if len(g) > 1: P.loop(g)
    if most: P.done = stir(P, Q[1:], most)
    else: P.path(Q[1:])
    return P

def chart(name, S, boxes=()):
    "A map of something larger than the paper, shrunk, only to choose windows on. Not a picture of a sheet."
    from PIL import ImageDraw
    X = np.vstack([s["p"] for s in S]); lo, hi = X.min(0) - 10, X.max(0) + 10; k = 1500 / (hi - lo).max(); im = Image.new("RGB", tuple(int(x) for x in (hi - lo) * k * 2), "#FFFCF0"); d = ImageDraw.Draw(im)
    for s in sorted(S, key=lambda s: -RP.rgb(s["c"]).sum()): d.line([tuple(x) for x in (s["p"] - lo) * k * 2], fill=s["c"], width=1)
    for i, b in enumerate(boxes): q = (A([[b[0], b[1]], [b[0] + b[2], b[1] + b[3]]]) - lo) * k * 2; d.rectangle([tuple(q[0]), tuple(q[1])], outline="#AF3029", width=8)
    f = WORK / f"{name}-map.jpg"; im = im.resize((im.width // 2, im.height // 2), Image.LANCZOS); im.save(f, quality=85); print("map", f.name, "from", lo.round(), "to", hi.round(), "mm; 1 px =", round(1 / k, 2), "mm"); return f
def window(S, x, y, w=576., h=402., turn=0., size=A2):
    "Cut a window out of something larger: its middle at x, y, turned by `turn` degrees; it lands with 9 mm of paper round it."
    c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn)); R = A([[c, -s], [s, c]]); return crop([{**q, "p": (q["p"] - [x, y]) @ R + [size[0] / 2, size[1] / 2]} for q in S], ((size[0] - w) / 2, (size[1] - h) / 2, w, h))

def churn(P, turns, seed, reach=1e9, most=None, one_way=False, rest=0.):
    "Random history: again and again two neighbours change places by a half turn, so the pegs always end on the same spots. rest: chance that a turn goes back the other way."
    r = np.random.default_rng(seed); n = 0
    for _ in range(turns):
        E_ = sorted((a, b) for a, b in P.edges() if max(a, b) < P.n and np.hypot(*(P.p[a] - P.p[b])) < reach); a, b = E_[r.integers(len(E_))]; sg = 1 if (one_way or r.random() > .5) else -1; old = P.p.copy(), dict(P.T), dict(P.w)
        P.path([z + r.normal(0, 1e-3, z.shape) for z in half(P.p[:P.n], a, b, sg, 12)])
        if most and P.total() > most: P.p, P.T, P.w = old; break
        n += 1
    return n

def reduce(P, target):
    "A line far too long to draw: keep only the proportions of its crossing numbers, as a set of closed lines crossing about `target` edges."
    w = {e: sum(x) for e, x in P.w.items()}; t = sum(w.values()); w = {e: 2 * round(x * target / t / 2) for e, x in w.items()}; T_ = P.tris()
    for _ in range(400):
        bad_ = 0
        for t_ in T_:
            e = [key(t_[i], t_[(i + 1) % 3]) for i in range(3)]; m = max(e, key=w.get); o = sum(w[x] for x in e) - w[m]
            if w[m] > o: w[m] = o - o % 2; bad_ += 1
        if not bad_: break
    P.w = {e: [int(x)] for e, x in w.items()}; P.k = 1; P.many = {}; return bad_
