"""Round 17, free, after the turn: needles that grow. Every tip walks on, wavers, branches when it has room, and stops for good when it comes too near something that is already there.
    g = Ground((594, 420)); g.wall(polygon); lines = g.grow(seeds, ...)   own ink blocks (sep, mm), other inks only slow or let through (through=0..1)"""
from r17_lib import *
from r14_lib import save, look, crop
import numba as nb
SC = "/private/tmp/claude-501/s/843255232581/scratchpad/"; CELL = .2

@nb.njit(cache=True)
def _grow(own, other, sx, sy, sa, st, sg, sep, wav, br, spread, life, field, step, seed, maxtips, maxpts, through, cell, fc, turnto, pull, gs, ga, steer):
    """own: int32 id grid of this ink (0 free, -1 wall, else needle id+1). other: float32 grid 0..1 of older ink.
    Tips are served in order of time (all at one speed), so fronts meet where they should. Returns points and offsets."""
    np.random.seed(seed); H, W = own.shape; FH, FW = life.shape
    X = np.zeros(maxtips); Y = np.zeros(maxtips); T = np.zeros(maxtips); C = np.zeros(maxtips); born = np.zeros(maxtips); par = np.full(maxtips, -1, np.int64); age = np.zeros(maxtips); grain = np.zeros(maxtips, np.int64)
    head = np.full(maxtips, -1, np.int64); px = np.zeros(maxpts, np.float32); py = np.zeros(maxpts, np.float32); prev = np.full(maxpts, -1, np.int64); npt = 0; n = len(sx); lastb = np.zeros(maxtips); alive = np.zeros(maxtips, np.bool_)
    for i in range(n): X[i] = sx[i]; Y[i] = sy[i]; T[i] = sa[i]; born[i] = st[i]; alive[i] = True; grain[i] = sg[i]
    order = np.zeros(maxtips, np.int64); t = 0.; left = n
    while left > 0 and npt < maxpts - maxtips:
        t += step; m = 0
        for i in range(n):
            if alive[i]:
                if born[i] <= t: order[m] = i; m += 1
        if m == 0:
            left = 0
            for i in range(n): left += alive[i]
            if left == 0: break
            continue
        for j in range(m - 1, 0, -1): k = np.random.randint(0, j + 1); order[j], order[k] = order[k], order[j]
        for q in range(m):
            i = order[q]; fi = min(FH - 1, max(0, int(Y[i] / fc))); fj = min(FW - 1, max(0, int(X[i] / fc))); s = sep[fi, fj] * gs[grain[i]]; w = wav[fi, fj]
            C[i] = C[i] * .92 + np.random.normal() * w * .39; a = T[i] + C[i] * step
            if pull > 0:
                d = turnto[fi, fj] - a; d = np.arctan2(np.sin(2 * d), np.cos(2 * d)) / 2; a += d * pull * step
            a += ga[grain[i]] * step
            x = X[i] + np.cos(a) * step; y = Y[i] + np.sin(a) * step; ci = int(y / cell); cj = int(x / cell)
            if ci < 2 or cj < 2 or ci >= H - 2 or cj >= W - 2: alive[i] = False; continue
            # room ahead: look at a half disc of radius s in front
            r = max(1, int(np.ceil(s / cell))); hit = False; dx = np.cos(a); dy = np.sin(a); lft = 0; rgt = 0
            for u in range(-r, r + 1):
                for v in range(-r, r + 1):
                    if u * u + v * v > r * r + 1: continue
                    yy = ci + u; xx = cj + v
                    if yy < 0 or xx < 0 or yy >= H or xx >= W: continue
                    o = own[yy, xx]
                    if o == 0 or o == i + 1: continue
                    f = v * dx + u * dy; side = -v * dy + u * dx
                    if o == -1:
                        if f >= 0 and u * u + v * v <= 2: hit = True
                        continue
                    if o == par[i] + 1 and age[i] < s * 9: continue
                    if par[o - 1] == i and age[o - 1] < s * 9: continue
                    if par[i] >= 0 and par[o - 1] == par[i] and age[i] < s * 9: continue
                    if f > .35 * r: 
                        if side > 0: lft += 1
                        else: rgt += 1
                        if abs(side) < .55 * r: hit = True
                    if f >= 0 and u * u + v * v <= (.42 * r) ** 2: hit = True
            if other[ci, cj] > 0 and np.random.random() > through ** (other[ci, cj] * step): hit = True
            if np.random.random() > np.exp(-step / max(life[fi, fj], 1e-3)): hit = True
            if hit: alive[i] = False; continue
            if lft > rgt: a -= .05 * abs(steer) * min(4, lft - rgt) * step
            elif rgt > lft: a += .05 * abs(steer) * min(4, rgt - lft) * step
            if head[i] < 0: px[npt] = X[i]; py[npt] = Y[i]; prev[npt] = -1; head[i] = npt; npt += 1
            X[i] = x; Y[i] = y; T[i] = a; age[i] += step; px[npt] = x; py[npt] = y; prev[npt] = head[i]; head[i] = npt; npt += 1; own[ci, cj] = i + 1
            if n < maxtips and age[i] - lastb[i] > s * 2.2 and np.random.random() < br[fi, fj] * step:
                sd = 1. if np.random.random() < .5 else -1.; b = a + sd * spread[fi, fj] * (.6 + .8 * np.random.random()); X[n] = x; Y[n] = y; T[n] = b; C[n] = sd * .01; born[n] = t; par[n] = i; alive[n] = True; grain[n] = grain[i]; lastb[i] = age[i]; n += 1
    return n, head, prev, px, py, grain, age, par

class Ground:
    FC = 2.
    def __init__(s, size=L.A2, m=12.):
        s.size = size; s.H, s.W = int(size[1] / CELL), int(size[0] / CELL); s.walls = np.zeros((s.H, s.W), bool); e = int(m / CELL); s.walls[:e] = s.walls[-e:] = True; s.walls[:, :e] = s.walls[:, -e:] = True
        s.old = np.zeros((s.H, s.W), np.float32); s.FH, s.FW = int(size[1] / s.FC) + 1, int(size[0] / s.FC) + 1; s.xy = np.stack(np.meshgrid(np.arange(s.FW) * s.FC, np.arange(s.FH) * s.FC), -1)
    def wall(s, g):
        X, Y = np.meshgrid((np.arange(s.W) + .5) * CELL, (np.arange(s.H) + .5) * CELL); shapely.prepare(g); s.walls |= shapely.contains_xy(g, X, Y)
    def f(s, v): return np.ascontiguousarray(np.broadcast_to(np.asarray(v(s.xy) if callable(v) else v, float), (s.FH, s.FW)))
    def grow(s, seeds, sep=.8, wav=.02, br=.12, spread=.12, life=400., through=1., seed=1, step=.2, tips=400000, pts=9000000, toward=0., pull=0., gs=None, ga=None, steer=1., mark=True, ink=1., blur=1.2, least=1.):
        "seeds: rows of x, y, angle, start time, grain number. Returns list of (points, grain, age at start)."
        q = np.asarray(seeds, float); own = np.where(s.walls, -1, 0).astype(np.int32)
        n, head, prev, px, py, gr, age, par = _grow(own, s.old, q[:, 0], q[:, 1], q[:, 2], q[:, 3], q[:, 4].astype(np.int64), s.f(sep), s.f(wav), s.f(br), s.f(spread), s.f(life), s.xy[..., 0], step, seed, tips, pts, float(through), CELL, s.FC, s.f(toward), float(pull), np.ones(int(q[:, 4].max()) + 1) if gs is None else np.asarray(gs, float), np.zeros(int(q[:, 4].max()) + 1) if ga is None else np.asarray(ga, float), float(steer))
        out = []
        for i in range(n):
            if head[i] < 0 or age[i] < least: continue
            k = head[i]; z = []
            while k >= 0: z.append(k); k = prev[k]
            z = np.array(z[::-1]); out.append((np.c_[px[z], py[z]].astype(float), int(gr[i])))
        if mark:
            from scipy.ndimage import gaussian_filter
            d = gaussian_filter((own > 0).astype(np.float32), blur / CELL); s.old = np.maximum(s.old, np.clip(d / max(1e-6, np.quantile(d[own > 0], .5)), 0, 1.5) * ink)
        return out
def star(x, y, n, t=0., grain=0, a0=0., a1=2 * np.pi, r=.6, rng=None):
    a = np.linspace(a0, a1, n, endpoint=False) + (rng.normal(0, .5 * (a1 - a0) / n, n) if rng is not None else 0); return np.c_[x + r * np.cos(a), y + r * np.sin(a), a, np.full(n, t), np.full(n, grain)]
def edge(p, every, side=1, t=0., grain=0, rng=None, fan=.05, tv=0.):
    "Seeds along an open line, growing off it at a right angle (side 1 or -1). tv: how unevenly it starts, mm."
    q = res(np.asarray(p, float), .4); s = along(q); d = np.gradient(q, axis=0); a = np.arctan2(d[:, 1], d[:, 0]) + side * np.pi / 2; u = np.arange(every / 2, s[-1], every); u = np.clip(u + rng.normal(0, every * .3, len(u)), 0, s[-1]); i = np.searchsorted(s, u).clip(0, len(q) - 1)
    return np.c_[q[i, 0] + np.cos(a[i]) * .8, q[i, 1] + np.sin(a[i]) * .8, a[i] + rng.normal(0, fan, len(i)), t + rng.exponential(tv + 1e-9, len(i)), np.full(len(i), grain)]
def grains(p, size, every, side, rng, tilt=.6, tv=6., first=0):
    "Seeds along an edge in blocks of about `size` mm; each block is a grain with one angle. Returns seeds, angles, count."
    q = res(np.asarray(p, float), .3); s = along(q); d = np.gradient(q, axis=0); a = np.arctan2(d[:, 1], d[:, 0]) + side * np.pi / 2; out = []; ang = []; u = 0.; g = first
    while u < s[-1]:
        L_ = size * rng.lognormal(0, .7); th = a[min(len(q) - 1, np.searchsorted(s, u + L_ / 2))] + rng.normal(0, tilt); t = rng.exponential(tv); v = np.arange(u, min(u + L_, s[-1]), every); v = v + rng.uniform(-.4, .4, len(v)) * every; i = np.searchsorted(s, v).clip(0, len(q) - 1)
        out.append(np.c_[q[i, 0] + np.cos(a[i]) * .6, q[i, 1] + np.sin(a[i]) * .6, np.full(len(i), th) + rng.normal(0, .05, len(i)), t + rng.exponential(1.5, len(i)), np.full(len(i), g)]); ang.append(th); g += 1; u += L_
    return np.vstack(out), np.array(ang), g
def nuclei(g, n, rng, k=9, t0=0., t1=100., first=0, two=True):
    "Free grains that start inside an area, at random times: every one a small rod of seeds growing both ways."
    out = []; ang = []; x0, y0, x1, y1 = g.bounds; i = first
    while i < first + n:
        c = A([rng.uniform(x0, x1), rng.uniform(y0, y1)])
        if not shapely.contains_xy(g, *c): continue
        th = rng.uniform(0, np.pi); t = rng.uniform(t0, t1); w = A([-np.sin(th), np.cos(th)])
        for sg in ((0, np.pi) if two else (0,)): v = (np.arange(k) - k / 2) * .7; out.append(np.c_[c[0] + w[0] * v + .4 * np.cos(th + sg), c[1] + w[1] * v + .4 * np.sin(th + sg), np.full(k, th + sg) + rng.normal(0, .04, k), np.full(k, t), np.full(k, i)])
        ang.append(th); i += 1
    return np.vstack(out), np.array(ang), i
def rod(x, y, deg, k, t, g, rng, gap=.8, both=True):
    "One grain by hand: a rod of k seeds, needles leaving it at `deg` (and backwards)."
    out = []; th = np.radians(deg); w = A([-np.sin(th), np.cos(th)]); v = (np.arange(k) - (k - 1) / 2) * gap
    for sg in ((0, np.pi) if both else (0,)): out.append(np.c_[x + w[0] * v + .4 * np.cos(th + sg), y + w[1] * v + .4 * np.sin(th + sg), np.full(k, th + sg) + rng.normal(0, .04, k), np.full(k, t) + rng.exponential(1., k), np.full(k, g)])
    return np.vstack(out)
def ink(lines, w, c, tol=.02): return [dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(p), tol)), w=w, c=c) for p, g in lines]
def arc(a, b, bulge=0., n=60):
    "From a to b on a circle; bulge = height of the arc over the chord, mm (+ to the left of the way)."
    a, b = A(a, float), A(b, float); d = b - a; c = np.hypot(*d); 
    if abs(bulge) < .3: return np.linspace(a, b, n)
    R = (c * c / 4 + bulge * bulge) / (2 * abs(bulge)); u = d / c; nrm = A([u[1], -u[0]]) * np.sign(bulge); m = (a + b) / 2 + nrm * (abs(bulge) - R); t0 = np.arctan2(*(a - m)[::-1]); t1 = np.arctan2(*(b - m)[::-1]); dt = (t1 - t0 + np.pi) % (2 * np.pi) - np.pi
    if abs(bulge) > c / 2: dt = dt - np.sign(dt) * 2 * np.pi
    t = t0 + dt * np.linspace(0, 1, n); return m + R * np.c_[np.cos(t), np.sin(t)]
def shape(*sides): "sides: arcs, end to end."; return shapely.Polygon(np.vstack(sides)).buffer(0)
def only(G, g):
    "Growth allowed only inside g."
    X, Y = np.meshgrid((np.arange(G.W) + .5) * CELL, (np.arange(G.H) + .5) * CELL); shapely.prepare(g); G.walls = ~shapely.contains_xy(g, X, Y); e = int(12 / CELL); G.walls[:e] = G.walls[-e:] = True; G.walls[:, :e] = G.walls[:, -e:] = True
def metres(a): return round(sum(np.hypot(*np.diff(p, axis=0).T).sum() for p, *_ in a) / 1000)
def far(line): "Distance field to a line, for Ground.f."; g = shapely.LineString(line); shapely.prepare(g); return lambda q: shapely.distance(g, shapely.points(q))
def split(lines, w0, w1, c, long): "Long needles with the wider pen."; L_ = lambda p: np.hypot(*np.diff(p, axis=0).T).sum(); return ink([a for a in lines if L_(a[0]) < long], w0, c) + ink([a for a in lines if L_(a[0]) >= long], w1, c)
