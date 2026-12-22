"""solids / sewn: flat pieces of stiff cloth whose edges are sewn together in the wrong order, then left to settle.
piece outlines -> triangle mesh -> weld the sewn boundary points -> spectral first guess in 3D -> relax (stretch, bend, breath).
Since the first swap (Fable): the cloth can be pinned, has weight, lies on a floor, and can be drawn tight over something hard."""
from xray_core import *
from scipy.spatial import Delaunay
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import eigsh
from shapely.geometry import Polygon, Point
import shapely

# ---------------------------------------------------------------- flat pieces
def even(P, n):
    P = np.vstack([P, P[:1]]); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    t = np.linspace(0, d[-1], n, endpoint=False); return np.c_[np.interp(t, d, P[:, 0]), np.interp(t, d, P[:, 1])]
def scaled(P, area=1.0):
    g = Polygon(P); P = np.asarray(P, float) - [g.centroid.x, g.centroid.y]; return P * np.sqrt(area / g.area)
def rough(r, n=7, lo=.35, hi=1., sharp=True):     # any polygon round a centre
    a = np.sort((np.arange(n) + r.uniform(-.38, .38, n)) / n * 2 * np.pi); q = r.uniform(lo, hi, n); P = np.c_[q * np.cos(a), q * np.sin(a)]
    return P if sharp else chaikin(P, 3)
def chaikin(P, k=2):
    for _ in range(k):
        Q = np.roll(P, -1, 0); P = np.stack([.75 * P + .25 * Q, .25 * P + .75 * Q], 1).reshape(-1, 2)
    return P
def strips(r, k=4):     # union of bars: a cross, a comb, a tee; straight edges that ask to be folded up
    g = shapely.box(-.5, -.3, .5, .3)
    for _ in range(k):
        x0, y0, x1, y1 = g.bounds; w, h = r.uniform(.12, .5), r.uniform(.4, 1.1); c = np.array(g.exterior.interpolate(r.uniform(0, g.length)).coords[0])
        if r.random() < .5: w, h = h, w
        g = g.union(shapely.affinity.rotate(shapely.box(c[0] - w / 2, c[1] - h / 2, c[0] + w / 2, c[1] + h / 2), r.choice([0, 0, 0, 20, -35])))
    if g.geom_type != "Polygon": g = max(g.geoms, key=lambda q: q.area)
    return np.array(Polygon(g.exterior).exterior.coords)[:-1]
import shapely.affinity

def mesh(P, h, r):
    """P closed outline, already evenly sampled; interior hex points. returns uv, tris; first len(P) points are the edge"""
    g = Polygon(P).buffer(0); x0, y0, x1, y1 = g.bounds; y = np.arange(y0, y1, h * .866); Q = np.vstack([np.c_[np.arange(x0, x1, h) + (i % 2) * h / 2, np.full(len(np.arange(x0, x1, h)), v)] for i, v in enumerate(y)])
    Q += r.uniform(-.12, .12, Q.shape) * h; Q = Q[shapely.contains_xy(g.buffer(-.55 * h), Q[:, 0], Q[:, 1])]; V = np.vstack([P, Q]); T = Delaunay(V).simplices; c = V[T].mean(1)
    T = T[shapely.contains_xy(g, c[:, 0], c[:, 1])]; a = V[T]; cr = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]) if False else (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 1, 1] - a[:, 0, 1]) * (a[:, 2, 0] - a[:, 0, 0])
    T = T[np.abs(cr) > 1e-3 * h * h]; cr = cr[np.abs(cr) > 1e-3 * h * h]; T[cr < 0] = T[cr < 0][:, ::-1]; return V, T

class Cloth:
    """pieces: list of outlines (any scale, areas kept). h: thread spacing. sew: list of (i, j) global edge point indices"""
    def __init__(s, outs, h, r):
        s.h = h; s.edge = []; U, T, L = [], [], []; o = 0
        for k, P in enumerate(outs):
            n = max(8, int(round(Polygon(P).length / h))); E = even(np.asarray(P, float), n)
            if not Polygon(E).exterior.is_ccw: E = E[::-1]
            V, t = mesh(E, h, r); U.append(V); T.append(t + o); L += [k] * len(t); s.edge.append(np.arange(n) + o); o += len(V)
        s.uv = np.vstack(U); s.T0 = np.vstack(T); s.piece = np.array(L); s.par = np.arange(o); s.seams = []
    def root(s, i):
        while s.par[i] != i: i = s.par[i]
        return i
    def sew(s, I, J, show=True):
        for i, j in zip(I, J):
            a, b = s.root(i), s.root(j)
            if a != b: s.par[max(a, b)] = min(a, b)
        s.seams.append((np.asarray(I), np.asarray(J), show))
    def close(s):
        rt = np.array([s.root(i) for i in range(len(s.par))]); u, s.w = np.unique(rt, return_inverse=True); T = s.w[s.T0]; s.nv = len(u)
        ok = (T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2]); s.T0, s.piece, s.T = s.T0[ok], s.piece[ok], T[ok]
        E = {}; q = s.T0
        for t in range(len(q)):
            for a in range(3):
                i, j = q[t, a], q[t, (a + 1) % 3]; k = tuple(sorted((s.w[i], s.w[j]))); E.setdefault(k, []).append((t, q[t, (a + 2) % 3], np.linalg.norm(s.uv[i] - s.uv[j])))
        s.E = np.array(list(E)); s.L = np.array([np.mean([z[2] for z in v]) for v in E.values()]); B, BL, sm = [], [], []
        for k, v in E.items():
            if len(v) == 2:
                (t0, a, l0), (t1, b, l1) = v; A, Bb = s.w[a], s.w[b]
                if A == Bb: continue
                # flat distance across the shared edge, from the two triangles
                def hx(t, c):
                    i, j = [x for x in q[t] if x != c]; 
                    if s.w[i] != k[0]: i, j = j, i
                    e = s.uv[j] - s.uv[i]; L = np.linalg.norm(e); e = e / L; d = s.uv[c] - s.uv[i]; return d @ e, abs(d[0] * e[1] - d[1] * e[0])
                x0, y0 = hx(t0, a); x1, y1 = hx(t1, b); B.append((A, Bb, k[0], k[1])); BL.append(np.hypot(x0 - x1, y0 + y1)); sm.append(l0 != l1 or s.piece[t0] != s.piece[t1] or len({*q[t0], *q[t1]}) > 4)
        s.B, s.BL, s.bseam = np.array(B), np.array(BL), np.array(sm); s.border = np.array([k for k, v in E.items() if len(v) == 1]).reshape(-1, 2)
        return s
    def guess(s, r, flat=.6, mix=0.):
        n = s.nv; i, j = s.E.T; w = 1 / s.L ** .0; A = coo_matrix((np.r_[w, w], (np.r_[i, j], np.r_[j, i])), (n, n)).tocsr(); D = np.asarray(A.sum(1)).ravel(); D[D == 0] = 1
        N = diags(D ** -.5) @ A @ diags(D ** -.5); val, vec = eigsh(N, k=4, which="LA", v0=np.ones(n)); o = np.argsort(-val)[1:4]; X = vec[:, o] * (D ** -.5)[:, None]; X = X / X.std(0) * [1, .8, flat]
        d = np.linalg.norm(X[i] - X[j], axis=1); X *= (s.L * d).sum() / (d * d).sum(); s.X = X + r.normal(size=X.shape) * s.h * .02; return s
    def chords(s, reach=.12, keep=.985, score=None):
        """stiffness: points of one piece that lie `reach` apart in the flat refuse to come much closer. score: lines (a, b) in uv it may fold on"""
        from scipy.spatial import cKDTree
        o = []; lo = 0
        for k, e in enumerate(s.edge):
            hi = s.edge[k + 1][0] if k + 1 < len(s.edge) else len(s.uv); U = s.uv[lo:hi]; g = Polygon(s.uv[e]).buffer(s.h * .3); t = cKDTree(U)
            q = t.query_pairs(reach, output_type="ndarray"); d = np.linalg.norm(U[q[:, 0]] - U[q[:, 1]], axis=1); q = q[d > reach * .88]
            if len(q) > 6 * len(U): q = q[np.random.default_rng(1).choice(len(q), 6 * len(U), replace=False)]
            sg = shapely.linestrings(np.stack([U[q[:, 0]], U[q[:, 1]]], 1)); shapely.prepare(g); m = shapely.contains(g, sg)
            for a, b in (score or []): m &= ~shapely.intersects(sg, shapely.LineString([a, b]))
            o.append(q[m] + lo); lo = hi
        q = np.vstack(o); L = np.linalg.norm(s.uv[q[:, 0]] - s.uv[q[:, 1]], axis=1) * keep; q = s.w[q]; m = q[:, 0] != q[:, 1]; s.C, s.CL = q[m], L[m]; return s
    def settle(s, it=3000, bend=.3, seam=.02, breath=.0, damp=.98, g=(0, 0, 0), stiff=.2, pin=None, floor=None, hard=None, skin=.012, grip=.9):
        """pin: welded point indices held where they are. floor: (normal, offset), nothing passes below it and it grips.
        hard: (D, origin, cell) a distance grid of something stiff that the cloth cannot enter; skin is how far it stays off"""
        if not hasattr(s, "C"): s.C, s.CL = np.zeros((0, 2), int), np.zeros(0)
        kb = np.where(s.bseam, seam, bend); P = np.zeros(s.nv, np.bool_)
        if pin is not None: P[np.asarray(pin, int)] = True
        fn, fo = (np.asarray(floor[0], float), float(floor[1])) if floor is not None else (np.zeros(3), 0.)
        D, o, c = hard if hard is not None else (np.zeros((2, 2, 2), np.float32), np.zeros(3), 0.)
        _relax(s.X, s.E, s.L, s.B, s.BL, kb, s.C, s.CL, stiff, s.T, it, breath * s.h, damp, np.asarray(g, float) * s.h, P, fn, fo, np.ascontiguousarray(D, np.float32), np.asarray(o, float), float(c), float(skin), float(grip)); return s
    def strain(s): d = np.linalg.norm(s.X[s.E[:, 0]] - s.X[s.E[:, 1]], axis=1) / s.L; return d.std(), np.abs(d - 1).max()

@njit(cache=True)
def _tri(D, x, y, z):
    i, j, k = int(np.floor(x)), int(np.floor(y)), int(np.floor(z)); a, b, c = x - i, y - j, z - k
    return (((D[i, j, k] * (1 - c) + D[i, j, k + 1] * c) * (1 - b) + (D[i, j + 1, k] * (1 - c) + D[i, j + 1, k + 1] * c) * b) * (1 - a)
            + ((D[i + 1, j, k] * (1 - c) + D[i + 1, j, k + 1] * c) * (1 - b) + (D[i + 1, j + 1, k] * (1 - c) + D[i + 1, j + 1, k + 1] * c) * b) * a)
@njit(cache=True)
def _relax(X, E, L, B, BL, kb, C, CL, kc, T, it, br, damp, g, P, fn, fo, D, Do, Dc, skin, grip):
    n = len(X); old = X.copy(); N = np.zeros((n, 3)); W = np.zeros(n); P0 = X.copy(); hasfloor = fn[0] * fn[0] + fn[1] * fn[1] + fn[2] * fn[2] > 0; s0, s1, s2 = D.shape
    for k in range(it):
        f = min(1., 1.6 * (1 - k / it))          # breath leaves at the end
        N[:] = 0; W[:] = 0
        if br != 0:
            for t in range(len(T)):
                a, b, c = T[t]; u = X[b] - X[a]; v = X[c] - X[a]; q0 = u[1] * v[2] - u[2] * v[1]; q1 = u[2] * v[0] - u[0] * v[2]; q2 = u[0] * v[1] - u[1] * v[0]; m = np.sqrt(q0 * q0 + q1 * q1 + q2 * q2) + 1e-12
                for z in (a, b, c): N[z, 0] += q0 / m; N[z, 1] += q1 / m; N[z, 2] += q2 / m; W[z] += 1
        for i in range(n):
            w = max(W[i], 1.)
            for d in range(3):
                v = (X[i, d] - old[i, d]) * damp; old[i, d] = X[i, d]; X[i, d] += v + br * f * N[i, d] / w + g[d]
        for sw in range(2):
            for e in range(len(E)):
                a, b = E[e]; d0 = X[b, 0] - X[a, 0]; d1 = X[b, 1] - X[a, 1]; d2 = X[b, 2] - X[a, 2]; l = np.sqrt(d0 * d0 + d1 * d1 + d2 * d2) + 1e-12; m = .45 * (l - L[e]) / l
                X[a, 0] += m * d0; X[a, 1] += m * d1; X[a, 2] += m * d2; X[b, 0] -= m * d0; X[b, 1] -= m * d1; X[b, 2] -= m * d2
            if sw == 0:
                for e in range(len(C)):
                    a, b = C[e, 0], C[e, 1]; d0 = X[b, 0] - X[a, 0]; d1 = X[b, 1] - X[a, 1]; d2 = X[b, 2] - X[a, 2]; l = np.sqrt(d0 * d0 + d1 * d1 + d2 * d2) + 1e-12
                    if l < CL[e]:
                        m = .5 * kc * (l - CL[e]) / l
                        X[a, 0] += m * d0; X[a, 1] += m * d1; X[a, 2] += m * d2; X[b, 0] -= m * d0; X[b, 1] -= m * d1; X[b, 2] -= m * d2
                for e in range(len(B)):
                    a, b = B[e, 0], B[e, 1]; d0 = X[b, 0] - X[a, 0]; d1 = X[b, 1] - X[a, 1]; d2 = X[b, 2] - X[a, 2]; l = np.sqrt(d0 * d0 + d1 * d1 + d2 * d2) + 1e-12; m = .5 * kb[e] * (l - BL[e]) / l
                    X[a, 0] += m * d0; X[a, 1] += m * d1; X[a, 2] += m * d2; X[b, 0] -= m * d0; X[b, 1] -= m * d1; X[b, 2] -= m * d2
            for i in range(n):
                if P[i]:
                    X[i, 0] = P0[i, 0]; X[i, 1] = P0[i, 1]; X[i, 2] = P0[i, 2]; continue
                if Dc > 0:
                    x = (X[i, 0] - Do[0]) / Dc; y = (X[i, 1] - Do[1]) / Dc; z = (X[i, 2] - Do[2]) / Dc
                    if x > 1 and y > 1 and z > 1 and x < s0 - 2 and y < s1 - 2 and z < s2 - 2:
                        d = _tri(D, x, y, z)
                        if d < skin:
                            g0 = _tri(D, x + .5, y, z) - _tri(D, x - .5, y, z); g1 = _tri(D, x, y + .5, z) - _tri(D, x, y - .5, z); g2 = _tri(D, x, y, z + .5) - _tri(D, x, y, z - .5); m = (skin - d) / (np.sqrt(g0 * g0 + g1 * g1 + g2 * g2) + 1e-9)
                            X[i, 0] += m * g0; X[i, 1] += m * g1; X[i, 2] += m * g2; old[i, 0] += grip * (X[i, 0] - old[i, 0]); old[i, 1] += grip * (X[i, 1] - old[i, 1]); old[i, 2] += grip * (X[i, 2] - old[i, 2])
                if hasfloor:
                    d = X[i, 0] * fn[0] + X[i, 1] * fn[1] + X[i, 2] * fn[2] - fo
                    if d < 0:
                        X[i, 0] -= d * fn[0]; X[i, 1] -= d * fn[1]; X[i, 2] -= d * fn[2]; old[i, 0] = X[i, 0]; old[i, 1] = X[i, 1]; old[i, 2] = X[i, 2]

# ---------------------------------------------------------------- looking
class Body(Solid):
    """a settled cloth, turned and put on the sheet: mesh + silhouettes + its own seams"""
    def __init__(s, c, R=None, k=100, at=(150, 109), smooth=2):
        X = c.X - c.X.mean(0)
        if R is not None: X = X @ np.asarray(R).T
        s.c = c; m = (X[:, :2].max(0) + X[:, :2].min(0)) / 2; s.v = (X - [m[0], m[1], 0]) * k + [at[0], at[1], 0]; s.t = c.T; s.h = c.h * k; s.lab = np.zeros(len(s.v), int); s.nrm(smooth)
        e = np.sort(s.t[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), 1); s.e, inv = np.unique(e, axis=0, return_inverse=True); s.te = inv.reshape(-1, 3)
    def nrm(s, smooth):
        v, t = s.v, s.t; fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); s.fn = fn / (np.linalg.norm(fn, axis=1)[:, None] + 1e-12); n = np.zeros_like(v)
        for a in range(3): np.add.at(n, t[:, a], fn)
        i, j = s.c.E.T
        for _ in range(smooth):
            n = n / (np.linalg.norm(n, axis=1)[:, None] + 1e-9); m = n.copy(); np.add.at(m, i, n[j]); np.add.at(m, j, n[i]); n = m
        s.n = n / (np.linalg.norm(n, axis=1)[:, None] + 1e-9)
    def sil(s): return s.level(s.n[:, 2] + 1e-6)
    def seamlines(s): return [s.v[[k for q, k in enumerate(w) if q == 0 or k != w[q - 1]]] for w in (s.c.w[I] for I, J, sh in s.c.seams if sh)]
    def open(s): return [s.v[c] for c in chain(s.c.border)] if len(s.c.border) else []

def round3(p, s=1.2, step=.4):
    p = resample(p, step)
    if len(p) < 5: return p
    shut = np.linalg.norm(p[0] - p[-1]) < 1e-6
    q = gaussian_filter1d(p, s / step, axis=0, mode="wrap" if shut else "nearest")
    if not shut: q[0], q[-1] = p[0], p[-1]
    else: q[-1] = q[0]
    return q
def behind(H, p, eps=1.2, d=.7):
    """surfaces in front of a line, judged from the side where fewest are: a line is not hidden by its own skin"""
    p = np.asarray(p); return np.min([H.front(p + [d * np.cos(a), d * np.sin(a), 0], eps) for a in np.arange(8) * np.pi / 4], axis=0)
def show(b, size, w=(.42, .3, .42), hidden=0., sm=1.0, eps=1.2, minlen=2.2, px=.3, seams=True, hits=None):
    """silhouette, seams, open rims, hidden lines left out (or thin)"""
    H = hits or Hits(b, size, px); o = []
    for ps, ww in ((b.sil(), w[0]), (b.seamlines() if seams else [], w[1]), (b.open(), w[2])):
        for p in ps:
            p = round3(p, sm)
            if len(p) < 3: continue
            # a silhouette point lies on the surface; look past its own skin
            f = med(behind(H, p, eps), 4)
            for l, q in runs(p, np.minimum(f, 2)):
                L = np.linalg.norm(np.diff(q[:, :2], axis=0), axis=1).sum()
                if L < minlen: continue
                if l == 0: o += st([q], ww)
                elif hidden and l == 1: o += st([q], hidden)
    return o
def look(b, r, tries=60):
    """choose a turn: the view in which the outline is most knotted for its size, and not edge on"""
    best = None; X0 = b.X - b.X.mean(0)
    for _ in range(tries):
        R = rrot(r); X = X0 @ R.T; n = np.cross(X[b.T[:, 1]] - X[b.T[:, 0]], X[b.T[:, 2]] - X[b.T[:, 0]]); a = np.abs(n[:, 2]).sum() / np.linalg.norm(n, axis=1).sum(); sp = np.ptp(X[:, :2], axis=0)
        q = a * 1. + .25 * sp.min() / sp.max() + r.uniform(0, .05)
        if best is None or q > best[0]: best = (q, R, sp)
    return best[1], best[2]

def crossing(b, H, drawn, w=.34, near=1.3, minlen=4.):
    """where the cloth goes through itself the visible side changes with no edge to say so: draw that, unless a line is there already"""
    from scipy.ndimage import distance_transform_edt, median_filter
    t = H.G[..., 0]; side = np.where(t >= 0, np.where(b.fn[t, 2] < 0, 1., 0.), 0.); side = median_filter(side, 5); D = np.ones(side.shape, bool)
    for s in drawn:
        q = resample(s["p"], .2); i = (q / H.px).round().astype(int); m = (i[:, 0] >= 0) & (i[:, 1] >= 0) & (i[:, 0] < H.W) & (i[:, 1] < H.H); D[i[m, 1], i[m, 0]] = False
    far = distance_transform_edt(D) * H.px > near; o = []
    for c in find_contours(gaussian_filter(side, 1.2), .5): o += clip(gaussian_filter1d(c[:, ::-1] * H.px, 2, axis=0, mode="nearest"), far, H.px, minlen=minlen)
    return st(o, w)
