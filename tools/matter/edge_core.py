"""edge: solids -> label/depth maps -> cracks (who owns the edge, which side is solid) -> long polylines."""
import os
os.environ.setdefault("NUMBA_NUM_THREADS", "2"); os.environ.setdefault("OMP_NUM_THREADS", "2")
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from numba import njit, prange
from scipy.ndimage import gaussian_filter1d

# ---------- solids. a part = base primitive minus up to 3 cutters, each: type, 8 numbers, centre, rotation
@njit(cache=True, fastmath=True)
def poly2(x, y, V, n):
    d = 1e18; s = 1.0; j = n - 1
    for i in range(n):
        ex, ey = V[j, 0] - V[i, 0], V[j, 1] - V[i, 1]
        wx, wy = x - V[i, 0], y - V[i, 1]
        t = (wx * ex + wy * ey) / (ex * ex + ey * ey + 1e-9)
        t = min(1.0, max(0.0, t))
        bx, by = wx - ex * t, wy - ey * t
        d = min(d, bx * bx + by * by)
        c1 = y >= V[i, 1]; c2 = y < V[j, 1]; c3 = ex * wy > ey * wx
        if (c1 and c2 and c3) or ((not c1) and (not c2) and (not c3)):
            s = -s
        j = i
    return s * np.sqrt(d)

@njit(cache=True, fastmath=True)
def prim(k, a, V, x, y, z):
    # a = sizes a0..a3, round a4, twist a5, bend a6
    if a[5] != 0.0:
        c, s = np.cos(a[5] * z), np.sin(a[5] * z); x, y = c * x - s * y, s * x + c * y
    if a[6] != 0.0:   # bend about y: x runs along an arc
        R = 1.0 / a[6]
        ang = np.arctan2(x * np.sign(R), (R - z) * np.sign(R)); r = np.sqrt(x * x + (R - z) ** 2)
        x = ang * abs(R) * 1.0; z = (abs(R) - r) * np.sign(R)
    if k == 0:     # box
        qx, qy, qz = abs(x) - a[0], abs(y) - a[1], abs(z) - a[2]
        o = np.sqrt(max(qx, 0) ** 2 + max(qy, 0) ** 2 + max(qz, 0) ** 2)
        return o + min(max(qx, max(qy, qz)), 0.0) - a[4]
    if k == 1:     # ellipsoid
        k0 = np.sqrt((x / a[0]) ** 2 + (y / a[1]) ** 2 + (z / a[2]) ** 2)
        k1 = np.sqrt((x / a[0] ** 2) ** 2 + (y / a[1] ** 2) ** 2 + (z / a[2] ** 2) ** 2)
        return k0 * (k0 - 1.0) / (k1 + 1e-9) if k0 > 1e-3 else -min(a[0], min(a[1], a[2]))
    if k == 2:     # tapered cylinder along z, radii a0,a1, half height a2
        r = np.sqrt(x * x + y * y); t = min(1.0, max(-1.0, z / a[2]))
        rr = 0.5 * (a[0] + a[1]) + 0.5 * (a[1] - a[0]) * t
        sl = np.sqrt(1 + ((a[1] - a[0]) / (2 * a[2])) ** 2)
        return max((r - rr) / sl, abs(z) - a[2]) - a[4]
    if k == 3:     # torus
        q = np.sqrt(x * x + y * y) - a[0]
        return np.sqrt(q * q + z * z) - a[1]
    if k == 4:     # shell of a sphere, opened above z=a2
        r = np.sqrt(x * x + y * y + z * z)
        return max(abs(r - a[0]) - a[1], z - a[2])
    if k == 5:     # extruded polygon
        d = poly2(x, y, V, int(a[3])); w = abs(z) - a[2]
        return min(max(d, w), 0.0) + np.sqrt(max(d, 0) ** 2 + max(w, 0) ** 2) - a[4]
    return 1e9

@njit(cache=True, fastmath=True)
def sdf(K, A, C, R, V, n, x, y, z):
    d = -1e9
    for i in range(n):
        u, v, w = x - C[i, 0], y - C[i, 1], z - C[i, 2]
        r = R[i]
        e = prim(K[i], A[i], V[i], r[0, 0] * u + r[0, 1] * v + r[0, 2] * w, r[1, 0] * u + r[1, 1] * v + r[1, 2] * w,
                 r[2, 0] * u + r[2, 1] * v + r[2, 2] * w)
        d = e if i == 0 else max(d, -e)
    return d

@njit(cache=True, parallel=True, fastmath=True)
def march(K, A, C, R, V, n, W, H, px, rad, shear):
    """orthographic, looking down -z (big z = near). returns depth (-1e9 = nothing) and normal."""
    D = np.full((H, W), -1e9); N = np.zeros((H, W, 3))
    for j in prange(H):
        y = (j + .5) * px
        if abs(y - C[0, 1]) > rad: continue
        for i in range(W):
            x = (i + .5) * px
            if abs(x - C[0, 0]) > rad: continue
            z = C[0, 2] + rad
            for _ in range(110):
                h = z - C[0, 2]
                d = sdf(K, A, C, R, V, n, x + shear[0] * h, y + shear[1] * h, z)
                if d < 0.02:
                    e = 0.05; X, Y = x + shear[0] * h, y + shear[1] * h
                    nx = sdf(K, A, C, R, V, n, X + e, Y, z) - sdf(K, A, C, R, V, n, X - e, Y, z)
                    ny = sdf(K, A, C, R, V, n, X, Y + e, z) - sdf(K, A, C, R, V, n, X, Y - e, z)
                    nz = sdf(K, A, C, R, V, n, X, Y, z + e) - sdf(K, A, C, R, V, n, X, Y, z - e)
                    q = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-9
                    D[j, i] = z; N[j, i, 0] = nx / q; N[j, i, 1] = ny / q; N[j, i, 2] = nz / q
                    break
                z -= max(d * .7, .02)
                if z < C[0, 2] - rad: break
    return D, N

def rot(rng, tilt=None):
    a, b, c = rng.uniform(0, 2 * np.pi, 3)
    if tilt is not None: b = tilt
    def z(t): return np.array([[np.cos(t), -np.sin(t), 0], [np.sin(t), np.cos(t), 0], [0, 0, 1]])
    X = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    return z(a) @ X @ z(c)

class Part:
    def __init__(s, rad):
        s.K, s.A, s.C, s.R, s.V, s.rad = [], [], [], [], [], rad
    def add(s, k, a, c, R, V=None):
        s.K.append(k); s.A.append(np.r_[np.asarray(a, float), np.zeros(8 - len(a))]); s.C.append(np.asarray(c, float)); s.R.append(R)
        v = np.zeros((16, 2))
        if V is not None: v[:len(V)] = V; s.A[-1][3] = len(V)
        s.V.append(v); return s
    def maps(s, W, H, px, shear=(0, 0)):
        return march(np.array(s.K), np.array(s.A), np.array(s.C), np.array(s.R), np.array(s.V), len(s.K), W, H, px, s.rad, np.array(shear, float))

# ---------- cracks
def trace(V, Hh, join=40, look=14, minlen=6, spur=9):
    """V[j,i]: crack between pixel (j,i),(j,i+1); Hh[j,i]: between (j,i),(j+1,i). int owner (>0 draw).
    nodes are pixel corners. returns list of (pts in px, owners per edge)."""
    adj = {}
    def put(a, b, o):
        adj.setdefault(a, {})[b] = o; adj.setdefault(b, {})[a] = o
    for j, i in zip(*np.nonzero(V)): put((i + 1, j), (i + 1, j + 1), int(V[j, i]))
    for j, i in zip(*np.nonzero(Hh)): put((i, j + 1), (i + 1, j + 1), int(Hh[j, i]))
    for _ in range(3):     # prune dangling spurs shorter than `spur`
        for a in [q for q in sorted(adj) if len(adj[q]) == 1]:
            c = [a]
            while len(c) <= spur:
                n = [q for q in adj[c[-1]] if len(c) < 2 or q != c[-2]]
                if len(n) != 1: break
                c.append(n[0])
            if len(c) <= spur and len(adj[c[-1]]) > 2:
                for u, v in zip(c, c[1:]): del adj[u][v]; del adj[v][u]
    adj = {k: v for k, v in adj.items() if v}
    used = set(); chains = []
    def walk(a, b):
        c = [a, b]; used.add((a, b)); used.add((b, a))
        while len(adj[c[-1]]) == 2 and c[-1] != c[0]:
            n = [q for q in adj[c[-1]] if q != c[-2]][0]
            if (c[-1], n) in used: break
            used.add((c[-1], n)); used.add((n, c[-1])); c.append(n)
        return c
    for a in sorted(adj):
        if len(adj[a]) != 2:
            for b in sorted(adj[a]):
                if (a, b) not in used: chains.append(walk(a, b))
    for a in sorted(adj):
        for b in sorted(adj[a]):
            if (a, b) not in used: chains.append(walk(a, b))
    chains = [c for c in chains if len(c) > minlen or (len(adj[c[0]]) != 1 and len(adj[c[-1]]) != 1)]
    # join straightest pairs at junctions
    ends = {}
    for n, c in enumerate(chains):
        if c[0] == c[-1] and len(adj[c[0]]) == 2: continue
        ends.setdefault(c[0], []).append((n, 0)); ends.setdefault(c[-1], []).append((n, 1))
    link = {}
    def out(n, e):
        c = chains[n]; c = c if e == 0 else c[::-1]
        q = np.array(c[min(look, len(c) - 1)], float) - c[min(2, len(c) - 1) if len(c) > 6 else 0]
        return q / (np.hypot(*q) + 1e-9)
    for p, es in ends.items():
        cand = []
        for x in range(len(es)):
            for y in range(x + 1, len(es)):
                if es[x][0] == es[y][0]: continue
                cand.append((float(np.dot(out(*es[x]), out(*es[y]))), x, y))
        done = set()
        for c, x, y in sorted(cand):
            if c < -np.cos(np.radians(join)) and x not in done and y not in done:
                link[es[x]] = es[y]; link[es[y]] = es[x]; done |= {x, y}
    seen = set(); res = []
    def run(n, e):
        pts, own = [], []
        while True:
            seen.add(n); c = chains[n] if e == 0 else chains[n][::-1]
            pts += c if not pts else c[1:]; own += [adj[a][b] for a, b in zip(c, c[1:])]
            nx = link.get((n, 1 - e))
            if nx is None or nx[0] in seen: return pts, own
            n, e = nx
    for n in range(len(chains)):
        for e in (0, 1):
            if n not in seen and (n, e) not in link: res.append(run(n, e))
    for n in range(len(chains)):
        if n not in seen: res.append(run(n, 0))
    return [(np.array(p, float), np.array(o)) for p, o in res if len(p) > minlen]

def smooth(p, s=3.0):
    """smooth a crack chain, ends pinned, corners kept (blend back where the turn is hard)."""
    if len(p) < 8: return p[[0, -1]]
    closed = np.allclose(p[0], p[-1])
    if closed: return gaussian_filter1d(p, s, axis=0, mode="wrap")
    m = int(6 * s); a = 2 * p[0] - p[1:m + 1][::-1]; b = 2 * p[-1] - p[-m - 1:-1][::-1]
    if len(p) <= m: s2 = max(1, len(p) / 8); return np.vstack([p[:1], gaussian_filter1d(p, s2, axis=0, mode="nearest")[2:-2], p[-1:]])
    q = gaussian_filter1d(np.vstack([a, p, b]), s, axis=0)[m:-m]; q[0], q[-1] = p[0], p[-1]
    return q

def simplify(p, tol=.02):
    from shapely.geometry import LineString
    return np.array(LineString(p).simplify(tol).coords) if len(p) > 2 else p

def cracks(L, D, N, jump, crease, ghosts=()):
    """L top label (0 = paper), D its depth, N its normal. owner = nearer label at a crack; crease owner = 1000+label.
    a jump or a crease must stand out from its neighbours, so a surface turning away at its limb is not an edge."""
    def cmp(ax):
        def cut(q, k): return q[:, :-1] if (ax, k) == (1, 0) else q[:, 1:] if ax == 1 else q[:-1] if k == 0 else q[1:]
        a, b, da, db, na, nb = cut(L, 0), cut(L, 1), cut(D, 0), cut(D, 1), cut(N, 0), cut(N, 1)
        diff = a != b; o = np.where(diff, np.where(da > db, a, b), 0)
        same = (~diff) & (a > 0)
        def near(q):
            q = np.where(same, q, 0); r = np.zeros_like(q)
            for k in (1, 2):
                r = np.maximum(r, np.maximum(np.roll(q, k, ax), np.roll(q, -k, ax)))
            return r
        g = np.abs(da - db); ang = np.arccos(np.clip((na * nb).sum(-1), -1, 1))
        def lone(q):   # smaller of the two one-sided neighbours
            q = np.where(same, q, 0)
            return np.maximum(np.minimum(np.roll(q, 1, ax), np.roll(q, -1, ax)), .5 * np.maximum(np.roll(q, 1, ax), np.roll(q, -1, ax)))
        dj = same & (g > jump) & (g > 3 * lone(g)); o[dj] = a[dj]
        cr = same & ~dj & (ang > np.radians(crease)) & (ang > 2.2 * lone(ang)); o[cr] = 1000 + a[cr]
        for q in ghosts: o[(a == q) | (b == q)] = 0
        return o
    return cmp(1), cmp(0)
