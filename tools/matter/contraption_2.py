"""Second probes: growth inside hardware, shrink-wrap, load lines, sheds and socks."""
from contraption_1 import *
from contraption_1 import blob, box, bone, lash

def odd(r, s):
    """A stiff part with some character: a slab with bites, ears and one tongue."""
    g = Polygon(box(0, 0, s, s * r.uniform(.35, .8)))
    for _ in range(r.integers(2, 5)):
        b = Polygon(box(r.uniform(-.5, .5) * s, r.uniform(-.4, .4) * s, s * r.uniform(.15, .5), s * r.uniform(.12, .35), r.choice([0, 0, .5, -.4])))
        g = g.union(b) if r.random() < .55 else g.difference(b)
    if r.random() < .7: g = g.union(LineString([(0, 0), (s * r.uniform(-1, 1), s * r.uniform(.5, .9))]).buffer(s * r.uniform(.05, .1)))
    if r.random() < .5: g = g.buffer(s * .07).buffer(-s * .07)
    if hasattr(g, "geoms"): g = max(g.geoms, key=lambda h: h.area)
    return np.array(g.exterior.coords)[:-1]

def q01(seed=11, name="b01-gut", rounds=26, gr=1.045, keep=False):
    """Something grows its skin inside a housing with movable pistons."""
    r = R(seed); W = World(0); case = np.array([[40, 35], [170, 35], [170, 20], [205, 20], [205, 35], [262, 60], [262, 185], [120, 185], [120, 200], [85, 200], [85, 185], [40, 150.]])
    W.stiff(np.r_[case, case[:1]][:-1], fixed=True); W.b[0] = (*W.b[0][:2], False, .4); 
    P = [W.stiff(box(100, 70, 46, 12, .4), m=6), W.stiff(odd(r, 44) + [205, 130], m=6), W.stiff(box(80, 140, 10, 50, -.2), m=6)]
    q = W.soft(blob(r, 26, 22) + [150, 112], d=2, fill=2.4, k=.15, bend=.12, th=.6); W.selfs[len(W.b) - 1] = 2.6
    for i in range(rounds): W.run(28, sub=5, damp=.9); W.grow(q, gr)
    W.run(120, sub=5, damp=.9); B = Board(); B.line(close(W.x[0]), 3, .55)
    for i in (1, 2, 3): B.body(W.x[i], 2, .4)
    B.line(smooth(W.x[4], 3, True), 0, .3); return name, B.flat(), (300, 218)

def q02(seed=12):
    """An odd bracket loaded somewhere: the hatching follows how it carries the load."""
    r = R(seed); return stress(r, unary_union([Polygon(odd(r, 150)), Polygon(odd(r, 110)).buffer(3)]), "b02-load")
def stress(r, g, name, S=(300, 218), nl=2, sep=2.2, load=None, fix=None, w=.22):
    from scipy.sparse import coo_matrix; from scipy.sparse.linalg import spsolve; from skimage.draw import polygon2mask
    if hasattr(g, "geoms"): g = max(g.geoms, key=lambda h: h.area)
    x0, y0, x1, y1 = g.bounds; k = min((S[0] - 50) / (x1 - x0), (S[1] - 40) / (y1 - y0)); from shapely.affinity import affine_transform
    g = affine_transform(g, [k, 0, 0, k, S[0] / 2 - k * (x0 + x1) / 2, S[1] / 2 - k * (y0 + y1) / 2]); H, W = int(S[1] / 1.5), int(S[0] / 1.5)
    f = lambda c: polygon2mask((H, W), np.array(c.coords)[:, ::-1] / 1.5); m = f(g.exterior)
    for h in g.interiors: m &= ~f(h)
    nu = .3; a, b, c, d = 1 / 2 - nu / 6, 1 / 8 + nu / 8, -1 / 4 - nu / 12, -1 / 8 + 3 * nu / 8; e, q, o, l = -1 / 4 + nu / 12, -1 / 8 - nu / 8, nu / 6, 1 / 8 - 3 * nu / 8
    K = np.array([[a, b, c, d, e, q, o, l], [b, a, l, o, q, e, d, c], [c, l, a, q, o, d, e, b], [d, o, q, a, l, c, b, e], [e, q, o, l, a, b, c, d], [q, e, d, c, b, a, l, o], [o, d, e, b, c, l, a, q], [l, c, b, e, d, o, q, a]]) / (1 - nu * nu)
    I, J = np.nonzero(m); N = lambda i, j: i * (W + 1) + j; n4 = np.c_[N(I, J), N(I, J + 1), N(I + 1, J + 1), N(I + 1, J)]; D = np.empty((len(I), 8), int); D[:, ::2] = 2 * n4; D[:, 1::2] = 2 * n4 + 1
    nd = 2 * (H + 1) * (W + 1); A = coo_matrix((np.tile(K.ravel(), len(I)), (np.repeat(D, 8, 1).ravel(), np.tile(D, (1, 8)).ravel())), (nd, nd)).tocsr(); used = np.unique(D); F = np.zeros(nd)
    pts = np.c_[J, I] * 1.5; ext = rs(np.array(g.exterior.coords), 1); sites = [ext[r.integers(len(ext))] for _ in range(5)] if load is None else load; fixd = []
    for s_, p in enumerate(sites):
        i = np.argsort(np.hypot(*(pts - p).T))[:14]
        if s_ < 2: fixd += list(D[i].ravel())
        else: t = r.uniform(0, 6.28) if load is None else pi / 2; F[D[i][:, ::2].ravel()] += np.cos(t); F[D[i][:, 1::2].ravel()] += np.sin(t)
    free = np.setdiff1d(used, fixd); u = np.zeros(nd); u[free] = spsolve(A[free][:, free].tocsc(), F[free]); U = u[D]
    ex = ((U[:, 2] + U[:, 4]) - (U[:, 0] + U[:, 6])) / 2; ey = ((U[:, 5] + U[:, 7]) - (U[:, 1] + U[:, 3])) / 2; gx = ((U[:, 4] + U[:, 6]) - (U[:, 0] + U[:, 2])) / 2 + ((U[:, 3] + U[:, 5]) - (U[:, 1] + U[:, 7])) / 2
    C, Q = np.zeros((H, W)), np.zeros((H, W)); C[I, J] = ex - ey; Q[I, J] = gx; from scipy.ndimage import gaussian_filter as gf; C, Q = gf(C, .8), gf(Q, .8); mag = np.hypot(C, Q); ref = np.median(mag[m])
    lines_ = []; occ = [np.zeros((int(S[1] * 2) + 2, int(S[0] * 2) + 2), bool) for _ in range(nl)]
    def tr(p, fam):
        o = []
        for sg in (1, -1):
            x = np.array(p, float); pr = None; seg = []
            for _ in range(700):
                i, j = int(x[1] / 1.5), int(x[0] / 1.5)
                if not (0 <= i < H and 0 <= j < W and m[i, j]): break
                a = .5 * np.arctan2(Q[i, j], C[i, j]) + fam * pi / 2; v = np.array([np.cos(a), np.sin(a)])
                v = v * sg if pr is None else (-v if v @ pr < 0 else v)
                pr = v; x = x + v * .5; a, b = int(x[1] * 2), int(x[0] * 2); s = int(max(1, sep * (.55 + .6 * np.clip(ref / (mag[i, j] + 1e-12), .2, 2.5))))
                if occ[fam][max(0, a - s):a + s + 1, max(0, b - s):b + s + 1].any(): break
                seg.append(x)
            o.append(seg)
        return np.array(o[1][::-1] + [np.array(p, float)] + o[0])
    B = Board()
    for fam in range(nl):
        cand = r.permutation(len(I))[:4000]
        for c_ in cand:
            p = pts[c_] + .75; a, b = int(p[1] * 2), int(p[0] * 2); s = int(sep * 2)
            if occ[fam][max(0, a - s):a + s + 1, max(0, b - s):b + s + 1].any(): continue
            l = tr(p, fam)
            if l is None or len(l) < 14: continue
            ii = np.clip((l * 2).astype(int), 0, [occ[0].shape[1] - 1, occ[0].shape[0] - 1]); occ[fam][ii[:, 1], ii[:, 0]] = True; B.line(l[::2], 0, w if fam == 0 else w * .8)
    B.line(np.array(g.exterior.coords), 1, .5)
    for h in g.interiors: B.line(np.array(h.coords), 1, .5)
    for s_, p in enumerate(sites): B.body(box(*p, 7, 7, s_), 2, .4)
    return name, B.flat(), S

def q03(seed=13):
    """Odd parts sucked together by a shrinking bag."""
    return pack(seed, "b03-vacuum", 9)
def pack(seed, name, n, xray=False, size=(300, 218)):
    r = R(seed); W = World(0); P = []
    for i in range(n): a = i * 2.4; P.append(W.stiff(rot(odd(r, r.uniform(28, 62)), r.uniform(0, 6)) + np.array(size) / 2 + np.sqrt(i) * 33 * np.array([np.cos(a), np.sin(a) * .8]), m=4, th=.5))
    t = np.linspace(0, 2 * pi, 80, endpoint=False); q = W.soft(np.c_[np.cos(t) * size[0] * .62, np.sin(t) * size[1] * .72] + np.array(size) / 2, d=2.2, k=.0, fill=.1, bend=.03, th=.4, m=.7)
    for i in range(80): W.grow(q, .985 if i < 62 else 1.); W.run(16, sub=5, damp=.8, fr=.1)
    B = Board()
    for x in W.x[:-1]: B.body(x, 0, .35)
    B.line(smooth(W.x[-1], 2, True), 0, .35); return name, B.flat(), size

def q04(seed=14):
    """A line fed between two blocks falls and folds on what it already is."""
    r = R(seed); W = World(.06); W.stiff(box(150, 200, 260, 8), fixed=True); W.stiff(box(120, 160, 60, 6, .5), fixed=True); W.stiff(box(190, 120, 50, 6, -.35), fixed=True)
    N = 620; p = np.c_[150 + .3 * np.sin(np.arange(N) * .3), 30 - np.arange(N) * 1.5][::-1]; q = W.rope(p, d=1.5, bend=.5, th=.4); W.selfs[3] = 2.2; W.sg = 5
    W.run(2300, sub=5, fr=.5); B = Board()
    for x in W.x[:3]: B.body(x, 2, .4)
    B.body(box(141, 14, 14, 18), 2, .4); B.body(box(159, 14, 14, 18), 2, .4); l = W.x[3]; l = l[l[:, 1] > 4]; B.line(smooth(l, 2), 0, .4); return "b04-fall", B.flat(), (300, 218)

def q05(seed=15):
    """An arm that swings; its housing is exactly the room it needs."""
    r = R(seed); part = odd(r, 78); T_ = []; n = 46
    for i in range(n):
        u = i / (n - 1); a = 2.4 * u + .5 * np.sin(5 * u); c = np.array([70 + 150 * u, 110 + 38 * np.sin(3.3 * u)]); T_.append(rot(part + [22, 0], a) + c)
    room = unary_union([poly(t).buffer(1.5) for t in T_]); out = room.buffer(8, join_style=2).buffer(-2); B = Board()
    for g, w in ((room, .35), (out, .45)):
        for h in getattr(g, "geoms", [g]):
            B.line(np.array(h.exterior.coords), 0, w); [B.line(np.array(k.coords), 0, w) for k in h.interiors]
    for i in (0, 4, 9, 15, 22, 30, 38, 45): B.line(close(T_[i]), 0, .2 if i else .6)
    for l in hatch(out.difference(room), -.6, 2.4): B.line(l, 0, .22)
    return "b05-room", B.flat(), (300, 218)

def q06(seed=16):
    """A net hung on pegs with a few heavy things in it."""
    r = R(seed); W = World(.05); nx, ny = 46, 26; I = np.arange(nx * ny).reshape(ny, nx); X = np.stack(np.meshgrid(np.linspace(35, 265, nx), np.linspace(20, 130, ny)), -1).reshape(-1, 2)
    W.x = [X]; W.w = [np.ones(len(X))]; W.G = [np.full(len(X), .05)]; W.n = len(X); W.b = [(0, len(X), False, -1)]; L0, L1 = 230 / (nx - 1), 110 / (ny - 1)
    for i in range(ny):
        for j in range(nx):
            if j < nx - 1: W.tie(I[i, j], I[i, j + 1], L0 * 1.05, 1, 1)
            if i < ny - 1: W.tie(I[i, j], I[i + 1, j], L1 * 1.05, 1, 1)
    for i, j in [(0, 0), (0, 11), (0, 30), (0, 45), (12, 0), (9, 38), (16, 20)]: W.pin(I[i, j])
    for _ in range(7):
        i, j = r.integers(4, ny), r.integers(0, nx); W.w[0][I[i, j]] = .02
    W.run(1500, sub=6); X = W.x[0].reshape(ny, nx, 2); B = Board()
    for i in range(ny): B.line(X[i], 0, .22)
    for j in range(nx): B.line(X[:, j], 0, .22)
    for i, j in np.argwhere(W.w[0].reshape(ny, nx) == .02): B.body(odd(r, 13) + X[i, j] + [0, 6], 1, .4)
    for i, j in np.argwhere(W.w[0].reshape(ny, nx) == 0): B.body(box(*X[i, j], 5, 5, .4), 1, .4)
    return "b06-net", B.flat(), (300, 218)

def q07(seed=17):
    """Bent wire pieces, each hooked in the last, hanging still."""
    r = R(seed); W = World(.04); y = 14; hooks = []; prev = None; x = 150
    def piece(L):
        n = r.integers(2, 6); p = [np.array([0, 0.])]; a = pi / 2
        for i in range(n): a = pi / 2 + r.normal(0, .9); p.append(p[-1] + L * r.uniform(.4, 1) * np.array([np.cos(a), np.sin(a)]))
        return np.array(p)
    B = Board(); node = [(np.array([60., 16]), 0), (np.array([150., 16]), 0), (np.array([240., 16]), 0)]
    B.line(np.array([[30, 16], [270, 16.]]), 0, .8); k = 0
    while node and k < 34:
        c, dep = node.pop(0); p = piece(r.uniform(9, 26)); nb = 2 if r.random() < .5 and dep < 4 else 1; tips = [p[-1]]
        br = p[r.integers(1, len(p))]; tip2 = br + [r.uniform(-34, 34), r.uniform(2, 14)]; tips = tips + [tip2] if nb == 2 else tips
        com = np.mean(np.r_[p, tips], 0); a = pi / 2 - np.arctan2(com[1], com[0]); f = lambda q: rot(q, a) + c
        h = np.linspace(-.3 * pi, 1.15 * pi, 16); hook = lambda t, s=1: np.c_[2.6 * np.cos(h) * s, 2.6 * np.sin(h)] + t + [-2.6 * s, 0]
        P = f(smooth(p, 5)); top = c + np.c_[2.6 * np.cos(h + pi), 2.6 * np.sin(h + pi)] + [0, 1.4]; ends = [f(t) for t in tips]; w = r.choice([.3, .4, .55]); B.line(np.r_[top[::-1], P, hook(ends[0])], 0, w)
        if nb == 2: B.line(np.r_[f(br[None]), hook(ends[1])], 0, w)
        for e in ends:
            if e[1] < 185 and 20 < e[0] < 280: node.append((e + [-2.6, 1.5], dep + 1))
        k += 1
    return "b07-hooks", B.flat(), (300, 218)

def q08(seed=6):
    """The harness again, solved properly, empty."""
    r = R(seed); L = Lump(r, 62, sq=(1.25, 1, .9), amp=.2); S = Scene(view(.5, -.35), k=6)
    for i in range(5): L.strap(r.normal(0, 1, 3), r.uniform(-18, 18), r.uniform(5, 9), .08)
    S.surf(L.grid(), sil=False, cv=True)
    for i in range(5): S.surf(L.band(i, L.st[i][2] / .55, up=.7 + .5 * i), cv=True, sil=False, rim=("u0", "u1"), hide=True)
    return "b08-harness-empty", S.flat(ghost=(1.2, 1.6)), (300, 218)

if __name__ == "__main__":
    for n in sys.argv[1:]:
        try: f = globals()[n]; m, s, z = f(); print(m, len(s), flush=True); ink.save(T, m, s, z, seed=f.__defaults__[0], params={"doc": f.__doc__})
        except Exception as e: import traceback; traceback.print_exc()
