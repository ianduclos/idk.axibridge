"""limb's own tools: a contour drawn by decision.
spine(P) -> (p, l, r): a smooth curve through control points (x, y, left half-width, right half-width), 0.5 mm steps.
mass(p, l, r): its area.  strands(p, l, r, gap, w, c): strokes that run along it and end against the contour."""
from r17_lib import *
from scipy.interpolate import CubicSpline, PchipInterpolator
from shapely.affinity import translate, rotate, scale
K = "#100F0F"; T = "r17-limb"; RED = "#D14D41"; BLUE = "#205EA6"; YEL = "#D0A215"
def curve(P, closed=False, step=.5):
    "Smooth line through points (centripetal parameter, so that close points don't overshoot)."
    P = A(P, float); P = np.vstack([P, P[:1]]) if closed else P
    t = np.r_[0, np.cumsum(np.hypot(*np.diff(P[:, :2], axis=0).T) ** .6)]
    f = CubicSpline(t, P[:, :2], bc_type="periodic" if closed else "natural"); u = np.linspace(0, t[-1], 6000); q = f(u); s = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
    n = max(4, int(s[-1] / step)); v = np.interp(np.linspace(0, s[-1], n), s, u); return f(v), v, t
def spine(P, step=.5):
    P = A(P, float); p, v, t = curve(P, step=step); return (p,) + tuple(np.maximum(.05, PchipInterpolator(t, P[:, k])(v)) for k in (2, 3 if P.shape[1] > 3 else 2))
def norm(p): d = np.gradient(p, axis=0); d /= np.hypot(*d.T)[:, None]; return np.c_[d[:, 1], -d[:, 0]]     # left of travel, y down
def mass(p, l, r): return body(p + norm(p) * ((l - r) / 2)[:, None], (l + r) / 2).buffer(0)
def runs(ok, least=3):
    e = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0])); return [(a, b) for a, b in zip(e[::2], e[1::2]) if b - a >= least]
def strands(p, l, r, gap, w, c, off=0.):
    n = norm(p); out = []
    for v in np.arange(-np.ceil(r.max() / gap), np.ceil(l.max() / gap) + 1) * gap + off:
        for a, b in runs((v < l - w / 2) & (v > -r + w / 2)): out.append(line(p[a:b] + n[a:b] * v, w, c))
    return out
def shape(P, closed=True): p = curve(P, closed)[0]; return shapely.Polygon(p).buffer(0)
from scipy.spatial import cKDTree
def field(angle, pitch, ink, w, c, box=(9.5, 9.5, 575, 401), d=.35, least=.4, off=0.):
    "Ruled rows that are pen-down where ink(points, row, s) is true. s: mm along the row."
    x, y, W, H = box; m = A([x + W / 2, y + H / 2]); Rr = np.hypot(W, H) / 2; u = A([np.cos(angle), np.sin(angle)]); n = A([-u[1], u[0]]); s = np.arange(-Rr, Rr, d); ks = np.arange(-Rr, Rr, pitch) + off; out = []
    J, I = np.meshgrid(np.arange(len(ks)), np.arange(len(s)), indexing="ij"); q = m + ks[J][..., None] * n + s[I][..., None] * u
    ok = (q[..., 0] > x) & (q[..., 0] < x + W) & (q[..., 1] > y) & (q[..., 1] < y + H); v = np.zeros(ok.shape, bool); v[ok] = ink(q[ok], J[ok], s[I[ok]])
    for j in range(len(ks)):
        for a, b in runs(v[j], 1):
            if (b - a) * d >= least: out.append(dict(p=q[j][[a, b - 1]] if b - a > 1 else np.vstack([q[j][a], q[j][a] + u * .15]), w=w, c=c))
    return out
def noise(shape, soft, seed):
    "Smooth random numbers made even: every value 0..1 is as likely as any other."
    a = gaussian_filter1d(np.random.default_rng(seed).normal(size=shape), soft, axis=-1, mode="wrap"); r = np.empty(a.size); r[np.argsort(a, axis=None)] = np.linspace(0, 1, a.size); return r.reshape(shape)
class Spine:
    "Nearest place on a limb: side (+ left of travel), mm from its edge (- inside), index."
    def __init__(s, p, l, r): s.p, s.l, s.r, s.n, s.k = p, l, r, norm(p), cKDTree(p)
    def __call__(s, q): d, i = s.k.query(q); v = np.einsum("ij,ij->i", q - s.p[i], s.n[i]) > 0; return v, d - np.where(v, s.l[i], s.r[i]), i
from scipy.ndimage import distance_transform_edt as edt, map_coordinates
class SD:
    "mm inside (+) or outside (-) an area, anywhere on the sheet."
    def __init__(s, g, size=(594, 420), h=.5, pad=60):
        s.h, s.pad = h, pad; X, Y = np.meshgrid(np.arange(-pad, size[0] + pad, h), np.arange(-pad, size[1] + pad, h)); m = shapely.contains_xy(g, X, Y); s.a = np.where(m, edt(m) - .5, .5 - edt(~m)) * h
    def __call__(s, q): return map_coordinates(s.a, [(q[:, 1] + s.pad) / s.h, (q[:, 0] + s.pad) / s.h], order=1, mode="nearest")
def comb(P, side, w, c, p0, p1, g=2., seed=0, late=50, melt=1.5, start=0., least=12):
    """A limb given by its hard edge: P = (x, y, width) along it. Strokes follow the edge, packed against it, opening away from it and running out one by one.
    side +1: the limb lies left of travel. late: mm by which strokes may give up early."""
    e, W, _ = spine(P); m = norm(e) * side; W = W + 0; top = W.max(); v = w / 2 + start; tree = cKDTree(e); r = np.random.default_rng(seed); out = []
    while v < top:
        q = e + m * v; ok = (v < W - w / 2) & (tree.query(q)[0] > v - .25)      # where the edge turns in on itself the strokes stop at the crease
        for a, b in runs(ok, 40):
            a, b = a + int(r.random() ** 2 * late * 2), b - int(r.random() ** 2 * late * 2)
            if b - a > 2 * least: out.append(line(silk(q[a:b], melt), w, c, .02))
        v += p0 + (p1 - p0) * (v / top) ** g
    return out
