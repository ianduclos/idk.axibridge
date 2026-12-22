"""xray: a camera with one slit. Column i of the sheet sees the solid as it stands at time i. Hatching is a grain inside
the solid (phase of a 3D field), so it bends with whatever the camera did. Seams are traced from integer maps."""
from xray_p3 import *
from xray_things import _solid
import edge_core as ec
@njit(cache=True)
def _slit(V, T, fn, Ro, sx, ox, oy, k, W, H, px, K):
    Z = np.full((H, W, K), -1e9, np.float32); G = np.full((H, W, K), -1, np.int32); C = np.zeros((H, W), np.int32); X = np.empty((len(V), 3))
    for i in range(W):
        R = Ro[i]
        for v in range(len(V)):
            for c in range(3): X[v, c] = k[i] * (R[c, 0] * V[v, 0] + R[c, 1] * V[v, 1] + R[c, 2] * V[v, 2])
            X[v, 1] = (X[v, 1] + oy[i]) / px
        s = sx[i] + 1.3e-4
        for t in range(len(T)):
            a, b, c = X[T[t, 0]], X[T[t, 1]], X[T[t, 2]]; lo = min(a[0], b[0], c[0]); hi = max(a[0], b[0], c[0])
            if s < lo or s > hi: continue
            den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(den) < 1e-12: continue
            y0 = max(0, int(np.ceil(min(a[1], b[1], c[1])))); y1 = min(H - 1, int(np.floor(max(a[1], b[1], c[1]))))
            for y in range(y0, y1 + 1):
                u = ((b[1] - c[1]) * (s - c[0]) + (c[0] - b[0]) * (y - c[1])) / den; v = ((c[1] - a[1]) * (s - c[0]) + (a[0] - c[0]) * (y - c[1])) / den
                if u < 0 or v < 0 or u + v > 1: continue
                z = u * a[2] + v * b[2] + (1 - u - v) * c[2]; n = C[y, i]
                if n >= K: continue
                q = n
                while q > 0 and Z[y, i, q - 1] < z: Z[y, i, q] = Z[y, i, q - 1]; G[y, i, q] = G[y, i, q - 1]; q -= 1
                Z[y, i, q] = z; G[y, i, q] = t; C[y, i] = n + 1
    return Z, G, C
def group(parts):
    """[(solid, R, k, c)] -> one mesh, faces numbered across parts"""
    v, t, f, l, own, nv, nl = [], [], [], [], [], 0, 1
    for i, (s, R, k, c) in enumerate(parts):
        R = np.asarray(R); v.append(s.v @ R.T * k + c); t.append(s.t + nv); f.append(s.fn @ R.T); q = s.lab[s.t[:, 0]]; l.append(q + nl); own.append(np.full(len(q), i)); nv += len(s.v); nl += s.lab.max() + 1
    return dict(v=np.vstack(v), t=np.vstack(t).astype(np.int64), fn=np.vstack(f), lab=np.concatenate(l), own=np.concatenate(own))
class Slit:
    def __init__(s, g, size, Ro, sx, oy, k=None, px=.3, K=20):
        s.size, s.px = size, px; s.W, s.H = int(size[0] / px), int(size[1] / px); u = np.linspace(0, 1, s.W); k = np.ones(s.W) if k is None else k(u)
        Rs = np.stack([Ro(a) for a in u]); sx = sx(u); oy = np.broadcast_to(np.asarray(oy(u), float), s.W).copy()
        s.Z, s.G, s.C = _slit(g["v"], g["t"], g["fn"], Rs, sx, sx * 0, oy, k, s.W, s.H, px, K); s.g = g; s.Rs, s.sx, s.oy, s.k = Rs, sx, oy, k
    def lab(s, n): return np.where(s.G[..., n] >= 0, s.g["lab"][s.G[..., n]], 0)
    def own(s, n): return np.where(s.G[..., n] >= 0, s.g["own"][s.G[..., n]] + 1, 0)
    def point(s, n):   # where in the solid's own space layer n was hit
        y, x = np.mgrid[:s.H, :s.W]; P = np.stack([np.broadcast_to(s.sx, (s.H, s.W)), y * s.px - s.oy, s.Z[..., n]], -1) / s.k[None, :, None]; return np.einsum("yxi,xij->yxj", P, s.Rs)
def seams(M, px, s=2.5, minmm=1.5, minlen=6, pad=True):
    V = np.where(M[:, 1:] != M[:, :-1], 1, 0); Hh = np.where(M[1:] != M[:-1], 1, 0); return [simplify(ec.smooth(p, s) * px) for p, o in ec.trace(V, Hh, minlen=minlen) if len(p) * px > minmm]
from edge_core import simplify
def despeck(M, k=5):
    from scipy.ndimage import median_filter
    return median_filter(M, k)
def grain(ph, code, px, w=.22, minarea=15, c=INK, minn=5, skip=()):
    """contours of the phase at whole numbers, region by region"""
    from scipy.ndimage import find_objects
    o = []
    for cd in np.unique(code):
        if cd == 0 or cd in skip: continue
        m = code == cd
        if m.sum() * px * px < minarea: continue
        b = find_objects(m.astype(int))[0]; f = np.where(m[b], ph[b], np.nan); lo, hi = np.nanmin(f), np.nanmax(f); off = np.array([b[1].start, b[0].start])
        if hi - lo > 400 or min(f.shape) < 2: continue   # a one-pixel sliver has no contours
        for lv in np.arange(np.ceil(lo), hi): o += st([(q[:, ::-1] + off) * px for q in find_contours(f, lv + 1e-4) if len(q) > minn], w, c)
    return o
def turn(axis, a):
    x, y, z = np.asarray(axis, float) / np.linalg.norm(axis); c, s = np.cos(a), np.sin(a); C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s], [y * x * C + z * s, c + y * y * C, y * z * C - x * s], [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])
def shot(r, names, size=(300, 218), turns=1.6, travel=.4, spread=(14, 30), k=(40, 62), wob=.0, tilt=.25, uneven=.0, g=None):
    parts = [(solid(n, int(r.integers(40)) if n == "nothing" else 0), rrot(r), r.uniform(*k), r.normal(size=3) * [spread[0], spread[1], spread[0]]) for n in names]
    ax = np.array([r.normal() * tilt, 1, r.normal() * tilt]); ph = r.uniform(0, 6.28); w1, w2 = r.uniform(0, 6.28, 2)
    tm = lambda u: u + uneven * np.sin(2 * np.pi * u * 1.5 + w1) / 6
    return Slit(group(parts), size, lambda u: turn(ax, ph + tm(u) * turns * 2 * np.pi), lambda u: (u - .5) * size[0] * travel, lambda u: size[1] / 2 + wob * size[1] * np.sin(2 * np.pi * u * 1.2 + w2))
def ink1(h, w=(.4, .22), deep=True, s=2.5):
    L = despeck(h.lab(0)); o = st(seams(L, h.px, s), w[0])
    if deep:
        C = despeck(h.C // 2); m = np.zeros(L.shape, bool); d = np.zeros_like(m); d[:, 1:] |= L[:, 1:] != L[:, :-1]; d[1:] |= L[1:] != L[:-1]
        from scipy.ndimage import binary_dilation
        free = ~binary_dilation(d, iterations=3)
        for p in seams(C, h.px, s): o += st(clip(p, free, h.px, .3, 1.2), w[1])
    return o
def d01(r): h = shot(r, ["scissor"], turns=1.0, travel=.9, k=(95, 96), spread=(0, 0)); return h.size, ink1(h)
def d02(r): h = shot(r, ["wrench", "nothing"], turns=2.2, travel=.1, k=(80, 90), spread=(12, 14)); return h.size, ink1(h)
def d03(r): h = shot(r, ["handle", "vertebra", "nothing"], turns=.8, travel=.6, k=(60, 80), spread=(12, 24), uneven=1.4); return h.size, ink1(h)
def d04(r):
    h = shot(r, ["carton", "gear", "bottle"], turns=1.3, travel=.35, k=(55, 80), spread=(12, 34)); L = despeck(h.lab(0)); P = h.point(0); ow = h.own(0); o = ink1(h, deep=False); ph = np.zeros(L.shape)
    for i in range(1, 4): n = r.normal(size=3); n /= np.linalg.norm(n); ph = np.where(ow == i, P @ n / [1.6, 2.4, 1.2][i - 1], ph)
    return h.size, o + grain(ph, L, h.px)
def d05(r):   # all three depths carry grain, spacing by depth
    h = shot(r, ["nothing", "elbow", "nothing"], turns=1.1, travel=.5, k=(65, 85), spread=(14, 30), uneven=1.); o = ink1(h, deep=False)
    for d in range(3):
        n = r.normal(size=3); n /= np.linalg.norm(n); L = despeck(h.lab(d)); o += grain(h.point(d) @ n / [5, 2.6, 1.5][d], np.where(L % 2 == d % 2, L, 0), h.px, .2)
    return h.size, o
def d06(r):   # axis lies along the sheet: things become screws
    h = shot(r, ["wrench", "carton"], turns=3, travel=.8, k=(75, 90), spread=(10, 20)); g = h.g; ax = np.array([1, .1, .1]); h = Slit(g, (300, 218), lambda u: turn(ax, u * 14 + 1.5 * np.sin(u * 9)), lambda u: (u - .5) * 200, lambda u: 109); return h.size, ink1(h)
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); sd = int(nm.split("-")[1]) if "-" in nm else int(nm[1:3])
        try: sz, o = globals()[nm.split("-")[0]](np.random.default_rng(sd)); save("xray", nm, crop(o, sz), sz, sd, {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
