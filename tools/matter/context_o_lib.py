"""context, Opus: bringing older materials in as lines, and ways for two of them to be in one place."""
import sys, importlib, json, pickle, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter1d as gf, gaussian_filter, distance_transform_edt as edt, map_coordinates
import ink
A = np.array; rg = np.random.default_rng
OUT = ink.ROOT / "context"; CACHE = OUT / "cache-o"

def mat(gen, seed, **p):
    """strokes (list of arrays) and size of an older generator's drawing; cached."""
    k = CACHE / (hashlib.md5(repr((gen, seed, sorted(p.items()))).encode()).hexdigest() + ".pkl")
    if k.exists(): return pickle.loads(k.read_bytes())
    s, size = importlib.import_module(gen).generate(seed, **p)
    s = [np.asarray(d["p"] if isinstance(d, dict) else d, float) for d in s]; s = [q for q in s if len(q) > 1]
    CACHE.mkdir(parents=True, exist_ok=True); k.write_bytes(pickle.dumps((s, size))); return s, size

def old(thread, name):
    d = json.loads((ink.ROOT / thread / "all" / f"{name}.json").read_text())
    return [A(q["p"], float) for q in d["strokes"] if len(q["p"]) > 1], tuple(d["size"])

def fit(S, box, stretch=False):
    P = np.vstack(S); lo, hi = P.min(0), P.max(0); w = A([box[2] - box[0], box[3] - box[1]]); k = w / (hi - lo)
    if not stretch: k = np.full(2, k.min())
    c = A([box[0] + box[2], box[1] + box[3]]) / 2; return [(p - (lo + hi) / 2) * k + c for p in S]

def turn(S, a, c=None):
    P = np.vstack(S); c = (P.min(0) + P.max(0)) / 2 if c is None else A(c); R = A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); return [(p - c) @ R + c for p in S]

def arc(p): return np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
def length(S): return sum(arc(p)[-1] for p in S)
def res(p, d):
    p = np.asarray(p, float); s = arc(p) + np.arange(len(p)) * 1e-9
    if s[-1] < d: return p[[0, -1]]
    u = np.linspace(0, s[-1], int(s[-1] / d) + 2); return np.c_[np.interp(u, s, p[:, 0]), np.interp(u, s, p[:, 1])]
def rall(S, d): return [res(p, d) for p in S if arc(p)[-1] > d]
def split(p, on, least=2):
    c = np.flatnonzero(np.diff(on.astype(int))) + 1; return [q for q, a in zip(np.split(p, c), np.split(on, c)) if a[0] and len(q) >= least]
def crop(S, W, H, m=5): return [q for p in S for q in split(p, (p[:, 0] > m) & (p[:, 0] < W - m) & (p[:, 1] > m) & (p[:, 1] < H - m))]
def frame(p, sig):
    t = np.gradient(gf(p, sig, axis=0, mode="nearest"), axis=0); t /= np.hypot(*t.T)[:, None] + 1e-9; return t, np.c_[-t[:, 1], t[:, 0]]

def raster(S, W, H, step=.25):
    """Boolean grid of where ink is."""
    g = np.zeros((int(H / step) + 2, int(W / step) + 2), bool)
    for p in S:
        q = np.rint(res(p, step * .6) / step).astype(int); k = (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < g.shape[1]) & (q[:, 1] < g.shape[0]); g[q[k, 1], q[k, 0]] = True
    return g
def look(g, p, step, order=1): return map_coordinates(g.astype(float), [p[:, 1] / step, p[:, 0] / step], order=order, mode="nearest")

@njit(cache=True)
def _cross(P, own, idx, head, cells, nx, ny, c, cap):
    out = np.empty((cap, 4)); n = 0; N = len(P) - 1
    for a in range(N):
        if own[a] != own[a + 1]: continue
        x0, x1 = min(P[a, 0], P[a + 1, 0]), max(P[a, 0], P[a + 1, 0]); y0, y1 = min(P[a, 1], P[a + 1, 1]), max(P[a, 1], P[a + 1, 1])
        for gy in range(max(0, int(y0 / c) - 1), min(ny - 1, int(y1 / c) + 1) + 1):
            for gx in range(max(0, int(x0 / c) - 1), min(nx - 1, int(x1 / c) + 1) + 1):
                b = head[gy * nx + gx]
                while b >= 0:
                    if b > a + 1:
                        r = P[a + 1] - P[a]; s = P[b + 1] - P[b]; d = r[0] * s[1] - r[1] * s[0]
                        if abs(d) > 1e-12:
                            q = P[b] - P[a]; t = (q[0] * s[1] - q[1] * s[0]) / d; u = (q[0] * r[1] - q[1] * r[0]) / d
                            if 0 <= t < 1 and 0 <= u < 1 and n < cap: out[n, 0] = a; out[n, 1] = t; out[n, 2] = b; out[n, 3] = u; n += 1
                    b = cells[b]
    return out[:n]

def crossings(S, W, H, cap=2000000):
    """S resampled finely (segment < 1 mm). Rows: stroke i, position in i, stroke j, position in j (positions in points)."""
    P = np.vstack(S); own = np.repeat(np.arange(len(S)), [len(p) for p in S]); st = np.r_[0, np.cumsum([len(p) for p in S])]; c = 1.; lo = P.min(0) - 2; Q = P - lo
    nx, ny = (Q.max(0) / c).astype(int) + 3; head = np.full(nx * ny, -1); cells = np.full(len(P), -1); mid = np.r_[(Q[1:] + Q[:-1]) / 2, Q[-1:]]
    for a in range(len(P) - 1):
        if own[a] == own[a + 1]: k = int(mid[a, 1] / c) * nx + int(mid[a, 0] / c); cells[a] = head[k]; head[k] = a
    o = _cross(Q, own, own, head, cells, nx, ny, c, cap); a, b = o[:, 0].astype(int), o[:, 2].astype(int); i, j = own[a], own[b]
    return i, a - st[i] + o[:, 1], j, b - st[j] + o[:, 3]

def gait(donor, sig):
    """A stroke as (distance along its own drift, residual along, residual across)."""
    b = gf(donor, sig, axis=0, mode="nearest"); t, n = frame(b, 2); r = donor - b; return arc(b), (r * t).sum(1), (r * n).sum(1)
def dress(body, g, k=1., start=0., sig=6, step=.15):
    """body walked with the gait g."""
    s, a, c = g; b = res(body, step); u = arc(b); L = s[-1]; T, N = frame(b, sig); v = (start + u / k) % (2 * L); v = np.where(v > L, 2 * L - v, v)
    # sample the donor by its own index, so loops survive
    m = max(8, int(len(s) * u[-1] / (L * k))); i = np.linspace(start / L * len(s), start / L * len(s) + m, m); n = len(s); f = i % (2 * n - 2); f = np.where(f > n - 1, 2 * n - 2 - f, f)
    ii = np.floor(i / (n - 1)); d = np.interp(f, np.arange(n), s); D = ii * L + np.where(ii % 2 == 0, d, L - d); D = (D - D[0]) * k; ok = D <= u[-1]; D = D[ok]; f = f[ok]; sg = np.where(ii[ok] % 2 == 0, 1, -1)
    at = lambda z: np.interp(D, u, z); aa = np.interp(f, np.arange(n), a) * k * sg; cc = np.interp(f, np.arange(n), c) * k
    return np.c_[at(b[:, 0]) + aa * at(T[:, 0]) + cc * at(N[:, 0]), at(b[:, 1]) + aa * at(T[:, 1]) + cc * at(N[:, 1])]

def go(name, S, size=(300, 218), seed=None, pen=.3, **par):
    S = [d if isinstance(d, dict) else dict(p=d) for d in S]; S = [d for d in S if len(d["p"]) > 1]
    try: ink.save("context", name, S, size=size, seed=seed, params=par, pen=pen); print(name, len(S), "lines", round(length([d["p"] for d in S]) / 1000, 1), "m", flush=True)
    except FileExistsError: print("exists", name)
