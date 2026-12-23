"Straight stripes go on behind a black as if it weren't there. What it hides comes out beside it: each pen closes its own gaps until it has paid."
from r17_cover_lib import *
from r17_cover_3 import field, strokes, grid
from r17_cover_6 import combed
from r14_lib import crop
def runs(m): e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); return list(zip(e[::2], e[1::2]))
def dry(q, kl, kr, c, start, seed=2):
    "Strokes along q; past `start` (0..1 of its length) they begin to miss, more and more."
    S = []; R = np.random.default_rng(seed); tot = along(q)[-1]; s0 = along(q)
    from scipy.spatial import cKDTree
    tree = cKDTree(q)
    for k, p in combed(q, prof(q, kl), prof(q, kr), .94, (0, 0), 4):
        p = res(p, .5); u = s0[tree.query(p)[1]] / tot; i = 0
        while i < len(p) - 3:
            t = max(0, (u[i] - start) / (1 - start)); 
            n = len(p) if t == 0 and u[-1] <= start else int(max(6, (R.exponential(120 * (1 - t) ** 2 + 8)) / .5)) if t > 0 else max(6, int(np.searchsorted(u, start) - i + R.exponential(60)) if u[0] < u[-1] else 6)
            j = min(len(p), i + n); S.append(line(p[i:j], 1., c)); i = j + int((1.3 + R.exponential(1 + 22 * t ** 1.6)) / .5)
    return S
def a(cols=("#C3C274", "#E3687A", "#5A2A33"), K="#14100F"):
    P = grid((22, 22, 550, 376), 1.25); J, I = P.shape[:2]; X = P[0, :, 0]; no = np.zeros((J, I), bool)
    F = field(P[:1], cols, (.4, .34, .22), [no[:1]] * 3, (2.6, 3.4, 4.2)); base = [np.zeros(I, bool) for _ in cols]
    for s in F: k = cols.index(s["c"]); base[k] |= (X >= s["p"][0, 0] - .01) & (X <= s["p"][-1, 0] + .01)
    q = curve([(262, -30), (236, 60), (214, 150), (250, 236), (232, 320), (178, 440)]); kl = [(0, 2), (.17, 4), (.36, 74), (.55, 40), (.72, 10), (.86, 26), (1, 10)]; kr = [(0, 1), (.17, 2), (.34, 44), (.55, 82), (.7, 22), (.8, 8), (.92, 28), (1, 12)]
    B = dry(q, kl, kr, K, .7); B = crop(B, (22, 18, 550, 384)); g = body(q, .5 * (prof(q, kl) + prof(q, kr))); from r17_cover_6 import normal; n = normal(q); g = Polygon(np.vstack([q - n * prof(q, kl)[:, None], (q + n * prof(q, kr)[:, None])[::-1]])).buffer(0)
    ink = unary_union([LineString(s["p"]).buffer(.56) for s in B]).buffer(.35).buffer(-.35); hid = shapely.contains_xy(ink, P[..., 0], P[..., 1]); near = shapely.contains_xy(ink.buffer(.5), P[..., 0], P[..., 1]); S = []; r = np.random.default_rng(1)
    for k, c in enumerate(cols):
        m = gaussian_filter1d(r.normal(size=J), 2.5); m /= m.std()
        for j in range(J):
            owed = (hid[j] & base[k]).sum() * .1; on = base[k] & ~near[j]; e = np.flatnonzero(hid[j])
            if len(e) and owed > 1:
                i = e[-1] + 5; room = np.cumsum(~base[k][i:]) * .1; z = i + int(np.searchsorted(room, owed * (1 + .035 * m[j]) + r.uniform(-1.2, 1.2))); on[i + 2:z] = True
            for a_, b_ in runs(on):
                if b_ - a_ > 8: S.append(dict(p=P[j, [a_, min(b_, I - 1)]], w=.5, c=c))
    return S + B
if __name__ == "__main__":
    if "a" in sys.argv: go("10a", a(), L.A2, [(280, 120, 130, 100), (130, 280, 130, 100)])
def b(cols=("#C3C274", "#E3687A", "#5A2A33"), K="#14100F", bands=(((22, 96), (188, 214), (330, 352), (520, 572)), ((74, 150), (236, 300), (420, 446)), ((160, 172), (222, 262), (478, 484)))):
    P = grid((22, 22, 550, 376), .98); J, I = P.shape[:2]; X = P[0, :, 0]; base = [np.any([(X >= u) & (X < v) for u, v in b_], 0) for b_ in bands]
    L1 = curve([(262, 0), (222, 50), (186, 110), (176, 180), (160, 250), (112, 310), (104, 370), (140, 430)]); L2 = curve([(265, 0), (228, 52), (206, 100), (238, 146), (330, 186), (352, 248), (282, 300), (190, 336), (166, 380), (184, 430)])
    g = Polygon(np.vstack([L1, L2[::-1]])).buffer(0).intersection(rect(12, 12, 582, 408)); R = np.random.default_rng(6); B = []
    for s in inside(rows((100, 0, 320, 440), .94, 1., K, 1.2), g):                          # the black: long strokes that miss more and more towards the bottom
        p = s["p"]; p = p if p[0, 1] < p[-1, 1] else p[::-1]; z = res(p, .5); y = z[:, 1]; i = 0
        while i < len(z) - 3:
            t = np.clip((y[i] - 268) / 170, 0, 1); n = int((R.exponential(90 * (1 - t) ** 2 + 9) + 3 + max(0, 268 - y[i]) * 1.2) / .5); j = min(len(z), i + n); B.append(dict(p=z[[i, j - 1]], w=1., c=K)); i = j + int((1.2 + R.exponential(.6 + 26 * t ** 1.5)) / .5)
    ink = unary_union([LineString(s["p"]).buffer(.55) for s in B]).buffer(.3).buffer(-.3); hid = shapely.contains_xy(ink, P[..., 0], P[..., 1]); near = shapely.contains_xy(ink.buffer(.55), P[..., 0], P[..., 1]); S = []; r = np.random.default_rng(1)
    for k, c in enumerate(cols):
        m = gaussian_filter1d(r.normal(size=J), 2.5); m /= m.std()
        for j in range(J):
            owed = (hid[j] & base[k]).sum() * .1; on = base[k] & ~near[j]; e = np.flatnonzero(hid[j]); tail = []
            if len(e) and owed > 1:
                i = e[-1] + 7; room = np.cumsum(~base[k][i:]) * .1; z = min(I - 1, i + int(np.searchsorted(room, owed * (1 + .03 * m[j]) + r.uniform(-1.5, 1.5)))); on[i:z] = True
                if r.random() < .5: q_ = z + int(r.uniform(12, 40)); on[q_:q_ + int(r.uniform(4, 25))] = True
            for a_, b_ in runs(on):
                if b_ - a_ > 5: S.append(dict(p=P[j, [a_, min(b_, I - 1)]], w=.7, c=c))
    return S + B
if __name__ == "__main__" and "b" in sys.argv: go("10b", b(), L.A2, [(280, 120, 130, 100), (180, 290, 130, 100)])
if __name__ == "__main__" and "keep" in sys.argv: __import__("r14_lib").save("a06-the-stripes-go-on-behind", b(), "Stripes go on behind a black as if it weren't there. Whatever length of each colour the black hides comes out on its far side, row by row, until that pen has paid; the black itself runs dry at the bottom.", T)
