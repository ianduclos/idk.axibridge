"""Pushed to one side. Bodies slide one way until they jam (real contact), then each is wound from one unlifted line: a tour through weighted points, with loops that shrink and crowd where the push ends."""
from r18_skin_wax import *
from r18_skin_gauze import whole
import numba as nb
P_ = (529, 552, 556, 583, 687, 717, 813, 939, 982, 1079, 1087, 1241, 1613, 1640)
def jam(seed, size, n=6, gap=2.2):
    r = np.random.default_rng(seed); th = r.uniform(0, 2 * np.pi); u = A([np.cos(th), np.sin(th)]); v = A([-u[1], u[0]]); L_ = max(size); C = A(size) / 2; wall = shapely.box(-14, -14, size[0] + 14, size[1] + 14); wall = unary_union([wall, F.translate(wall, *(-u * 2 * L_))]).convex_hull; G = []; big = sorted(r.uniform(.10, .30, n - 2).tolist() + [r.uniform(.42, .56), r.uniform(.035, .07)], reverse=True)
    for b in big:
        g = whole(wax(int(r.choice(P_)), b * L_, r.uniform(0, 360), 0, 0)) if b > .08 else wax(int(r.choice(P_)), b * L_, r.uniform(0, 360), 0, 0).buffer(1).buffer(-1); g = max(shapely.get_parts(g), key=lambda q: q.area); p = C - u * L_ * .9 + v * r.uniform(-.36, .36) * L_; al = unary_union(G) if G else shapely.Point(1e5, 1e5); outw = shapely.box(-2000, -2000, 2000, 2000).difference(wall); shapely.prepare(al); s = 0.
        free = lambda q: q.distance(al) > gap and (q.distance(outw) > 0 or q.intersection(outw).area < .16 * q.area)
        def run(p, d, m):
            for st in (12, 3, .6):
                while m > 0:
                    q = p + d * st
                    if not free(F.translate(g, *q)): break
                    p = q; m -= st
            return p
        p = run(p, u, 3 * L_)
        for k in range(3): p = run(run(p, v * r.choice([-1, 1]), r.uniform(5, 50)), u, 200)
        G.append(F.translate(g, *p))
    return G, th
def look(first, n, size):
    from PIL import Image, ImageDraw
    k_ = .55; pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); T_ = size[0] * size[1]; out = []
    for s in range(first, first + n):
        G, th = jam(s, size); g = [q.intersection(pa) for q in G]; a = A([q.area for q in g]) / T_
        if a.min() < 8e-4 or min(a_ / max(q.area, 1) * T_ for a_, q in zip(a, G)) < .5: continue
        out.append((-abs(a.sum() - .36) * 2 + a.max(), s, g, th))
    out.sort(key=lambda q: -q[0]); w, h = int(size[0] * k_) + 8, int(size[1] * k_) + 8; c = 5 if size[0] > size[1] else 6; Z = Image.new("RGB", (c * w, 3 * h), "#888")
    for k, (_, s, g, th) in enumerate(out[:3 * c]):
        im = Image.new("RGB", (w - 8, h - 8), "#FFFCF0"); d = ImageDraw.Draw(im)
        for q in g:
            for z in shapely.get_parts(q):
                if z.geom_type == "Polygon": d.polygon([(a * k_, b * k_) for a, b in z.exterior.coords], fill="#343331")
        d.text((5, 5), f"{s}", fill="red"); Z.paste(im, (k % c * w, k // c * h))
    o = L8.OUT / T8 / "work" / f"jam-{first}.png"; Z.save(o); print(o, len(out))
if __name__ == "__main__" and sys.argv[1] == "look": look(int(sys.argv[2]), int(sys.argv[3]), L.A2 if sys.argv[4] == "land" else (420., 594.))
@nb.njit(cache=True)
def tour(p, rounds=14):
    n = len(p); o = np.empty(n, np.int64); used = np.zeros(n, np.bool_); c = 0
    for i in range(n):
        o[i] = c; used[c] = True; b, bd = -1, 1e18
        for j in range(n):
            if not used[j]:
                d = (p[j, 0] - p[c, 0]) ** 2 + (p[j, 1] - p[c, 1]) ** 2
                if d < bd: b, bd = j, d
        c = b
    D = lambda a, b: np.sqrt((p[a, 0] - p[b, 0]) ** 2 + (p[a, 1] - p[b, 1]) ** 2)
    for _ in range(rounds):
        ch = 0
        for i in range(n - 2):
            for j in range(i + 2, n - 1):
                if D(o[i], o[j]) + D(o[i + 1], o[j + 1]) < D(o[i], o[i + 1]) + D(o[j], o[j + 1]) - 1e-9: o[i + 1:j + 1] = o[i + 1:j + 1][::-1].copy(); ch += 1
        if ch == 0: break
    return o
def wind(g, th, w, c, near, far, reach, seed, tight=.30, size_=.62, fade=9e9):
    "One line through g. near, far: spacing (mm) where it was pressed and where it was not; reach: how deep the pressing goes; past `fade` mm nothing is wound."
    r = np.random.default_rng(seed); u = A([np.cos(th), np.sin(th)]); x0, y0, x1, y1 = g.bounds; h = .5; X, Y = np.meshgrid(np.arange(x0 - 2, x1 + 2, h), np.arange(y0 - 2, y1 + 2, h)); m = shapely.contains_xy(g, X, Y); from scipy.ndimage import distance_transform_edt as E_
    ed = E_(m) * h; dp = np.zeros_like(ed); st = 2.; at = lambda Z, p: map_coordinates(Z, [(p[:, 1] - Y[0, 0]) / h, (p[:, 0] - X[0, 0]) / h], order=1, mode="constant")
    jj, ii = np.nonzero(m); q = np.c_[X[0, ii], Y[jj, 0]]; alive = np.ones(len(q), bool); d = np.zeros(len(q)); mf = m.astype(float)
    for k in range(int(np.hypot(x1 - x0, y1 - y0) / st) + 2):
        idx = np.flatnonzero(alive)
        if not len(idx): break
        ok = at(mf, q[idx] + u * (d[idx] + st)[:, None]) > .5; d[idx[ok]] += st; alive[idx[~ok]] = False
    dp[jj, ii] = d; lump = gaussian_filter(r.normal(size=m.shape), 22); lump /= lump.std(); deep = np.clip(dp / reach * np.exp(.38 * lump), 0, 1) ** .8; sp = near + (far - near) * deep
    k = r.permutation(len(q)); k = k[ed[jj[k], ii[k]] > size_ * sp[jj[k], ii[k]] * 1.05]; k = k[d[k] * np.exp(.3 * lump[jj[k], ii[k]]) < fade][:60000]; cell = far; grid = {}; pts = []
    for n in k:
        p = q[n]; s = sp[jj[n], ii[n]]; a, b = int(p[0] // cell), int(p[1] // cell); hit = False
        for i in (a - 1, a, a + 1):
            for j in (b - 1, b, b + 1):
                for z in grid.get((i, j), ()):
                    if (z[0] - p[0]) ** 2 + (z[1] - p[1]) ** 2 < s * s: hit = True; break
                if hit: break
            if hit: break
        if not hit: grid.setdefault((a, b), []).append(p); pts.append(p)
    p = A(pts)
    if len(p) < 4: return []
    p = p[tour(p)]; p = soft(p, 2); p = res(p, .25); s_ = at(sp, p); s_ = np.where(s_ < near * .5, near, s_); rho = gaussian_filter1d(np.minimum(size_ * s_ * np.exp(.32 * gaussian_filter1d(r.normal(size=len(p)), 30) * 9), np.maximum(at(ed, p) - w * .7, 0)), 3); fi = np.cumsum(.25 / np.maximum(tight * rho, .16)) * 1. + r.uniform(0, 6)
    q = p + (rho * np.minimum(1, 1.))[:, None] * np.c_[np.cos(fi), np.sin(fi)]; q = res(q, .22); return clip([line(q, w, c, .02)], g.buffer(-w * .4))
W2 = ("#CB86A6", "#1F4A3C")
def wads(seed, size, C=W2, boxes=(), n=6, near=(1.75, .78), far=(8.5, 8.), reach=(105, 78), w=(.7, .3), sd=0):
    G, th = jam(seed, size, n); pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); S = []; print([round(g.area) for g in G])
    for k, g in enumerate(G):
        big = min(1., (g.area / 9000) ** .25)
        for j in (0, 1):
            for z in shapely.get_parts(g.intersection(pa)):
                if z.geom_type == "Polygon" and z.area > 40: S += wind(z, th, w[j], C[j], near[j] * max(.6, big), far[j] * big, reach[j] * big, 10 * k + j + sd, fade=(9e9, 120 * big)[j])
    S = [s for s in S if along(s["p"])[-1] > 3]; S.sort(key=lambda s: -s["w"]); return S, size, boxes
def k1(): return wads(506, (420., 594.), boxes=((60, 470), (120, 380), (30, 340)))
def k2(): return wads(522, (420., 594.), boxes=((330, 130), (260, 60), (260, 380)))
def k3(): return wads(506, (420., 594.), boxes=((60, 470), (120, 380), (150, 500)), sd=3)
def k4(): return wads(506, (420., 594.), ("#E09A4F", "#40356F"), boxes=((60, 470), (120, 380), (150, 500)), sd=5, w=(.7, .3))
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__" and sys.argv[1] != "look": [go(n) for n in sys.argv[1:]]
