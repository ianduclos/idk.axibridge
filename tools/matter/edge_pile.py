"""probe B: a pile of paper with a history. Sheets have a grain; a tear along it runs clean, across it runs ragged.
Tears, cuts through the whole pile, moves, folds, removals. Then each overlap decides for itself which sheet is in front."""
from edge_core import *
from ink import save
from shapely.geometry import Polygon, LineString, Point, box
from shapely import affinity as af
from shapely.ops import split, unary_union
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from itertools import product

class Piece:
    def __init__(s, g, grain, sheet): s.g, s.grain, s.sheet = g, grain, sheet
    def copy(s, g): return Piece(g, s.grain, s.sheet)
    def move(s, dx, dy, a=0, o=None):
        o = o or s.g.centroid
        s.g = af.translate(af.rotate(s.g, a, origin=o, use_radians=True), dx, dy); s.grain += a

def tear(rng, p, h, grain, L, rag=1.0, step=.7):
    """a tear: steers slowly, kinks now and then, is pulled into the grain when nearly along it, breaks up across it."""
    p = np.array(p, float); pts = [p.copy()]; h0 = h; k = 0.0; side = 0.0; s = 0; nextkink = rng.exponential(L * .3)
    drift = rng.normal() * 1.6 / L; swell = 0
    while s < L:
        across = abs(np.sin(h - grain)) ** 2
        k = .985 * k + rng.normal() * .0035; h += (k + drift - .002 * np.sin(h - h0)) * step
        if across < .25: h -= .05 * np.sin(2 * (h - grain)) / 2
        swell = .97 * swell + rng.normal() * .24
        s += step
        if s > nextkink: h += rng.choice([-1, 1]) * rng.uniform(.4, 1.5); nextkink = s + rng.exponential(L * .4); 
        if abs(np.arctan2(np.sin(h - h0), np.cos(h - h0))) > 1.5: h = h0 + np.sign(np.sin(h - h0)) * 1.0
        # ragged: fibres give way along the grain, in steps
        side = .9 * side + rng.standard_t(2.5) * .33 * across * rag * (1 if abs(swell) > .7 else .1)
        p += step * np.array([np.cos(h), np.sin(h)])
        pts.append(p + side * np.array([np.cos(grain), np.sin(grain)]))
    q = np.array(pts); return LineString(q).simplify(.05)

def cutline(g, line):
    if not line.is_simple:
        line = LineString(gaussian_filter1d(np.array(line.coords), 2, axis=0))
        if not line.is_simple: return [g]
    try: out = [q for q in split(g, line).geoms if q.area > 8]
    except Exception: return [g]
    return out or [g]

def through(rng, g, size, h=None):
    """entry point and heading for a line that crosses g off-centre."""
    x0, y0, x1, y1 = g.bounds; h = rng.uniform(0, np.pi * 2) if h is None else h
    c = np.array([x0 + (x1 - x0) * rng.uniform(.2, .8), y0 + (y1 - y0) * rng.uniform(.2, .8)]); L = np.hypot(x1 - x0, y1 - y0) * 1.25
    return c - L / 2 * np.array([np.cos(h), np.sin(h)]), h, L

def history(rng, size, ops, sheets=None):
    W, H = size; P = []
    n = sheets or rng.integers(1, 4)
    for i in range(n):
        w, h = W * rng.uniform(.35, .95), H * rng.uniform(.35, .9)
        g = af.rotate(box(-w / 2, -h / 2, w / 2, h / 2), rng.normal() * 14)
        P.append(Piece(af.translate(g, W * rng.uniform(.3, .7), H * rng.uniform(.3, .7)), rng.uniform(0, np.pi), i))
    log = []
    for op in ops:
        big = sorted(P, key=lambda q: -q.g.area); log.append(op)
        if op == "tear":
            q = big[min(len(big) - 1, rng.geometric(.55) - 1)]; a, h, L = through(rng, q.g, size)
            parts = cutline(q.g, tear(rng, a, h, q.grain, L))
            P.remove(q); new = [q.copy(g) for g in parts]; P += new
            if len(new) > 1:
                m = min(new, key=lambda t: t.g.area); d = rng.uniform(3, 45); th = h + np.pi / 2 * rng.choice([-1, 1]) + rng.normal() * .5
                m.move(d * np.cos(th), d * np.sin(th), rng.normal() * .22)
        if op == "cut":      # straight through everything
            u = unary_union([q.g for q in P]); a, h, L = through(rng, u, size); ln = LineString([a, a + L * np.array([np.cos(h), np.sin(h)])])
            th = h + rng.choice([0, np.pi]); d = rng.uniform(5, 50); new = []
            for q in P:
                gs = cutline(q.g, ln)
                for g in gs:
                    t = q.copy(g); c = g.representative_point()
                    if (np.cos(h) * (c.y - a[1]) - np.sin(h) * (c.x - a[0])) > 0 and rng.random() < .7: t.move(d * np.cos(th), d * np.sin(th))
                    new.append(t)
            P = new
        if op == "fold":
            q = big[min(len(big) - 1, rng.geometric(.5) - 1)]; a, h, L = through(rng, q.g, size); u = np.array([np.cos(h), np.sin(h)])
            gs = cutline(q.g, LineString([a, a + L * u]))
            if len(gs) == 2:
                gs = sorted(gs, key=lambda t: t.area); P.remove(q); P.append(q.copy(gs[1]))
                c, s = np.cos(2 * h), np.sin(2 * h)
                M = [c, s, s, -c]; o = a - np.array([c * a[0] + s * a[1], s * a[0] - c * a[1]])
                f = q.copy(af.affine_transform(gs[0], [*M, *o])); f.grain = 2 * h - f.grain; P.append(f)
        if op == "drop" and len(P) > 3:
            P.remove(P[rng.integers(len(P))])
        if op == "slide":
            q = P[rng.integers(len(P))]; q.move(*(rng.normal(size=2) * 35), rng.normal() * .5)
    page = box(0, 0, W, H)
    return [q for q in P if q.g.intersects(page) and q.g.intersection(page).area > 60], log

def raster(g, W, H, px):
    im = Image.new("1", (W, H)); d = ImageDraw.Draw(im)
    for q in (g.geoms if hasattr(g, "geoms") else [g]):
        if q.geom_type != "Polygon": continue
        d.polygon([tuple(v) for v in np.array(q.exterior.coords) / px], fill=1)
        for r in q.interiors: d.polygon([tuple(v) for v in np.array(r.coords) / px], fill=0)
    return np.array(im)

def top(M, F):
    """M masks, F[i,j] bool map: i in front of j. a contour survives only where nothing in front covers it."""
    n = len(M); nb = np.full((n,) + M[0].shape, 99)
    for i in range(n):
        b = np.zeros(M[0].shape, int)
        for j in range(n):
            if j != i: b += M[j] & F[j, i]
        nb[i] = np.where(M[i], b, 99)
    w = nb.argmin(0); return np.where(nb.min(0) < 99, w + 1, 0)

def ncracks(L): 
    a = np.pad(L, 1)
    v = a[:, 1:] != a[:, :-1]; h = a[1:] != a[:-1]
    deg = v[1:, :].astype(int) + v[:-1, :] + h[:, 1:] + h[:, :-1]
    return v.sum() + h.sum(), (deg == 3).sum(), (deg == 4).sum()

def decide(rng, masks, mode):
    """each overlap component picks its own front sheet. 'contradict': the same two sheets are made to disagree with
    themselves as often as possible, provided the drawing pays for it with no more ink ends (T-junctions) than it saves."""
    n = len(masks); q = 5; small = [m[::q, ::q] for m in masks]; comps = []
    F = {(i, j): np.zeros(small[0].shape, bool) for i in range(n) for j in range(n) if i != j}
    for i in range(n):
        for j in range(i):
            l, k = ndi.label(small[i] & small[j])
            for c in range(1, k + 1):
                m = l == c
                if m.sum() > 6: comps.append([i, j, m, bool(rng.random() < .5)])
    def put(c, v):
        i, j, m, _ = c; c[3] = v; F[i, j][m] = v; F[j, i][m] = not v
    for c in comps: put(c, c[3])
    def cost():
        L = top(small, F); ink, T, X = ncracks(L); s = {}
        for i, j, m, v in comps: s.setdefault((i, j), []).append(v)
        flips = sum(min(sum(v), len(v) - sum(v)) for v in s.values())
        cyc = sum(1 for a in range(n) for b in range(a) for c in range(b) if
                  len({s.get((a, b), [0])[0] == 1, s.get((b, c), [0])[0] == 1, s.get((a, c), [1])[0] != 1}) == 1)
        if mode == "contradict": return ink * .004 + T * .25 - 2.5 * flips - 1.5 * cyc
        if mode == "reveal": return -ink * .01 + .1 * T - 2 * flips
        return 0
    best = cost()
    for sweep in range(3):
        ch = False
        for c in comps:
            put(c, not c[3]); e = cost()
            if e < best - 1e-9: best = e; ch = True
            else: put(c, not c[3])
        if not ch: break
    H, W = masks[0].shape; G = {}
    for k, v in F.items(): G[k] = np.zeros((H, W), bool)
    for i, j, m, v in comps:   # full-resolution components
        pass
    for i in range(n):
        for j in range(i):
            l, k = ndi.label(masks[i] & masks[j])
            if not k: continue
            sv = [ (m, v) for a, b, m, v in comps if (a, b) == (i, j)]
            lut = np.zeros(k + 1, bool)
            for m, v in sv:
                hit = np.bincount(l[::q, ::q][m].ravel(), minlength=k + 1); hit[0] = 0; lut[hit.argmax()] = v
            G[i, j] = lut[l] & (l > 0); G[j, i] = ~lut[l] & (l > 0)
    return G, dict(overlaps=len(comps), cost=float(best))

def render(L, px, ghosts=(), s=2.2, minmm=3, frame=False):
    D = L.astype(float); N = np.zeros(L.shape + (3,)); N[..., 2] = 1
    res = trace(*cracks(L, D, N, 1e9, 400, ghosts))
    return [(simplify(smooth(p, s) * px), o) for p, o in res if len(p) * px > minmm]

SIZES = [(300, 218), (218, 300), (260, 260), (300, 150), (150, 300)]
if __name__ == "__main__":
    tag, mode = sys.argv[1], sys.argv[2]
    for seed in map(int, sys.argv[3:]):
        rng = np.random.default_rng(seed); size = SIZES[rng.integers(5)]; px = .16; W, H = int(size[0] / px), int(size[1] / px)
        ops = list(rng.choice(["tear", "cut", "fold", "drop", "slide"], rng.integers(5, 10), p=[.4, .16, .16, .16, .12]))
        P, log = history(rng, size, ops); M = [raster(q.g, W, H, px) for q in P]
        G, info = decide(rng, M, mode); L = top(M, G)
        st = render(L, px)
        save("edge", f"{tag}-{seed}", [p for p, o in st], size, seed, {"ops": log, "mode": mode, **info}, pen=.55)
        print(seed, size, len(P), len(st), info, log)
