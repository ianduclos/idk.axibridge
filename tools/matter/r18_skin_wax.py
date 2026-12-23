"Dye baths and wax. The sheet is the dark; a shape is a place where wax lay, with the colour the cloth had when it was poured."
from r18_skin_peel import *
def wax(seed, big, rot, x, y): g = F.rotate(plate(seed, big), rot, origin=(0, 0)); b = g.bounds; return F.translate(g, x - (b[0] + b[2]) / 2, y - (b[1] + b[3]) / 2)
def cracks(g, a, z, n, seed, near=26., long=(8, 110)):
    "Cracks in the wax, born where the cloth was bent (the line a-z), running away from it, stopping on each other."
    r = np.random.default_rng(seed); a, z = A(a, float), A(z, float); u = (z - a) / np.hypot(*(z - a)); m = A([-u[1], u[0]]); h = 1.; x0, y0, x1, y1 = g.bounds; used = np.zeros((int(y1 - y0) + 4, int(x1 - x0) + 4), bool); out = []; shapely.prepare(g)
    for k in range(n):
        p = a + (z - a) * r.random() + m * r.normal() * near * r.random(); th = np.arctan2(*(m * r.choice([-1, 1]))[::-1]) + r.normal() * .55 if r.random() < .72 else np.arctan2(*u[::-1]) + r.normal() * .3; L_ = r.uniform(*long) * r.random() ** .7; q = [p]; cv = r.normal() * .012
        for i in range(int(L_ / h)):
            th += cv + r.normal() * .085 + (r.normal() * .8 if r.random() < .035 else 0); p = p + h * A([np.cos(th), np.sin(th)]); c = (int(p[1] - y0), int(p[0] - x0))
            if not (0 <= c[0] < used.shape[0] and 0 <= c[1] < used.shape[1]): break
            q.append(p)
            if used[c] and i > 4: break
        for p in q[:-3]:
            c = (int(p[1] - y0), int(p[0] - x0))
            if 0 <= c[0] < used.shape[0] and 0 <= c[1] < used.shape[1]: used[c] = True
        if len(q) > 5: out.append(A(q))
    return out
X4 = ("#A9C3DE", "#C4505A", "#2B3F86", "#151B33")
def bath(shapes, size, bend, C=X4, sd=0, creep=1., ncr=150):
    "shapes: (area, stage): 0 before the first bath, 1 after pale blue, 2 after madder. The last bath takes everything that is still free."
    M = Mat(size, 9.); x, y = M.x, M.y; low, mid, fine = M.fract(140, 1 + sd, 3), M.fract(32, 11 + sd, 4), M.fract(4.5, 21 + sd, 3); pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); from scipy.ndimage import distance_transform_edt as E_
    def under(gs, w, k):
        "0 where wax holds, 1 in the open; the dye creeps under the rim, more in some places than in others."
        if not gs: return np.ones_like(x)
        m = M.inside(unary_union(gs)); d = (E_(m > .5) - E_(m < .5)) * .5; lam = w * creep * np.exp(1.1 * M.fract(38, 61 + k + sd, 3)); return np.where(d <= 0, 1., np.exp(-(np.maximum(d, 0) / lam) ** 1.4))
    st = lambda k: [g for g, s in shapes if s <= k]; o0, o1, o2 = under(st(0), 1.1, 0), under(st(1), 1.4, 1), under(st(2), 1.0, 2); warp_, weft = 1.40 + .16 * M.noise(90, 5) + .10 * mid, -.10 + .16 * M.noise(90, 6) + .10 * fine; dip = sig((y - .30 * x - (.36 * size[1]) + 30 * low) / 26)
    T0 = .80 * o0 * (1 + .10 * mid); T1 = o1 * (.56 + .20 * low + .08 * mid + .10 * fine) * (1 - .42 * dip); T2 = o2 * (.70 + .10 * low + .06 * mid + .05 * fine); T3 = o2 * (.03 + .60 * dip + .05 * mid + .08 * fine); S = []
    for k, (t, a, w, c, l, turn) in enumerate(((T0, warp_, 1.5, C[0], (24, 130), .16), (T1, weft, .7, C[1], (10, 70), .3), (T2, warp_ + .5, .7, C[2], (12, 80), .3), (T3, weft - .5, .4, C[3], (6, 40), .4))): S += lay(np.clip(t, 0, 1.05) * M.on, a, w, c, 500000, l, turn, 60 + k + sd)
    for j, (g, s_) in enumerate(shapes):
        q = g.intersection(pa)
        if q.is_empty: continue
        for i, c in enumerate(cracks(q, *bend, ncr, 5 + j + sd)): S += [s for s in clip([line(c, .4, C[3], .02)], q.buffer(-.3)) if along(s["p"])[-1] > 3]
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .15), size
def w1():
    size = L.A2; sh = [(wax(1079, 380, 14, 110, 96), 0), (wax(529, 330, 60, 392, 250), 1), (wax(687, 210, 200, 500, 70), 2), (wax(1087, 170, 120, 210, 330), 2), (wax(583, 66, 30, 300, 118), 0)]
    S, z = bath(sh, size, ((30, 392), (585, 60))); return S, z, [(150, 100), (380, 200), (300, 300)]
def shatter(g, a, z, seed, cell=9., width=34.):
    "Wax broken along a bend: small shards on the line, larger and larger away from it, then whole. Returns the breaks as long lines."
    from scipy.spatial import Voronoi
    r = np.random.default_rng(seed); a, z = A(a, float), A(z, float); L_ = np.hypot(*(z - a)); u = (z - a) / L_; m = A([-u[1], u[0]]); n = int(L_ * width * 7 / cell ** 2); d = r.standard_normal(n) * width; d = np.sign(d) * np.abs(d) ** 1.25 / width ** .25; k = np.cumsum(r.normal(size=int(L_) + 2)) * .35; k -= np.linspace(k[0], k[-1], len(k)); s_ = r.random(n) * L_; p = a + s_[:, None] * u + (d + gaussian_filter1d(k, 9)[s_.astype(int)] * 1.4)[:, None] * m; V = Voronoi(p); out = []; sd_ = lambda q: abs((q - a) @ m)
    E = [(i, j) for i, j in V.ridge_vertices if i >= 0 and j >= 0]; v = V.vertices; adj = {}
    for i, j in E:
        l = np.hypot(*(v[i] - v[j])); c = (v[i] + v[j]) / 2
        if l > 60 or r.random() > np.exp(-(sd_(c) / (width * 1.25)) ** 2) * 1.05: continue
        adj.setdefault(i, []).append(j); adj.setdefault(j, []).append(i)
    used = set()
    for st in sorted(adj, key=lambda q: len(adj[q])):
        for n0 in adj[st]:
            if (min(st, n0), max(st, n0)) in used: continue
            c = [st, n0]; used.add((min(st, n0), max(st, n0)))
            while True:
                w = v[c[-1]] - v[c[-2]]; o = [q for q in adj[c[-1]] if (min(q, c[-1]), max(q, c[-1])) not in used]
                if not o: break
                ang = [np.dot(v[q] - v[c[-1]], w) / (np.hypot(*(v[q] - v[c[-1]])) * np.hypot(*w) + 1e-9) for q in o]; b = int(np.argmax(ang))
                if ang[b] < .15: break
                used.add((min(o[b], c[-1]), max(o[b], c[-1]))); c.append(o[b])
            q = v[c]; q = res(q, 1.) if len(q) > 1 and along(q)[-1] > 2 else None
            if q is not None: out.append(q + np.c_[gaussian_filter1d(r.normal(size=len(q)), 2.), gaussian_filter1d(r.normal(size=len(q)), 2.)] * .7)
    return out
def w2(sh=None, bend=((40, 408), (560, 20)), size=L.A2, boxes=((250, 170), (400, 110), (120, 290)), sd=2, cell=9., width=30.):
    sh = sh or [(wax(813, 430, -12, 170, 150), 0), (wax(683, 330, 38, 430, 190), 1), (wax(1079, 230, 150, 250, 345), 2), (wax(552, 120, -70, 530, 330), 2), (wax(583, 44, 100, 330, 70), 0)]
    S, z = bath(sh, size, bend, sd=sd, ncr=0); pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); al = unary_union([g for g, _ in sh]).intersection(pa); C_ = shatter(al, *bend, 7, cell, width); r = np.random.default_rng(3)
    for c in C_:
        S += clip([line(c, .4, X4[3], .02)], al.buffer(-.4))
        if r.random() < .4 and len(c) > 8: S += clip([line(c + [.5, .35], .7, X4[2], .02)], al.buffer(-.6))
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .15), size, boxes
def quilt(seed, size, stage, bend, sd=2, cell=8.5, width=26., nc=8, C=X4, seam=.75, trim=(.42, .62, .46), boxes=()):
    "No ground: the cloth is divided by cracks into areas; stage[k] says when area k was waxed (3 never). Dye runs into the seams."
    from r18_skin_cells import cells
    pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); CE = cells(seed, size, nc); sh = [(g.buffer(-seam), stage.get(k, 3)) for k, g in enumerate(CE)]; print([(k, round(g.intersection(pa).area), stage.get(k, 3)) for k, g in enumerate(CE)]); M = Mat(size, 9.); x, y = M.x, M.y; low, mid, fine = M.fract(140, 1 + sd, 3), M.fract(32, 11 + sd, 4), M.fract(4.5, 21 + sd, 3); from scipy.ndimage import distance_transform_edt as E_; S = []
    def free(k):
        w = unary_union([g for g, s in sh if s <= k]) if any(s <= k for _, s in sh) else shapely.Polygon(); m = M.inside(w) if not w.is_empty else np.zeros_like(x); d = (E_(m > .5) - E_(m < .5)) * .5 if m.any() else np.full_like(x, -9.); lam = (.9, 1.6, .8)[k] * np.exp(1.25 * M.fract(40, 61 + k + sd, 3)); return np.where(d <= 0, 1., np.exp(-(np.maximum(d, 0) / lam) ** 1.3)), pa.difference(w.buffer(-3.4))
    warp_, weft = 1.40 + .16 * M.noise(90, 5) + .10 * mid, -.10 + .16 * M.noise(90, 6) + .10 * fine; dip = sig((y + .25 * x - .62 * size[1] + 34 * low) / 40); fr = [free(k) for k in (0, 1, 2)]; b = np.interp
    lay_ = ((.80 * fr[0][0] * (1 + .12 * mid), warp_, 1.5, C[0], (24, 130), .16, fr[0][1]), (fr[1][0] * (trim[0] + .24 * low + .10 * fine), weft, .7, C[1], (10, 70), .3, fr[1][1]), (fr[2][0] * (trim[1] + .12 * low + .05 * fine), warp_ + .5, .7, C[2], (12, 80), .3, fr[2][1]), (fr[2][0] * (.04 + trim[2] * dip + .08 * fine), weft - .5, .4, C[3], (6, 40), .4, fr[2][1]))
    for k, (t, a, w, c, l, turn, reg) in enumerate(lay_): S += clip(lay(np.clip(t, 0, 1.) * M.on, a, w, c, 500000, l, turn, 60 + k + sd), reg)
    al = unary_union([g for g, s in sh if s < 3]).intersection(pa); r = np.random.default_rng(3)
    for c in shatter(al, *bend, 7, cell, width):
        S += clip([line(c, .4, C[3], .02)], al.buffer(-.4))
        if r.random() < .3 and len(c) > 8: S += clip([line(c + [.45, .3], .7, C[2], .02)], al.buffer(-.6))
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 4, .16), size, boxes
def w3(): return quilt(47, L.A2, {6: 0, 1: 1, 3: 2, 7: 0, 5: 1, 2: 1}, ((150, 420), (470, 60)), boxes=((250, 210), (90, 280), (400, 290)))
def w4(): return quilt(51, L.A2, {0: 2, 1: 0, 8: 1, 6: 0, 7: 0, 5: 2, 4: 1}, ((60, 40), (560, 350)), boxes=((330, 190), (100, 70), (460, 230)))
Y4 = ("#EBD88C", "#4F9A92", "#8C3F7C", "#231A3A")
def w5(): return quilt(47, L.A2, {6: 0, 1: 1, 3: 2, 5: 1, 2: 0}, ((150, 420), (470, 60)), C=Y4, trim=(.56, .60, .40), boxes=((250, 210), (330, 120), (400, 290)))
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__": [go(n) for n in sys.argv[1:]]
