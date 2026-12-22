"""fitting: shared tools. A drawer of things (r4_fitting_things.py), rigid flat bodies that push each other and report
the load at every contact, and drawing helpers that clip by silhouette."""
import os; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
import math, pickle, sys
from pathlib import Path
import numpy as np, shapely
from numba import njit
from scipy.ndimage import distance_transform_edt, gaussian_filter
from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import unary_union
sys.path.insert(0, str(Path(__file__).parent))
from ink import save, draw
W = Path(__file__).resolve().parents[2] / ".local/matter/out/r4-fitting/work"
T = "r4-fitting"
def things(kind=None):
    t = pickle.load(open(W / "things.pkl", "rb")); return [x for x in t if kind is None or x["kind"] in kind.split("|")]
def rings(g): return [np.array(r.coords) for q in polys(g) for r in [q.exterior, *q.interiors]]
def polys(g): return [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and not q.is_empty]
def lines(g):
    if g.is_empty: return []
    if g.geom_type in ("LineString", "LinearRing"): return [np.array(g.coords)]
    if g.geom_type == "Polygon": return rings(g)
    return [l for q in getattr(g, "geoms", []) for l in lines(q)]
def rot(a): c, s = math.cos(a), math.sin(a); return np.array([[c, -s], [s, c]])
def put(g, x, y, a, k=1., flip=1):
    c, s = math.cos(a), math.sin(a); return affinity.affine_transform(g, [c * k * flip, -s * k, s * k * flip, c * k, x, y])
def putp(p, x, y, a, k=1., flip=1): return (np.asarray(p) * [flip, 1]) @ rot(a).T * k + [x, y]
def clip(p, g, inside=True):
    p = np.asarray(p, float)
    if len(p) < 2: return []
    l = LineString(p); return [q for q in lines(l.intersection(g) if inside else l.difference(g)) if len(q) > 1]
def hatch(g, ang, gap, off=0.):
    """parallel lines through g, all belonging to one ruling of the plane"""
    if g.is_empty: return []
    d, n = np.array([math.cos(ang), math.sin(ang)]), np.array([-math.sin(ang), math.cos(ang)]); x0, y0, x1, y1 = g.bounds; C = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]); a, b = (C @ n).min(), (C @ n).max(); u, v = (C @ d).min() - 1, (C @ d).max() + 1; o = []
    for i, k in enumerate(range(math.ceil((a - off) / gap), math.floor((b - off) / gap) + 1)):
        z = off + k * gap; q = clip(np.array([d * u + n * z, d * v + n * z]), g); o += q if i % 2 else [w[::-1] for w in q]
    return o

class Bodies:
    """flat rigid things. x (n,3): place and turn. sheet=(w,h) is the box they are in."""
    def __init__(s, gs, step=2.2, res=1.):
        s.g = gs; P, F, s.off, s.shape, s.org, s.po = [], [], [], [], [], [0]; o = 0; m, I, s.rad = [], [], []
        for g in gs:
            q = np.vstack([np.array([r.interpolate(t).coords[0] for t in np.arange(0, r.length, step)]) for z in polys(g) for r in [z.exterior, *z.interiors]]); P.append(q); s.po.append(s.po[-1] + len(q))
            x0, y0, x1, y1 = g.bounds; x0 -= 4; y0 -= 4; nx, ny = int((x1 + 4 - x0) / res) + 2, int((y1 + 4 - y0) / res) + 2
            X, Y = np.meshgrid(x0 + np.arange(nx) * res, y0 + np.arange(ny) * res); M = shapely.contains_xy(g, X, Y); f = np.where(M, -distance_transform_edt(M) + .5, distance_transform_edt(~M) - .5) * res
            F.append(gaussian_filter(f, .6).ravel()); s.off.append(o); o += nx * ny; s.shape.append((ny, nx)); s.org.append((x0, y0)); m.append(g.area); I.append((((X ** 2 + Y ** 2) * M).sum()) * res * res); s.rad.append(np.linalg.norm(q, axis=1).max())
        s.P, s.F = np.vstack(P), np.concatenate(F).astype(np.float64); s.off, s.shape, s.org, s.po, s.rad = map(np.array, (s.off, s.shape, s.org, s.po, s.rad)); s.org = s.org.astype(float); s.m, s.I = np.array(m), np.array(I); s.im, s.iI = 1 / s.m, 1 / s.I; s.res = res; n = len(gs); s.x = np.zeros((n, 3)); s.v = np.zeros((n, 3)); s.log = np.zeros((0, 6))
    def run(s, n, box, g=(0., 0.), mu=.3, damp=.9, it=12, log=False, vmax=1.5):
        L = np.zeros((60000 if log else 1, 6)); k = _run(s.x, s.v, s.P, s.po, s.F, s.off, s.shape, s.org, s.rad, s.im, s.iI, s.res, n, np.array(box, float), np.array(g, float), mu, damp, it, L, log, vmax); s.log = L[:k]; return s
    def geo(s, i): return put(s.g[i], *s.x[i])
@njit(cache=True)
def _sdf(F, o, ny, nx, x0, y0, res, x, y):
    u, v = (x - x0) / res, (y - y0) / res
    if u < 0 or v < 0 or u >= nx - 1 or v >= ny - 1: return 9., 0., 0.
    i, j = int(u), int(v); a, b = u - i, v - j; k = o + j * nx + i; f00, f10, f01, f11 = F[k], F[k + 1], F[k + nx], F[k + nx + 1]
    return (f00 * (1 - a) + f10 * a) * (1 - b) + (f01 * (1 - a) + f11 * a) * b, ((f10 - f00) * (1 - b) + (f11 - f01) * b) / res, ((f01 - f00) * (1 - a) + (f11 - f10) * a) / res
@njit(cache=True)
def _run(x, v, P, po, F, off, shp, org, rad, im, iI, res, n, B, g, mu, damp, it, L, log, vmax):
    """position based: move, then push apart; what the pushing amounts to is the load. B = x0,y0,x1,y1"""
    N = len(x); nl = 0
    for t in range(n):
        x0 = x.copy()
        for i in range(N):
            if im[i] == 0: continue
            v[i, 0] += g[0]; v[i, 1] += g[1]; s = np.hypot(v[i, 0], v[i, 1])
            if s > vmax: v[i, 0] *= vmax / s; v[i, 1] *= vmax / s
            v[i, 2] = min(max(v[i, 2], -.05), .05); x[i] += v[i]
        for q in range(it):
            last = log and t == n - 1
            for i in range(N):
                c, s = np.cos(x[i, 2]), np.sin(x[i, 2])
                for w in range(4):      # walls
                    for k in range(po[i], po[i + 1]):
                        rx, ry = c * P[k, 0] - s * P[k, 1], s * P[k, 0] + c * P[k, 1]; a, b = x[i, 0] + rx, x[i, 1] + ry; nx, ny, d = 0., 0., 0.
                        if w == 0: nx, d = 1., a - B[0]
                        elif w == 1: nx, d = -1., B[2] - a
                        elif w == 2: ny, d = 1., b - B[1]
                        else: ny, d = -1., B[3] - b
                        if d < 0:
                            rn = rx * ny - ry * nx; ww = im[i] + rn * rn * iI[i]
                            if ww == 0: continue
                            l = -d / ww * .5; x[i, 0] += nx * l * im[i]; x[i, 1] += ny * l * im[i]; x[i, 2] += rn * l * iI[i]
                            tx, ty = -ny, nx; dt = (x[i, 0] - x0[i, 0]) * tx + (x[i, 1] - x0[i, 1]) * ty + (x[i, 2] - x0[i, 2]) * (rx * ty - ry * tx); rt = rx * ty - ry * tx; wt = im[i] + rt * rt * iI[i]; lt = min(max(-dt / wt * .5, -mu * l), mu * l); x[i, 0] += tx * lt * im[i]; x[i, 1] += ty * lt * im[i]; x[i, 2] += rt * lt * iI[i]
                            if last and nl < len(L): L[nl, 0] = i; L[nl, 1] = -1 - w; L[nl, 2] = a; L[nl, 3] = b; L[nl, 4] = l; L[nl, 5] = q; nl += 1
                for j in range(N):
                    if j == i or (im[i] == 0 and im[j] == 0) or np.hypot(x[i, 0] - x[j, 0], x[i, 1] - x[j, 1]) > rad[i] + rad[j] + 2: continue
                    cj, sj = np.cos(x[j, 2]), np.sin(x[j, 2])
                    for k in range(po[i], po[i + 1]):
                        c, s = np.cos(x[i, 2]), np.sin(x[i, 2]); rx, ry = c * P[k, 0] - s * P[k, 1], s * P[k, 0] + c * P[k, 1]; a, b = x[i, 0] + rx, x[i, 1] + ry; ux, uy = a - x[j, 0], b - x[j, 1]
                        if ux * ux + uy * uy > (rad[j] + 1) ** 2: continue
                        d, gx, gy = _sdf(F, off[j], shp[j, 0], shp[j, 1], org[j, 0], org[j, 1], res, cj * ux + sj * uy, -sj * ux + cj * uy)
                        if d >= 0: continue
                        h = np.hypot(gx, gy)
                        if h < 1e-6: continue
                        nx, ny = (cj * gx - sj * gy) / h, (sj * gx + cj * gy) / h; r1 = rx * ny - ry * nx; r2 = ux * ny - uy * nx; ww = im[i] + im[j] + r1 * r1 * iI[i] + r2 * r2 * iI[j]; l = min(-d, 2.) / ww * .5
                        x[i, 0] += nx * l * im[i]; x[i, 1] += ny * l * im[i]; x[i, 2] += r1 * l * iI[i]; x[j, 0] -= nx * l * im[j]; x[j, 1] -= ny * l * im[j]; x[j, 2] -= r2 * l * iI[j]; cj, sj = np.cos(x[j, 2]), np.sin(x[j, 2])
                        tx, ty = -ny, nx; t1 = rx * ty - ry * tx; t2 = ux * ty - uy * tx; dt = (x[i, 0] - x0[i, 0] - x[j, 0] + x0[j, 0]) * tx + (x[i, 1] - x0[i, 1] - x[j, 1] + x0[j, 1]) * ty + (x[i, 2] - x0[i, 2]) * t1 - (x[j, 2] - x0[j, 2]) * t2; wt = im[i] + im[j] + t1 * t1 * iI[i] + t2 * t2 * iI[j]; lt = min(max(-dt / wt * .5, -mu * l), mu * l)
                        x[i, 0] += tx * lt * im[i]; x[i, 1] += ty * lt * im[i]; x[i, 2] += t1 * lt * iI[i]; x[j, 0] -= tx * lt * im[j]; x[j, 1] -= ty * lt * im[j]; x[j, 2] -= t2 * lt * iI[j]
                        if last and nl < len(L): L[nl, 0] = i; L[nl, 1] = j; L[nl, 2] = a; L[nl, 3] = b; L[nl, 4] = l; L[nl, 5] = q; nl += 1
        v[:] = (x - x0) * damp
    return nl
def drawn(t, x, y, a, k=1., flip=1, w=1.):
    """a thing as it was seen: its inner drawing, or its bare outline if it has none"""
    if not t["in"]: return [dict(p=putp(r, x, y, a, k, flip), w=.4 * w) for r in rings(t["poly"])]
    return [dict(p=putp(p, x, y, a, k, flip), w=v * w) for p, v in t["in"]]

# ---------------------------------------------------------------- second solver
# The first one (_run) lets two things that got inside each other spin for ever and lets a locked page drift. This one goes downhill on
# one energy, half the squared depth of every edge point inside a neighbour or a wall, so a page at rest stays at rest. Load = depth.
class Soft(Bodies):
    def __init__(s, gs, step=2.2, res=1., whisker=.9):
        core = []
        for g in gs:      # whiskers thinner than about 2 mm push nobody
            q = g.buffer(-whisker).buffer(whisker); q = max(polys(q), key=lambda z: z.area) if polys(q) else g; core.append(q if q.area > .3 * g.area else g)
        super().__init__(core, step, res); s.core, s.g = core, gs; s.k = np.ones(len(gs)); s.on = np.ones(len(gs), bool); s.free = np.ones(len(gs), bool)
    def relax(s, n, box, tol=1e-4, g=(0., 0.)):
        s.ld = np.zeros(len(s.g)); C = np.zeros((40000, 7)); k, mv, used = _relax(s.x, s.P, s.po, s.F, s.off, s.shape, s.org, s.rad, s.res, s.k, s.on, s.free, n, np.array(box, float), tol, s.ld, C, np.array(g, float), s.m / s.m.mean()); s.log = C[:k]; s.moved, s.used = mv, used; return s
    def overlap(s):
        i = np.flatnonzero(s.on); G = [put(s.core[j], *s.x[j]) for j in i]; return sum(q.area for q in G) - unary_union(G).area
@njit(cache=True)
def _relax(x, P, po, F, off, shp, org, rad, res, ks, on, free, n, B, tol, ld, C, g, m):
    N = len(x); f = np.zeros((N, 3)); K = np.zeros((N, 2)); mv = 0.; nc = 0; t = 0
    for t in range(n):
        f[:] = 0; K[:] = 0; ld[:] = 0; nc = 0
        for i in range(N):
            if not on[i]: continue
            f[i, 0] += g[0] * m[i]; f[i, 1] += g[1] * m[i]; c, s = np.cos(x[i, 2]) * ks[i], np.sin(x[i, 2]) * ks[i]
            for k in range(po[i], po[i + 1]):
                rx, ry = c * P[k, 0] - s * P[k, 1], s * P[k, 0] + c * P[k, 1]; a, b = x[i, 0] + rx, x[i, 1] + ry
                for w in range(4):
                    if w == 0: nx, ny, d = 1., 0., B[0] - a
                    elif w == 1: nx, ny, d = -1., 0., a - B[2]
                    elif w == 2: nx, ny, d = 0., 1., B[1] - b
                    else: nx, ny, d = 0., -1., b - B[3]
                    if d <= 0: continue
                    r1 = rx * ny - ry * nx; f[i, 0] += nx * d; f[i, 1] += ny * d; f[i, 2] += r1 * d; K[i, 0] += 1; K[i, 1] += rx * rx + ry * ry; ld[i] += d
                    if nc < len(C): C[nc, 0] = i; C[nc, 1] = -1 - w; C[nc, 2] = a; C[nc, 3] = b; C[nc, 4] = d; C[nc, 5] = nx; C[nc, 6] = ny; nc += 1
                for j in range(N):
                    if j == i or not on[j]: continue
                    ux, uy = a - x[j, 0], b - x[j, 1]
                    if ux * ux + uy * uy > (rad[j] * ks[j] + 1) ** 2: continue
                    cj, sj = np.cos(x[j, 2]), np.sin(x[j, 2]); d, gx, gy = _sdf(F, off[j], shp[j, 0], shp[j, 1], org[j, 0], org[j, 1], res, (cj * ux + sj * uy) / ks[j], (-sj * ux + cj * uy) / ks[j]); d *= ks[j]
                    if d >= 0: continue
                    d = -d; nx, ny = cj * gx - sj * gy, sj * gx + cj * gy; r1 = rx * ny - ry * nx; r2 = ux * ny - uy * nx
                    f[i, 0] += nx * d; f[i, 1] += ny * d; f[i, 2] += r1 * d; f[j, 0] -= nx * d; f[j, 1] -= ny * d; f[j, 2] -= r2 * d
                    K[i, 0] += 1; K[i, 1] += rx * rx + ry * ry; K[j, 0] += 1; K[j, 1] += ux * ux + uy * uy; ld[i] += d; ld[j] += d
                    if nc < len(C): C[nc, 0] = i; C[nc, 1] = j; C[nc, 2] = a; C[nc, 3] = b; C[nc, 4] = d; C[nc, 5] = nx; C[nc, 6] = ny; nc += 1
        mv = 0.
        for i in range(N):
            if not on[i] or not free[i]: continue
            q = max(K[i, 0], 1.); u, v, w = .45 * f[i, 0] / q, .45 * f[i, 1] / q, .45 * f[i, 2] / max(K[i, 1], rad[i] ** 2); h = np.hypot(u, v)
            if h > .8: u *= .8 / h; v *= .8 / h
            w = min(max(w, -.02), .02); x[i, 0] += u; x[i, 1] += v; x[i, 2] += w; mv = max(mv, abs(u) + abs(v) + abs(w) * rad[i])
        if mv < tol: break
    return nc, mv, t

class Rub(Soft):
    """Soft, plus friction: between things (mu) and with the table they lie on (grip, a share of their own weight; one number per thing)."""
    mu, grip = .5, 0.
    def relax(s, n, box, tol=1e-4, g=(0., 0.)):
        N = len(s.g); s.ld = np.zeros(N); C = np.zeros((60000, 7)); gr = np.broadcast_to(np.asarray(s.grip, float), N).copy()
        k, mv, used = _relaxf(s.x, s.x.copy(), s.P, s.po, s.F, s.off, s.shape, s.org, s.rad, s.res, s.k, s.on, s.free, n, np.array(box, float), tol, s.ld, C, np.array(g, float), s.w if hasattr(s, "w") else s.m / s.m.mean(), s.mu, gr); s.log = C[:k]; s.moved, s.used = mv, used; return s
@njit(cache=True)
def _relaxf(x, xr, P, po, F, off, shp, org, rad, res, ks, on, free, n, B, tol, ld, C, g, m, mu, gr):
    N = len(x); f = np.zeros((N, 3)); K = np.zeros((N, 2)); mv = 0.; nc = 0; t = 0; nb = np.zeros((N, N), np.int32); nn = np.zeros(N, np.int32)
    for t in range(n):
        f[:] = 0; K[:] = 0; ld[:] = 0; nc = 0
        if t % 20 == 0:
            for i in range(N):
                nn[i] = 0
                for j in range(N):
                    if i != j and on[i] and on[j] and np.hypot(x[i, 0] - x[j, 0], x[i, 1] - x[j, 1]) < rad[i] * ks[i] + rad[j] * ks[j] + 6: nb[i, nn[i]] = j; nn[i] += 1
        for i in range(N):
            if not on[i]: continue
            f[i, 0] += g[0] * m[i]; f[i, 1] += g[1] * m[i]; c, s = np.cos(x[i, 2]) * ks[i], np.sin(x[i, 2]) * ks[i]; cr, sr = np.cos(xr[i, 2]) * ks[i], np.sin(xr[i, 2]) * ks[i]
            for k in range(po[i], po[i + 1]):
                rx, ry = c * P[k, 0] - s * P[k, 1], s * P[k, 0] + c * P[k, 1]; a, b = x[i, 0] + rx, x[i, 1] + ry; da, db = a - xr[i, 0] - cr * P[k, 0] + sr * P[k, 1], b - xr[i, 1] - sr * P[k, 0] - cr * P[k, 1]
                for w in range(4):
                    if w == 0: nx, ny, d = 1., 0., B[0] - a
                    elif w == 1: nx, ny, d = -1., 0., a - B[2]
                    elif w == 2: nx, ny, d = 0., 1., B[1] - b
                    else: nx, ny, d = 0., -1., b - B[3]
                    if d <= 0: continue
                    q = min(max(-(-ny * da + nx * db), -mu * d), mu * d); fx, fy = nx * d - ny * q, ny * d + nx * q
                    f[i, 0] += fx; f[i, 1] += fy; f[i, 2] += rx * fy - ry * fx; K[i, 0] += 1; K[i, 1] += rx * rx + ry * ry; ld[i] += d
                    if nc < len(C): C[nc, 0] = i; C[nc, 1] = -1 - w; C[nc, 2] = a; C[nc, 3] = b; C[nc, 4] = d; C[nc, 5] = nx; C[nc, 6] = ny; nc += 1
                for jj in range(nn[i]):
                    j = nb[i, jj]; ux, uy = a - x[j, 0], b - x[j, 1]
                    if ux * ux + uy * uy > (rad[j] * ks[j] + 1) ** 2: continue
                    cj, sj = np.cos(x[j, 2]), np.sin(x[j, 2]); lx, ly = cj * ux + sj * uy, -sj * ux + cj * uy; d, gx, gy = _sdf(F, off[j], shp[j, 0], shp[j, 1], org[j, 0], org[j, 1], res, lx / ks[j], ly / ks[j]); d *= ks[j]
                    if d >= 0: continue
                    d = -d; nx, ny = cj * gx - sj * gy, sj * gx + cj * gy; cq, sq = np.cos(xr[j, 2]), np.sin(xr[j, 2]); ea, eb = a - xr[j, 0] - cq * lx + sq * ly, b - xr[j, 1] - sq * lx - cq * ly
                    q = min(max(-(-ny * (da - ea) + nx * (db - eb)), -mu * d), mu * d); fx, fy = nx * d - ny * q, ny * d + nx * q
                    f[i, 0] += fx; f[i, 1] += fy; f[i, 2] += rx * fy - ry * fx; f[j, 0] -= fx; f[j, 1] -= fy; f[j, 2] -= ux * fy - uy * fx
                    K[i, 0] += 1; K[i, 1] += rx * rx + ry * ry; K[j, 0] += 1; K[j, 1] += ux * ux + uy * uy; ld[i] += d; ld[j] += d
                    if nc < len(C): C[nc, 0] = i; C[nc, 1] = j; C[nc, 2] = a; C[nc, 3] = b; C[nc, 4] = d; C[nc, 5] = nx; C[nc, 6] = ny; nc += 1
        mv = 0.
        for i in range(N):
            if not on[i] or not free[i]: continue
            if gr[i] > 0:      # the table holds it until it is pushed harder than its grip
                h = np.hypot(f[i, 0], f[i, 1]); z = gr[i] * m[i]; e = max(h - z, 0.) / max(h, 1e-12); f[i, 0] *= e; f[i, 1] *= e; z *= .5 * rad[i]; f[i, 2] = np.sign(f[i, 2]) * max(abs(f[i, 2]) - z, 0.)
            q = max(K[i, 0], 1.); u, v, w = .4 * f[i, 0] / q, .4 * f[i, 1] / q, .4 * f[i, 2] / max(K[i, 1], rad[i] ** 2); h = np.hypot(u, v)
            if h > .8: u *= .8 / h; v *= .8 / h
            w = min(max(w, -.02), .02); x[i, 0] += u; x[i, 1] += v; x[i, 2] += w; mv = max(mv, abs(u) + abs(v) + abs(w) * rad[i])
        if mv < tol: break
    return nc, mv, t
