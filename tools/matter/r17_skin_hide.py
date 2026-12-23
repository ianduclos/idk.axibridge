"""A hide under tension. A flat scrap (polygon) is a net of springs that only pull; some places are pinned elsewhere, some gathered, one side may be nailed to a straight batten, slits are cut before pulling.
    h = Hide(scrap, slits, step); h.pull(material point, target); h.gather(a, b, target, size); h.batten(a, b, A, B); h.solve(slack)
    h.X (rest) h.x (pulled) h.T (triangles); h.shape() the outline with its slits; h.maps(f) what each place of the sheet feels"""
from r17_skin_pile import *
from scipy.spatial import Delaunay
class Hide:
    def __init__(s, scrap, slits=(), step=5., seed=0):
        g = np.random.default_rng(seed); s.scrap, s.step = scrap, step; x0, y0, x1, y1 = scrap.bounds; q = [[x + (step / 2 if j % 2 else 0), y] for j, y in enumerate(np.arange(y0, y1, step * .87)) for x in np.arange(x0, x1, step)]; q = A(q) + g.normal(size=(len(q), 2)) * step * .06; q = q[shapely.contains_xy(scrap.buffer(-step * .45), q[:, 0], q[:, 1])]
        e = []; ring_ = shapely.get_coordinates(scrap.exterior)
        for a, b in zip(ring_[:-1], ring_[1:]): n = max(1, int(np.hypot(*(b - a)) / step)); e += [a + (b - a) * k / n for k in range(n)]
        s.nb = len(e); s.X = np.vstack([e, q]); T_ = Delaunay(s.X).simplices; c = s.X[T_].mean(1); ok = shapely.contains_xy(scrap, c[:, 0], c[:, 1]); T_ = T_[ok]
        for a, b in slits:
            l = shapely.LineString([a, b]); P_ = shapely.polygons(s.X[T_]); T_ = T_[~shapely.crosses(P_, l) & ~shapely.contains(P_, l)]
        s.T = T_; E = np.sort(np.vstack([T_[:, [0, 1]], T_[:, [1, 2]], T_[:, [2, 0]]]), 1); s.E = np.unique(E, axis=0); s.x = s.X.copy(); s.fix = {}
    def near(s, p, edge=True): d = np.hypot(*(s.X[:s.nb if edge else None] - A(p, float)).T); return int(np.argmin(d))
    def map(s, q):
        "Points of the uncut hide, where they are now (nan outside)."
        q = A(q, float); P_ = shapely.polygons(s.X[s.T]); i, t = shapely.STRtree(P_).query(shapely.points(q), predicate="intersects"); out = np.full(q.shape, np.nan); a, b, c = (s.X[s.T[t, k]] for k in range(3)); M = np.stack([b - a, c - a], -1); l = np.linalg.solve(M, (q[i] - a)[..., None])[..., 0]; x = s.x[s.T[t]]; out[i] = x[:, 0] + l[:, :1] * (x[:, 1] - x[:, 0]) + l[:, 1:] * (x[:, 2] - x[:, 0]); return out
    def drawn_in(s, k, n, L_, spread, seed=0):
        "Hairs from pinned vertex k into the hide, straight in the uncut hide."
        g = np.random.default_rng(seed); o = s.X[k]; c = A(s.scrap.centroid.coords[0]) - o; a = np.arctan2(c[1], c[0]); out = []
        for _ in range(n):
            t = a + spread * g.normal(); b0 = .4 if _ < 3 else L_ * g.uniform(.04, .6); r = np.linspace(b0, min(L_, b0 + L_ * g.uniform(.3, .7)), 60); q = s.map(o + r[:, None] * A([np.cos(t), np.sin(t)])); q = q[~np.isnan(q[:, 0])]
            if len(q) > 6: out.append(soft(q[::3], 2))
        return out
    def pull(s, p, to, edge=True, n=1): 
        d = np.hypot(*(s.X[:s.nb if edge else None] - A(p, float)).T)
        for i in np.argsort(d)[:n]: s.fix[int(i)] = A(to, float) + (s.X[i] - s.X[np.argmin(d)]) * .15
        return s
    def gather(s, a, b, to, size=10., seed=0):
        g = np.random.default_rng(seed); i, j = s.near(a), s.near(b); k = np.arange(i, j + 1) if i <= j else np.r_[np.arange(i, s.nb), np.arange(0, j + 1)]; n = len(k); d = s.X[k[-1]] - s.X[k[0]]; d = d / np.hypot(*d); m = A([-d[1], d[0]])
        for q, v in enumerate(k):
            if q % 3 == 0 or q == n - 1: s.fix[int(v)] = A(to, float) + d * (q / (n - 1) - .5) * size + m * g.normal() * size * .28
        return s
    def batten(s, a, b, A_, B_):
        i, j = s.near(a), s.near(b); k = np.arange(i, j + 1) if i <= j else np.r_[np.arange(i, s.nb), np.arange(0, j + 1)]
        for q, v in enumerate(k): s.fix[int(v)] = A(A_, float) + (A(B_, float) - A(A_, float)) * q / (len(k) - 1)
        return s
    def solve(s, slack=.72, it=3500):
        i, j = s.E.T; L0 = np.hypot(*(s.X[i] - s.X[j]).T) * slack; x = s.x.copy(); F_ = A(list(s.fix.values())); k = A(list(s.fix.keys())); start = x.copy(); n = len(x); deg = np.bincount(np.r_[i, j], minlength=n).astype(float); v = np.zeros_like(x)
        w = np.exp(-(np.hypot(*(s.X[:, None] - s.X[k][None]).transpose(2, 0, 1)) / 60.) ** 2) + 1e-6; x = x + (w[..., None] * (F_ - s.X[k])[None]).sum(1) / w.sum(1)[:, None]                    # a first guess
        for q in range(it):
            d = x[j] - x[i]; l = np.hypot(*d.T) + 1e-9; t = np.maximum(l - L0, 0) / l + .06 * np.minimum(l - L0, 0) / l; f = d * t[:, None]; g = np.stack([np.bincount(i, f[:, c], n) - np.bincount(j, f[:, c], n) for c in (0, 1)], 1); v = .93 * v + .16 * g; x = x + v; x[k] = F_; v[k] = 0
        s.x = x; return s
    def shape(s): P_ = shapely.polygons(s.x[s.T]); P_ = P_[shapely.area(P_) > 1e-4]; return unary_union(shapely.set_precision(P_, .001)).buffer(.05).buffer(-.05)
    def move(s, scale, shift): s.x = s.x * scale + A(shift, float); return s
    def maps(s, f):
        "On f's grid: inside, rest place (X, Y), direction of the pull, how one-sided it is (0..1), area change J (1 = as cut, small = crushed)."
        P_ = shapely.polygons(s.x[s.T]); a, b, c = (s.X[s.T[:, k]] for k in range(3)); p, q, r = (s.x[s.T[:, k]] for k in range(3)); M = np.stack([b - a, c - a], -1); D = np.stack([q - p, r - p], -1); F_ = D @ np.linalg.inv(M); J = np.abs(np.linalg.det(F_)); U, sv, _ = np.linalg.svd(F_); pt = np.c_[f.x.ravel(), f.y.ravel()]; x0, y0 = s.x.min(0) - 2; x1, y1 = s.x.max(0) + 2; k = np.flatnonzero((pt[:, 0] > x0) & (pt[:, 0] < x1) & (pt[:, 1] > y0) & (pt[:, 1] < y1)); i, t = shapely.STRtree(P_).query(shapely.points(pt[k]), predicate="intersects"); tri = np.full(len(pt), -1); tri[k[i]] = t
        ok = tri >= 0; t = tri[ok]; inv = np.linalg.pinv(F_[t]); X = a[t] + np.einsum("nij,nj->ni", inv, pt[ok] - p[t]); g = lambda v: s._fill(f, ok, v); e = U[t][:, :, 0]; n2 = np.stack([e[:, 0] ** 2 - e[:, 1] ** 2, 2 * e[:, 0] * e[:, 1]], 1); an = 1 - sv[t, 1] / np.maximum(sv[t, 0], 1e-6)
        s.F = F_; s.tri, s.ok = tri.reshape(f.shape), ok.reshape(f.shape); return dict(on=s.ok, X=g(X[:, 0]), Y=g(X[:, 1]), pull=.5 * np.arctan2(g(n2[:, 1] * an), g(n2[:, 0] * an)), an=g(an), J=np.exp(g(np.log(J[t] + 1e-3))), F=np.stack([[g(F_[t][:, i, j]) for j in range(2)] for i in range(2)]))
    def _fill(s, f, ok, v, sm=2.6): m = ok.reshape(f.shape).astype(float); q = np.zeros(ok.shape); q[ok] = v; w = gaussian_filter(m, sm); w2 = gaussian_filter(m, 9.); z = q.reshape(f.shape); return np.where(w > .02, gaussian_filter(z, sm) / np.maximum(w, 1e-6), gaussian_filter(z, 9.) / np.maximum(w2, 1e-9))
    def fit(s, box): x, y, W, H_ = box; lo, hi = s.x.min(0), s.x.max(0); k = min(W / (hi[0] - lo[0]), H_ / (hi[1] - lo[1])); s.x = (s.x - (lo + hi) / 2) * k + A([x + W / 2, y + H_ / 2]); s.k = k; return s
    def turn(s, deg): a = np.radians(deg); R = A([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]); s.x = s.x @ R.T; return s
def clip(S, g, step=.3):
    "Strokes cut to an area, without breaking them where they cross themselves."
    shapely.prepare(g); out = []
    for s in S:
        p = res(s["p"], step); m = shapely.contains_xy(g, p[:, 0], p[:, 1])
        if m.all(): out.append({**s, "p": s["p"]}); continue
        e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); out += [line(p[a:b], s["w"], s["c"], .02) for a, b in zip(e[::2], e[1::2]) if b - a > 2]
    return out
