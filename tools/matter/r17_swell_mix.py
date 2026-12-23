"""Colour mixed on the paper from small marks. No rows.

A target says how much of every pen a place still wants (in passes). Marks are traced one after another through a field of directions,
begin where a pen's colour is most missing, and end where it has been given. So marks avoid each other, pile up and thin out by themselves.
    G = Grid2()                        1 value per .5 mm on the sheet
    arc([(x, y, bulge), ...])          an outline of straight pieces and arcs with real corners (bulge 0 straight, + out, - in, 1 = half circle)
    lic(noise, angle, mm)              grain: noise drawn out along the directions
    marks(target, angle, w, ...)       the strokes of one pen
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, shapely, numba as nb
from scipy.ndimage import gaussian_filter, distance_transform_edt, map_coordinates
import r14_lib as L
T = "r17-swell"; A = np.array; H_ = .5
def ease(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)
class Grid2:
    def __init__(s, size=L.A2): s.size = size; s.nx, s.ny = int(size[0] / H_), int(size[1] / H_); s.X, s.Y = np.meshgrid((np.arange(s.nx) + .5) * H_, (np.arange(s.ny) + .5) * H_)
    def noise(s, mm, seed, aspect=1., ang=0.):
        q = max(1, int(mm / H_ / 5)); ny, nx = s.ny // q + 3, s.nx // q + 3; p = int(4 * mm / H_ / q) + 1; r = np.random.default_rng(seed); g = gaussian_filter(r.normal(size=(ny + 2 * p, nx + 2 * p)), mm / H_ / q, truncate=3)[p:-p, p:-p]
        if q > 1: g = map_coordinates(g, np.meshgrid(np.arange(s.ny) / q, np.arange(s.nx) / q, indexing="ij"), order=1)          # coarse is enough for something this smooth
        g = g[:s.ny, :s.nx]; return (g - g.mean()) / g.std()
    def sd(s, g):
        "signed distance, mm, + inside"
        shapely.prepare(g); m = np.asarray(shapely.contains_xy(g, s.X.ravel(), s.Y.ravel())).reshape(s.X.shape); return (distance_transform_edt(m) - distance_transform_edt(~m)) * H_
    def anchors(s, P, p=2.5):
        "a value spread over the sheet from a few places (x, y, value)"
        w = v = 0.
        for x, y, a in P: k = (np.hypot(s.X - x, s.Y - y) + 4) ** -p; w = w + k; v = v + k * a
        return v / w
def arc(P):
    out = []
    for (x0, y0, b), (x1, y1, _) in zip(P, P[1:] + P[:1]):
        a, c = A([x0, y0], float), A([x1, y1], float)
        if abs(b) < 1e-3: out.append(a[None]); continue
        d = c - a; l = np.hypot(*d); n = A([d[1], -d[0]]) / l; h = b * l / 2; R = (l * l / 4 + h * h) / (2 * abs(h)); o = (a + c) / 2 + n * (h - np.sign(h) * R); t0, t1 = np.arctan2(*(a - o)[::-1]), np.arctan2(*(c - o)[::-1]); dt = 4 * np.arctan(abs(b)); s = -np.sign((t1 - t0 + np.pi) % (2 * np.pi) - np.pi) if abs(b) > 1 else np.sign((t1 - t0 + np.pi) % (2 * np.pi) - np.pi); t = t0 + np.linspace(0, s * dt, max(8, int(R * dt / .8)))[:-1]; out.append(o + R * np.c_[np.cos(t), np.sin(t)])
    return shapely.Polygon(np.vstack(out)).buffer(0)
def blend_angle(W, An): c = sum(w * np.cos(2 * a) for w, a in zip(W, An)); s = sum(w * np.sin(2 * a) for w, a in zip(W, An)); return np.arctan2(s, c) / 2
@nb.njit(cache=True)
def _lic(z, c, s, n):
    H, W = z.shape; o = np.zeros_like(z)
    for i in range(H):
        for j in range(W):
            v = z[i, j]; k = 1
            for sg in (-1., 1.):
                x, y, pc, ps = j + .5, i + .5, c[i, j] * sg, s[i, j] * sg
                for q in range(n):
                    x += pc; y += ps; a, b = int(x), int(y)
                    if a < 0 or b < 0 or a >= W or b >= H: break
                    v += z[b, a]; k += 1; nc, ns = c[b, a], s[b, a]
                    if nc * pc + ns * ps < 0: nc, ns = -nc, -ns
                    pc, ps = nc, ns
            o[i, j] = v / k
    return o
def lic(z, ang, mm): o = _lic(z.astype(np.float64), np.cos(ang), np.sin(ang), max(1, int(mm / H_ / 2))); return (o - o.mean()) / o.std()
@nb.njit(cache=True)
def _marks(R, c, s, Lm, w, ds, h, start, stop, tries, seed, bend, off, lmin, maxn):
    np.random.seed(seed); H, W = R.shape; P = np.zeros((maxn, 2), np.float32); I = np.zeros(maxn // 3, np.int64); m = 0; n = 0; buf = np.zeros((4000, 2)); rad = max(1, int(np.ceil(w * .9 / h))); K = np.zeros((2 * rad + 1, 2 * rad + 1)); tot = 0.
    for a in range(-rad, rad + 1):
        for b in range(-rad, rad + 1): K[a + rad, b + rad] = np.exp(-(a * a + b * b) * h * h / (2 * (w * .45) ** 2)); tot += K[a + rad, b + rad]
    K *= w * ds / (h * h) / tot
    for t in range(tries):
        x, y = np.random.random() * W, np.random.random() * H; i, j = int(y), int(x)
        if R[i, j] < start * (.35 + 1.3 * np.random.random()): continue
        lmax = Lm[i, j] * np.exp(np.random.normal() * .45); kb = np.random.normal() * bend; o = off + np.random.normal() * .10; sg = 1. if np.random.random() < .5 else -1.; pc, ps = c[i, j] * sg, s[i, j] * sg; k = 0; l = 0.; dev = o
        while k < 3999:
            i, j = int(y), int(x)
            if i < 1 or j < 1 or i >= H - 1 or j >= W - 1 or l > lmax or R[i, j] < stop: break
            nc, ns = c[i, j], s[i, j]
            if nc * pc + ns * ps < 0: nc, ns = -nc, -ns
            pc, ps = nc, ns; dev += kb * ds; q, r = np.cos(dev), np.sin(dev); buf[k, 0] = x * h; buf[k, 1] = y * h; k += 1
            x += (pc * q - ps * r) * ds / h; y += (pc * r + ps * q) * ds / h; l += ds
        if l < lmin: continue
        if m + k >= maxn or n + 2 >= len(I): break
        for z in range(k):
            P[m + z, 0] = buf[z, 0]; P[m + z, 1] = buf[z, 1]; i, j = int(buf[z, 1] / h), int(buf[z, 0] / h)
            for a in range(max(0, i - rad), min(H, i + rad + 1)):
                for b in range(max(0, j - rad), min(W, j + rad + 1)): R[a, b] -= K[a - i + rad, b - j + rad]
        m += k; n += 1; I[n] = m
    return P[:m], I[:n + 1]
def marks(target, ang, w, col, length=14., bend=.02, off=0., start=.5, stop=.12, seed=1, tries=3_000_000, lmin=1.2, ds=.4, maxn=6_000_000, left=False):
    "length: mm, a number or a map. bend: how much a mark curls (rad per mm). off: turned away from the directions by this much."
    R = np.array(target, float); n = 9 / H_; n = int(n); R[:n] = R[-n:] = 0; R[:, :n] = R[:, -n:] = 0; Lm = np.broadcast_to(np.asarray(length, float), R.shape).copy(); P, I = _marks(R, np.cos(ang), np.sin(ang), Lm, w, ds, H_, start, stop, tries, seed, bend, off, lmin, maxn)
    S = [dict(p=P[a:b:2].astype(float) if b - a > 5 else P[a:b].astype(float), w=w, c=col) for a, b in zip(I[:-1], I[1:])]
    return (S, np.asarray(target, float) - R) if left else S
def show(name, S, size=L.A2, boxes=(), thread=T):
    "whole sheet, and crops of 60 x 45 mm at full size"
    from PIL import Image
    f = L.look(name, S, thread, size); a = Image.open(f); a.thumbnail((1400, 1400)); C = []; lo = A([s["p"].min(0) for s in S]); hi = A([s["p"].max(0) for s in S])
    for x, y in boxes: k = np.flatnonzero((hi[:, 0] > x - 2) & (lo[:, 0] < x + 62) & (hi[:, 1] > y - 2) & (lo[:, 1] < y + 47)); g = L.paint([S[i] for i in k], size, 15, (x, y, 60, 45)); C.append(g)
    Z = Image.new("RGB", (a.width + 910, max(a.height, 685 * len(C))), "#888"); Z.paste(a, (0, 0))
    for i, g in enumerate(C): Z.paste(g, (a.width + 10, i * 685))
    o = f.with_name(name + "-all.jpg"); Z.save(o, quality=88); return o
from scipy.spatial import cKDTree
def patches(G, mm, seed, base, turn=.7, amount=.35, warp=6., long=1.):
    "touches: the sheet in patches of about mm; each has its own direction round `base` and gives a little more or less. Returns angle, amount."
    r = np.random.default_rng(seed); W, H = G.size; n = int((W + 80) * (H + 80) / mm ** 2); P = r.uniform([-40, -40], [W + 40, H + 40], (n, 2)); q = np.c_[(G.X + warp * G.noise(9, seed + 1)).ravel(), (G.Y + warp * G.noise(9, seed + 2)).ravel()]
    i = cKDTree(P).query(q)[1].reshape(G.X.shape); return base + (r.normal(0, turn, n))[i], np.exp(r.normal(0, amount, n))[i]

def touches(G, mm, base, seed, stretch=2.4, turn=.5, amount=.3, warp=4., k=14):
    """Brush touches: mm (number or map) is their breadth, `base` (map) their direction, give or take `turn`. Returns a dict of maps:
    ang, amt, at (which touch), c (centres), u (-1 start .. 1 end), rim (0 on the border between two touches, mm)."""
    r = np.random.default_rng(seed); W, H = G.size; mm = np.broadcast_to(np.asarray(mm, float), G.X.shape); lo = mm.min(); n = int((W + 100) * (H + 100) / (lo ** 2 * stretch)); P = r.uniform([-50, -50], [W + 50, H + 50], (n, 2)); j = np.clip((P / H_).astype(int), 0, [G.nx - 1, G.ny - 1]); m = mm[j[:, 1], j[:, 0]]; keep = r.random(n) < (lo / m) ** 2; P, j, m = P[keep], j[keep], m[keep]
    a = base[j[:, 1], j[:, 0]] + r.normal(0, turn, len(P)); L_ = m * stretch; q = np.c_[(G.X + warp * G.noise(6, seed + 1)).ravel(), (G.Y + warp * G.noise(6, seed + 2)).ravel()]; q0 = q[::1]; i = cKDTree(P).query(q0, k=k)[1]; best = np.full(len(q), 1e9); sec = np.full(len(q), 1e9); w = np.zeros(len(q), int); U = np.zeros(len(q)); pr = r.random(len(P)) * .5
    for c in range(k):
        t = i[:, c]; d = q - P[t]; ca, sa = np.cos(a[t]), np.sin(a[t]); al = (d[:, 0] * ca + d[:, 1] * sa) / L_[t]; ac = (-d[:, 0] * sa + d[:, 1] * ca) / m[t]; e = np.sqrt(al * al + ac * ac) + pr[t]; b = e < best; sec = np.where(b, best, np.minimum(sec, e)); w = np.where(b, t, w); U = np.where(b, al * 2, U); best = np.minimum(best, e)
    f = lambda v: v.reshape(G.X.shape); return dict(ang=f(a[w]), amt=f(np.exp(r.normal(0, amount, len(P)))[w]), at=f(w), c=P, u=f(np.clip(U, -1, 1)), rim=f((sec - best) * m[w]), mm=f(m[w]))
def per(G, t, field): j = np.clip((t["c"] / H_).astype(int), 0, [G.nx - 1, G.ny - 1]); return field[j[:, 1], j[:, 0]][t["at"]]       # one value for a whole touch
@nb.njit(cache=True)
def _eat(R, stiff, w, ds, h, start, stop, lost, seed, tries, maxn, ang, pull):
    np.random.seed(seed); H, W = R.shape; P = np.zeros((maxn, 2), np.float32); I = np.zeros(200000, np.int64); m = 0; n = 0; rad = max(1, int(np.ceil(w / h))); K = np.zeros((2 * rad + 1, 2 * rad + 1)); tot = 0.
    for a in range(-rad, rad + 1):
        for b in range(-rad, rad + 1): K[a + rad, b + rad] = np.exp(-(a * a + b * b) * h * h / (2 * (w * .5) ** 2)); tot += K[a + rad, b + rad]
    K *= w * ds / (h * h) / tot; mg = int(9.2 / h)
    for t in range(tries):
        x, y = np.random.random() * W, np.random.random() * H; i, j = int(y), int(x)
        if R[i, j] < start: continue
        th = np.random.random() * 2 * np.pi; m0 = m; hungry = 0.; om = 0.
        while m < maxn - 2 and hungry < lost:
            i, j = int(y), int(x); P[m, 0] = x * h; P[m, 1] = y * h; m += 1; st = stiff[i, j]
            for a in range(max(0, i - rad), min(H, i + rad + 1)):
                for b in range(max(0, j - rad), min(W, j + rad + 1)): R[a, b] -= K[a - i + rad, b - j + rad]
            best = -1e9; bt = 0.; look = 1.5 * w + .5
            for q in range(-4, 5):
                d = q * .2 / st; e = 0.
                for f in (1., 2., 3.2):
                    a = int(y + np.sin(th + d * (1 + f * .6)) * look * f / h); b = int(x + np.cos(th + d * (1 + f * .6)) * look * f / h)
                    e += (R[a, b] if a > mg and b > mg and a < H - mg and b < W - mg else 0.) / f
                e += -.05 * abs(q) + .10 * np.random.normal() - .10 * abs(d - om) + pull * abs(np.cos(th + d - ang[i, j]))
                if e > best: best = e; bt = d
            om = .6 * om + .4 * bt; th += om * ds / .5; x += np.cos(th) * ds / h; y += np.sin(th) * ds / h
            if x < mg or y < mg or x >= W - mg or y >= H - mg: break
            hungry = hungry + ds if R[int(y), int(x)] < stop else 0.
        if (m - m0) * ds < 5: m = m0; continue
        n += 1; I[n] = m
        if n > 199990 or m >= maxn - 10: break
    return P[:m], I[:n + 1], R
def eat(target, stiff, w, col, start=.45, stop=.04, lost=3., seed=1, tries=400000, ang=None, pull=0., ds=.4, maxn=5_000_000):
    "few long lines that turn to where their colour is still owed. stiff: 1 curls, 5 sweeps"
    R = np.array(target, float); P, I, R = _eat(R, np.broadcast_to(np.asarray(stiff, float), R.shape).copy(), w, ds, H_, start, stop, lost, seed, tries, maxn, np.zeros(R.shape) if ang is None else ang, pull); return [dict(p=P[a:b].astype(float), w=w, c=col) for a, b in zip(I[:-1], I[1:]) if b - a > 5], np.asarray(target, float) - R
