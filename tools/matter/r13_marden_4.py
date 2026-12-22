"""A reader who gets lost, and is helped only where that happens. A hatch metered by the clock."""
from r13_marden_lib import *
from loose_body import bvh
def read(lines, look=5., wide=1.6, cone=.45, step=1., seed=0, unsure=.7):
    """Follow every line with a finger: keep going the way the last 6 mm went, take whatever ink lies nearest to that. The finger is `unsure` by that many mm. Returns (line, place in mm) of each wrong turning; after each the reader is put back.
    Known cases in test(): a square crossing never misleads, a grazing one does."""
    L = [res(p, step) for p in lines]; P = np.vstack(L); I = np.concatenate([np.full(len(p), i) for i, p in enumerate(L)]); J = np.concatenate([np.arange(len(p)) for p in L]); T_ = np.vstack([np.gradient(smooth(p, 1.5), axis=0) for p in L]); T_ /= np.maximum(1e-9, np.hypot(*T_.T))[:, None]; tr = cKDTree(P); rg = np.random.default_rng(seed); o = []; k = int(look / step)
    for i, p in enumerate(L):
        n = 6
        while n < len(p) - k - 1:
            a, b = p[n - 6], p[n - 3]; v = p[n] - a; u = (p[n] - b) - (b - a); h = v / max(1e-9, np.hypot(*v)); g = p[n] + h * look + u * .5 * (look / 3) ** 2 * .5 + rg.normal(0, unsure, 2); q = A(tr.query_ball_point(g, wide + look * .25)); ok = False
            if len(q):
                q = q[np.abs((T_[q] * h).sum(1)) > np.cos(cone)]
            if len(q):
                m = q[np.argmin(np.hypot(*(P[q] - g).T) + 1.5 * (1 - np.abs((T_[q] * h).sum(1))))]; ok = I[m] == i and abs(J[m] - n - k) < k * 1.5 or np.hypot(*(P[m] - p[n + k]).T) < .45
            else: ok = True           # nothing else to be misled by
            if ok: n += 2
            else: o.append((i, n)); n += int(12 / step)
    return L, o
def test():
    for d in (90, 30, 12, 6, 3):
        a = np.radians(d); u = np.linspace(-100, 100, 400)[:, None]; ls = [u * [[1., 0]] + 200, u * [[np.cos(a), np.sin(a)]] + 200]; print("crossing at", d, "degrees: wrong turnings", round(np.mean([len(read(ls, seed=k)[1]) for k in range(20)]), 2))
def n06_lost_and_helped():
    "One intention, carried out by sixteen sticks of different length. They agree on the straights and part at the turns. A reader follows each line with a finger and gets lost; red goes down only there, on the line that was right."
    from r13_marden_5 import stick, plan
    W, H = 760, 540; T_ = plan(W, H, 8, (90, 560), 46, 34); P = [res(stick(T_, L, v=330., seed=k)[0], 1.) for k, L in enumerate(np.linspace(.6, 1.7, 16))]; inn = lambda s: keep(s, lambda q: (q[:, 0] > 0) & (q[:, 0] < W) & (q[:, 1] > 0) & (q[:, 1] < H))
    L, e = read(P, unsure=.4); print("lost", len(e), "times; once every", round(sum(map(len, L)) / max(1, len(e))), "mm"); h = []; s = []
    for i in range(len(L)):
        m = np.zeros(len(L[i]), int)
        for a, n in e:
            if a == i: m[max(0, n - 5):n + 11] = 1
        for v, z, c, o in ((1, 1.1, RED, h), (0, .5, INK, s)): d = np.flatnonzero(np.diff(np.r_[0, m == v, 0].astype(int))); o += [dict(p=L[i][a:b + 1], w=z, c=c) for a, b in zip(d[::2], d[1::2]) if b - a > 1]
    return limit(inn(s), W, H, 4) + limit(inn(h), W, H, 2), (W, H)
# ---- the clock
def takes(L, v=240., a=420.): return np.where(L > v * v / a, L / v + v / a, 2 * np.sqrt(np.maximum(L, 0) / a))   # seconds for a stroke that starts and ends at rest
def clocked(face, turn, tau, r, w=.5, c=INK, lift=.12, jag=0.):
    """Hatch a polygon so that every square millimetre gets the same pen time, tau seconds. A long stroke is fast, so many are needed; a short one never gets up to speed, so few are.
    Nothing here decides the tone."""
    from shapely import affinity; from shapely.geometry import LineString
    g = affinity.rotate(face, -np.degrees(turn), origin=(0, 0)); x0, y0, x1, y1 = g.bounds; o = []; y = y0 + .35 + .3 * r.random(); t = 0.; flip = 1; R = A([[np.cos(turn), np.sin(turn)], [-np.sin(turn), np.cos(turn)]])
    while y < y1:
        q = g.intersection(LineString([(x0 - 1, y), (x1 + 1, y)])); ps = [A(l.coords) for l in getattr(q, "geoms", [q]) if l.geom_type == "LineString" and l.length > .8]; T_ = sum(float(takes(np.hypot(*(p[1] - p[0])))) + lift for p in ps); S = sum(np.hypot(*(p[1] - p[0])) for p in ps)
        if S <= 0: y += .5; continue
        for p in ps: o.append(dict(p=(p[::flip] + [0, 0]) @ R, w=w, c=c))
        t += T_; flip = -flip; y += max(.35, T_ / (S * tau))
    return o, t
def rooms(lines, W, H, least=60.):
    from shapely.ops import unary_union, polygonize; from shapely.geometry import LineString, box
    return [p for p in polygonize(unary_union([LineString(l) for l in lines] + [box(0, 0, W, H).exterior])) if p.area > least]
def n07_the_same_attention():
    "Rooms made by one line that shut itself in, and by its successor. Every square millimetre gets the same seconds of pen, nothing else is decided. Long strokes run fast and come out dark; in a narrow room the pen never gets up to speed, and it stays light."
    from r13_marden_3 import corner
    W, H = 700, 520; a = corner(W, H, (90, 80), (60, 420), 3, hug=34); b = corner(W, H, np.clip(a[-1], 6, [W - 6, H - 6]), (90, 420), 11, hug=70, most=26); F = rooms([a, b], W, H); r = np.random.default_rng(4); o = []; rate = []
    for f in F:
        q = A(f.minimum_rotated_rectangle.exterior.coords); e = np.diff(q, axis=0)[:2]; l = np.hypot(*e.T); d = e[l.argmax()] if r.random() < .55 else e[l.argmin()]; s, t = clocked(f, np.arctan2(d[1], d[0]), .0105, r); o += s; rate.append((t / f.area, f.area))
    rate = A(rate); big = rate[rate[:, 1] > 400]; print(len(F), "rooms; ms per mm2", np.round(np.percentile(big[:, 0], [5, 50, 95]) * 1000, 2)); return o, (W, H)
def shapes(a, W, H, blur, cutoff, least=40.):
    "Outlines of what is above and below a level in a picture, as polygons in mm: (dark ones, light ones)."
    from skimage import measure; from shapely.ops import unary_union; from shapely.geometry import box
    b = nd.gaussian_filter(a, blur); b = b - nd.gaussian_filter(b, 60) * .55; b = np.pad(b, 1, constant_values=b.min() - 1); k = W / a.shape[1]; g = None
    for c in sorted(measure.find_contours(b, np.quantile(b, cutoff)), key=len, reverse=True):
        if len(c) < 12: continue
        q = Polygon(measure.approximate_polygon((c[:, ::-1] - 1) * k, .25)).buffer(0)
        if q.area > least: g = q if g is None else g.symmetric_difference(q)
    P = lambda z: [p for p in getattr(z, "geoms", [z]) if p.geom_type == "Polygon" and p.area > least]; return P(box(0, 0, W, H).difference(g)), P(g.intersection(box(0, 0, W, H)))
def n08_the_same_attention_to_water():
    "A film frame of water. Its dark and its bright places get exactly the same seconds of pen per square millimetre, one kind stroked across, the other down. What is dark now is what was wide."
    W, H = 720, 480; im = Image.open(ROOT / ".local/matter/film/h2o-0431s.png").convert("L"); w, h = im.size; a = np.asarray(im.crop((int(w * .05), int(h * .05), int(w * .95), int(h * .95))), float); H = int(W * a.shape[0] / a.shape[1]); D, L = shapes(a, W, H, 2.2, .52); r = np.random.default_rng(2); o = []; R = []
    for f, t in [(f, .0) for f in D] + [(f, np.pi / 2) for f in L]:
        s, z = clocked(f, t, .0098, r, w=.5); o += s; R.append((z / f.area, f.area))
    R = A(R); m = R[:, 1] > 600; print(len(D), len(L), "ms per mm2", np.round(np.percentile(R[m, 0], [5, 50, 95]) * 1000, 2)); return o, (W, H)
if __name__ == "__main__":
    if "test" in sys.argv: test()
    run(globals())
