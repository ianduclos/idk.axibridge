"""Round 17, cover: shapes from a film that breaks. Cracks run one after the other; each starts square from an older one, runs straight or in one tight arc, may stall and splinter, and turns
to meet the next old crack squarely. The pieces between them are the shapes.   python tools/matter/r17_cover_crack.py   draws many plainly."""
from r17_cover_lib import *
from scipy.spatial import cKDTree
import numba as nb
@nb.njit(cache=True)
def _run(P, x, y, a, bend, stop, seed):
    np.random.seed(seed); out = np.empty((1700, 2)); out[0] = (x, y); n = 1; k = bend; d = 0.; busy = -1.; a0 = a; sx = sy = -1e9; hit = False; d0 = 0.
    while d < 1500 and n < 1699:
        if busy < 0 and d > stop: busy = np.random.uniform(18, 34); sx, sy = x, y; stop = 1e9
        if busy > 0:                                                                          # stalled: short, hard changes of mind, then off again in a new way
            m = np.random.uniform(1.6, 6.5); a += (1 if np.random.random() < .5 else -1) * np.random.uniform(.7, 1.9); busy -= m
            if busy <= 0:
                d0 = d; a = a0 + np.random.uniform(-.9, .9); u = np.random.random(); k = 0. if u < .5 else (1 if u < .75 else -1) / np.random.uniform(45, 130)
        else: m = 1.; a += k * m * (.25 + 1.5 * min(1., (d - d0) / 260.) ** 1.6)
        x += m * np.cos(a); y += m * np.sin(a); d += m; b = 1e18; bi = 0
        for i in range(len(P)):
            h = (P[i, 0] - x) ** 2 + (P[i, 1] - y) ** 2
            if h < b: b = h; bi = i
        h = np.sqrt(b)
        if d > 22 and h < 1.4: out[n] = P[bi]; n += 1; hit = True; break
        if d > 30 and h < 26 and busy <= 0:                                                   # feels the old crack: turns to meet it squarely
            e = (np.arctan2(P[bi, 1] - y, P[bi, 0] - x) - a + np.pi) % (2 * np.pi) - np.pi
            if abs(e) < 1.9: a += e * .11 * (1 + (26 - h) / 9)
        out[n] = (x, y); n += 1
    return out[:n].copy(), hit, sx, sy
def film(seed, W=594, Hh=420, n=9, pad=60):
    r = np.random.default_rng(seed); B = A([[-pad, -pad], [W + pad, -pad], [W + pad, Hh + pad], [-pad, Hh + pad], [-pad, -pad]], float); lines = [res(B, 1.)]; stalls = []; t = 0
    while len(lines) < n + 1 and t < 60:
        t += 1; o = lines[0 if len(lines) < 3 else r.integers(1 if r.random() < .75 else 0, len(lines))]; i = r.integers(int(len(o) * .1), int(len(o) * .9)); u = o[min(i + 3, len(o) - 1)] - o[i - 3]; a = np.arctan2(u[1], u[0]) + r.choice([-1, 1]) * np.pi / 2
        q, hit, sx, sy = _run(np.vstack(lines)[::2], *o[i], a, float(r.choice([0., 1, -1, 1, -1]) / r.uniform(60, 240)), r.uniform(.35, .8) * r.uniform(120, 480) if r.random() < .5 else 1e9, int(r.integers(1 << 30)))
        if hit and len(q) > 40 and -pad - 2 < q[:, 0].min() and q[:, 0].max() < W + pad + 2 and -pad - 2 < q[:, 1].min() and q[:, 1].max() < Hh + pad + 2 and LineString(q).is_simple:
            lines.append(q)
            if sx > -1e8: stalls.append((sx, sy))
    c = [g for g in shapely.get_parts(shapely.polygonize([unary_union([LineString(q) for q in lines])])) if g.area > 6]; return c, lines, A(stalls) if stalls else np.zeros((0, 2))
def pick(cells, seed, W=594, Hh=420, lo=.16, hi=.42):
    "One or two neighbours that together stand on the sheet, lopsided."
    r = np.random.default_rng(seed); best = (-9, None); C = [c for c in cells if c.area > 900]
    for i, a in enumerate(C):
        for b in [None] + C[i + 1:]:
            g = a if b is None else (a.union(b) if a.distance(b) < .1 and a.boundary.intersection(b.boundary).length > 12 else None)
            if g is None or g.geom_type != "Polygon": continue
            x0, y0, x1, y1 = g.bounds; f = g.area / (W * Hh)
            if not lo < f < hi or x0 < -40 or y0 < -40 or x1 > W + 40 or y1 > Hh + 40: continue
            hull = g.convex_hull.area; comp = 4 * np.pi * g.area / g.length ** 2; s = 1.6 * (1 - g.area / hull) + .9 * (1 - comp) + .5 * min(max(x1 - x0, y1 - y0) / min(x1 - x0, y1 - y0), 2.2) - .4 * abs(f - .27) / .1
            if s > best[0]: best = (s, g)
    return best
if __name__ == "__main__":
    S = []; k = 0; sc = .185; found = []
    for sd in ([int(q) for q in sys.argv[1].split(",")] if len(sys.argv) > 1 else range(1, 9000)):
        c, l, st = film(sd); s, g = pick(c, sd)
        if g is None or s < 1.15: continue
        found.append((sd, round(s, 2))); o = A([12 + (k % 5) * 115, 19 + (k // 5) * 97]); 
        S += [line(shapely.get_coordinates(q) * sc + o, .7, "#100F0F") for q in shapely.get_parts(shapely.get_parts(g.boundary))]
        k += 1
        if k == 20: break
    print(found); L.look("crack-plain2", S, T)
