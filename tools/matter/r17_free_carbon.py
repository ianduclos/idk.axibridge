"""One scribble through a folded sheet. fold() keeps a list of pieces: (polygon in the packet, 2x3 matrix packet -> sheet, layer from the top)."""
from r17_lib import *
from r14_lib import save, look, crop
T = "r17-free"
def refl(p, a): "2x3 mirror in the line through p at angle a."; c, s = np.cos(2 * a), np.sin(2 * a); M = A([[c, s], [s, -c]]); return np.c_[M, p - M @ p]
def comp(M, N): "M after N."; return np.c_[M[:, :2] @ N[:, :2], M[:, :2] @ N[:, 2] + M[:, 2]]
def ap(M, q): return q @ M[:, :2].T + M[:, 2]
def folded(size, n, rng, least=70.):
    P = [(shapely.box(0, 0, *size), np.eye(3)[:2], 0)]
    for k in range(n):
        U = unary_union([g for g, _, _ in P]); c = A(U.centroid.coords[0]); b = U.minimum_rotated_rectangle; e = shapely.get_coordinates(b); l = np.hypot(*np.diff(e, axis=0).T); i = int(np.argmax(l[:2])); long_ = e[i + 1] - e[i]; an = np.arctan2(long_[1], long_[0]) + np.pi / 2 + rng.normal(0, .42)
        if l[:2].max() < least: break
        o = c + long_ / np.hypot(*long_) * rng.normal(0, .12) * l[i]; d = A([np.cos(an), np.sin(an)]); nn = A([-d[1], d[0]]); big = 3000; H = shapely.Polygon([o - d * big, o + d * big, o + d * big + nn * big, o - d * big + nn * big]); R = refl(o, an); stay, move = [], []
        for g, M, z in P:
            a, m = g.difference(H), g.intersection(H)
            for q in shapely.get_parts(a):
                if q.geom_type == "Polygon" and q.area > .5: stay.append((q, M, z))
            for q in shapely.get_parts(m):
                if q.geom_type == "Polygon" and q.area > .5: move.append((shapely.Polygon(ap(R, shapely.get_coordinates(q.exterior))), comp(M, R), z))
        top = max([z for *_, z in move], default=0); up = max([z for *_, z in stay], default=0); P = [(g, M, top - z) for g, M, z in move] + [(g, M, z + top + 1) for g, M, z in stay]
    return P
def noise(n, k, rng): z = gaussian_filter1d(rng.normal(size=n + int(8 * k)), k)[int(4 * k):][:n]; return z / (z.std() + 1e-9)
def scrub(box, metres, rng, amp=16., pace=2.2, turn=60., step=.35):
    "A hand rubbing to and fro while it drifts over a box. Returns points and pressure 0..1."
    n = int(metres * 1000 / step); s = np.arange(n) * step; a = amp * np.exp(.45 * noise(n, 150 / step, rng)); ph = np.cumsum(step * 2 / a * np.exp(.12 * noise(n, 12 / step, rng))); z = np.sin(np.pi / 2 * np.sin(ph)) * .75 + .25 * np.sin(ph)
    th = rng.uniform(0, 3) + np.cumsum(noise(n, turn * 10 / step, rng)) * step / (turn * 14); m = 500 / step; c = np.c_[noise(n, m, rng), noise(n, m, rng)]; r = lambda v: (np.argsort(np.argsort(v)) / n); c = np.c_[box[0] + box[2] * r(c[:, 0]), box[1] + box[3] * r(c[:, 1])]; c = np.c_[gaussian_filter1d(c[:, 0], 60 / step), gaussian_filter1d(c[:, 1], 60 / step)]
    p = c + (a * z)[:, None] * np.c_[np.cos(th), np.sin(th)] + pace * .3 * np.c_[noise(n, 8 / step, rng), noise(n, 8 / step, rng)] * .5
    pr = .55 + .22 * noise(n, 180 / step, rng) + .12 * noise(n, 7 / step, rng) + .16 * (np.abs(np.cos(ph)) - .6); return p, np.clip(pr, 0, 1)
def carbon(P, p, pr, reach, w, c, size, m=11., least=1.2, lo=.1):
    "Every layer takes the parts of the scribble pressed harder than its depth asks for."
    out = []; keep = shapely.box(m, m, size[0] - m, size[1] - m)
    for g, M, z in P:
        need = lo + (1 - np.exp(-z / reach)) * .95; h = g.buffer(-w * .3)
        if h.is_empty: continue
        on = pr > need; x0, y0, x1, y1 = h.bounds; on &= (p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
        L_ = [shapely.LineString(p[a:b]) for a, b in zip(e[::2], e[1::2]) if b - a > 3]
        if not L_: continue
        q = shapely.intersection(shapely.simplify(A(L_), .015), h)
        for l in shapely.get_parts(q[~shapely.is_empty(q)]):
            if l.geom_type != "LineString" or l.length < least: continue
            l2 = shapely.intersection(shapely.LineString(ap(M, shapely.get_coordinates(l))), keep)
            for f in shapely.get_parts(l2):
                if f.geom_type == "LineString" and f.length > least: out.append(dict(p=shapely.get_coordinates(f), w=w, c=c))
    return out
def km(S): return round(sum(np.hypot(*np.diff(s["p"], axis=0).T).sum() for s in S) / 1000)
if __name__ == "__main__":
    size = L.A2; S = []; rng = np.random.default_rng(5)
    for n, (col, w, met, reach, amp, folds) in enumerate([("#D9982F", .5, 9, 14, 20, 6), ("#A3283A", .4, 11, 9, 15, 6), ("#1C4A63", .4, 11, 8, 12, 7)]):
        P = folded(size, folds, rng); U = unary_union([g for g, *_ in P]); b = U.bounds; bx = (b[0] + 8, b[1] + 8, (b[2] - b[0]) - 16, (b[3] - b[1]) - 16); p, pr = scrub(bx, met, rng, amp=amp); s = carbon(P, p, pr, reach, w, col, size); print(col, "pieces", len(P), "layers", max(z for *_, z in P), "packet", [round(v) for v in (b[2] - b[0], b[3] - b[1])], len(s), km(s)); S += s
    print(show("c1", S, T, boxes=[(270, 200, 60, 45), (90, 120, 60, 45), (440, 280, 60, 45)]))
