"""second probes: slices taken straight from the field, voids, beams, bad tomography"""
from xray_fill import *
S = (300, 218)
def bag(seed, names, ext, k=(30, 55), zr=10):
    r = np.random.default_rng(seed); o = []
    for i, n in enumerate(names):
        nd = REAL[n](r) if n in REAL else nothing(np.random.default_rng(seed * 50 + i)); s = r.uniform(*k)
        o.append(nd.scale(s).at((r.uniform(ext[0], ext[2]), r.uniform(ext[1], ext[3]), r.normal() * zr), rrot(r)))
    return o
def cut(nd, size, z, px=.3, off=(0, 0), span=None):
    """the field on the surface z(x,y). returns d, face id"""
    W, H = int(size[0] / px), int(size[1] / px); y, x = np.mgrid[:H, :W] * px; x, y = x + off[0], y + off[1]; zz = z(x, y) if callable(z) else np.full(x.shape, z)
    P = np.stack([x, y, zz], -1).reshape(-1, 3).astype(np.float32); d, i = nd.ev(P); return d.reshape(H, W), i.reshape(H, W)
def rim(d, px=.3, lv=0., minn=6): return [c[:, ::-1] * px for c in find_contours(d.astype(float), lv) if len(c) > minn]
MATS = ["flat", "loop", "zig", "dash", "sq", "sin", "lean"]
def materials(code, size, salt=0, px=.3, empty=.2, w=.22, gaps=(1.2, 3.2), minarea=20):
    o = []
    for cd in np.unique(code):
        m = code == cd
        if cd == 0 or m.sum() * px * px < minarea: continue
        g = np.random.default_rng((int(cd), salt)); k = MATS[g.integers(7)]
        if g.random() < empty: continue
        o += fill(m, px, carrier(size, g.integers(0, 12) * 15, g.uniform(*gaps), k, g.uniform(.4, 1.2), g.uniform(1.6, 5)), w)
    return o
def c01(r):   # the foam the things were packed in
    ns = bag(1, ["wrench", "bottle", "femur", "nothing", "scissor"], (-95, -60, 95, 60), (45, 62), 4); f = box(135, 92, 22)
    for n in ns: f = f - n
    s = Solid(f.at((0, 0, 0)), (142, 98, 28), 190); s.crz = s.creases(); q = put(s, rotm(.15, .6, 0), 1, (150, 109)); o = []; h = Hits(q, S)
    for c in curves(q):
        for l, p in runs(c, np.minimum(med(h.front(c, 1.2), 4), 2)):
            if l < 2: o += st([p], (.4, .18)[l])
    return S, crop(o, S)
def c02(r):   # a beam let loose inside; the walls are not drawn
    size = (260, 260); nd = REAL["elbow"](r); nd = nd.scale(1.0); p = np.array([.26, 0, -.6]); inner = tube([[0, 0, -2], [0, 0, -.1], [.2, 0, .25], [.45, 0, .35], [2, 0, .35]], .26) | (torus(.6, .22).at((.2, .0, .0), rotm(.5, 1.2, 0))) 
    inner = inner & box(1.2, 1.2, 1.1); p = np.array([0.02, 0.03, -.5]); v = np.array([.55, .3, .77]); v /= np.linalg.norm(v); L = [p.copy()]
    F = lambda x: float(inner.d(x[None].astype(np.float32))[0])
    for _ in range(420):
        for _ in range(120):
            d = -F(p)
            if d < 1e-3: break
            p = p + v * max(d * .95, 1e-3)
        g = np.array([F(p + e) - F(p - e) for e in np.eye(3) * 2e-3]); g /= np.linalg.norm(g) + 1e-9; v = v - 2 * (v @ g) * g if v @ g > 0 else v; p = p - g * 4e-3; L.append(p.copy())
    P = np.array(L) @ rotm(.4, 1.2, .3).T * 105 + [120, 130, 0]; return size, crop(st([P], .22), size)
def c03(r):   # wound with thread about the wrong axis
    size = (218, 300); o = []; q = put(solid("handle"), rotm(.3, 1.2, .4), 92, (105, 130)); h = Hits(q, size); ax = np.array([.5, .3, .8]); ax /= np.linalg.norm(ax); u = np.cross(ax, [1, 0, 0]); u /= np.linalg.norm(u); w = np.cross(ax, u); p = q.v - q.v.mean(0)
    g = np.sin(np.arctan2(p @ u, p @ w) + (p @ ax) * 2 * np.pi / 4.2)
    for c in q.level(g, 0):
        c = resample(c, .4)
        for l, k in runs(c, med(h.front(c, 1.), 3)):
            if l == 0: o += st([k], .32)
            elif l == 1: o += st(dash(k, .3, 1.6), .28)
    return size, crop(o, size)
def c04(r):   # a slice of the bag rebuilt from too few pictures
    from skimage.transform import radon, iradon
    size = (260, 260); ns = bag(4, ["wrench", "gear", "nothing", "carton", "elbow", "nothing"], (60, 60, 200, 200), (40, 60), 6); n = union(*ns); d, _ = cut(n, size, 0, .8); im = (d < 0).astype(float); th = np.array([0., 22, 41, 75, 101, 128, 160]); R = iradon(radon(im, th, circle=False), th, circle=False, output_size=im.shape[0], filter_name="ramp"); R = gaussian_filter(R, .7); o = []
    for lv, w in ((.18, .2), (.34, .3), (.55, .45)): o += st(rim(R, .8, lv, 5), w)
    return size, crop(o, size)
def c05(r):   # slit camera: each column of the sheet sees the thing a moment later
    px = .5; s = solid("scissor"); W, H = 600, 436; C = np.zeros((H, W), int); 
    for i in range(W):
        a = i / W * 9; q = s.moved(rotm(0, np.pi / 2) @ rotm(a), (0, 0, 0)); X = q.v * 78; m = np.abs(X[:, 0] - (i * px - 150) * .35) < 6
        t = q.t[m[q.t].all(1)]; Y = np.c_[(X[:, 0] - (i * px - 150) * .35) / px + 1 + 1e-4, X[:, 1] / px + H / 2, X[:, 2]]
        if len(t): C[:, i] = _rast(Y, t.astype(np.int64), s.fn, 3, H, 24)[2][:, 1]
    C = np.where(C % 2, C - 1, C); o = []
    for lv in range(1, C.max(), 2): o += st([gaussian_filter1d(c, 1.2, axis=0) for c in rim(C, px, lv, 8)], .32)
    return S, o
def c06(r):   # one seam, large
    size = (260, 260); A = Solid(REAL["vertebra"](r).at((0, 0, 0), rrot(r)), 1.6, 190); B = nothing(np.random.default_rng(3)).at((.1, 0, 0), rrot(r)) | REAL["spring"](r).at((.2, .1, 0), rrot(r))
    return size, crop(st([c[:, :2] * 105 + 130 for c in A.level(B.d(A.v.astype(np.float32)).astype(float), 0)], .4), size)
def c07(r):   # one slice, edge to edge, everything has a stuffing
    ns = bag(7, ["wrench", "gear", "nothing", "carton", "elbow", "nothing", "bottle", "plug", "handle", "nothing", "vertebra", "spring"], (0, 0, 300, 218), (60, 100), 14); o = []; code = 0
    for i, n in enumerate(ns): d, _ = cut(n, S, 0); code = code + ((d < 0).astype(int) << i); o += st(rim(d), .35)
    return S, crop(o + materials(code, S), S)
def c08(r):   # the same bag, slice after slice
    size = (300, 300); ns = bag(8, ["wrench", "gear", "nothing", "carton", "elbow", "bottle", "nothing", "handle"], (15, 15, 45, 45), (17, 24), 7); n = union(*ns); o = []
    for k in range(64):
        a = (k % 8) * 35 + 12; b = (k // 8) * 35 + 12; d, _ = cut(n, (60, 60), -26 + k * .8, .3); c = [q * .53 + [a, b] for q in rim(d)]; o += st(c, .3)
    return size, o
def c09(r):   # the cut is not flat: it dives
    ns = bag(12, ["handle", "nothing", "bottle", "gear", "nothing"], (60, 50, 240, 170), (75, 105), 12); o = []; code = 0; z = lambda x, y: 45 * np.sin(x / 34 + y / 90) + 10
    for i, n in enumerate(ns): d, _ = cut(n, S, z); code = code + ((d < 0).astype(int) << i); o += st(rim(d), .35)
    return S, crop(o + materials(code, S, 3, empty=.45), S)
def c10(r):   # tin label, with near and far wrapped on the same paper
    o = []; nm = ["nothing", "handle", "nothing", "carton", "vertebra"]
    for i, n in enumerate(nm):
        q = put(solid(n, i + 20), rrot(r), 62, (r.normal() * 22, r.normal() * 22)); dz = (i - 2) * 38; q.v += [0, 0, dz]; q.crz = [c + [0, 0, dz] for c in q.crz]; R = np.hypot(q.v[:, 0], q.v[:, 1]); rad = np.c_[q.v[:, 0], q.v[:, 1], 0 * R]
        L = [(c, .32) for c in q.crz + q.silhouette(rad)]; lo = np.percentile(R, 40); L += [(c, .2) for v in np.arange(lo, R.max(), 3.) for c in q.level(R, v)] if i % 2 else []
        for c, w in L:
            c = resample(c, .3); a = np.unwrap(np.arctan2(c[:, 1], c[:, 0])) / 6.283
            for s in (-1, 0, 1): o += st([np.c_[(a + s + .5) * 300, c[:, 2] + 109]], w)
    return S, crop(o, S)
def c11(r):   # the front skin taken away: only what sits exactly one skin deep
    qs = heap(5, ["handle", "carton", "nothing", "elbow"], S, (70, 100), (70, 60, 230, 160)); o = []; hs = [Hits(q, S) for q in qs]
    for q in qs:
        for c in curves(q):
            f = med(sum(h.front(c, 1.) for h in hs), 3); o += st([p for l, p in runs(c, (f == 2) | (f == 3)) if l and len(p) > 4], .4)
    N = sum(h.C for h in hs); return S, crop(o + fill(N >= 7, .3, carrier(S, 60, 1.1), .3), S)
def c12(r):   # eighteen voxels of information
    size = (260, 260); s = Solid(REAL["scissor"](r) | REAL["plug"](r).at((.3, .2, .3)), 1.55, 17); s.crz = s.creases(); q = put(s, rrot(r), 92, (130, 130)); return size, crop(st(q.crz + q.silhouette([0, 0, 1]) + q.silhouette([.15, 0, 1]), .35), size)
from xray_core import _rast
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time()
        try: sz, o = globals()[nm](np.random.default_rng(int(nm[1:3]))); save("xray", nm, o, sz, int(nm[1:3]), {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
