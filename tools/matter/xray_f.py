"""turning cuts with summed grains; an undrawn lens; one seam through many frames"""
from xray_e import *
from xray_things import _solid
def turning(ns, size, Rt, sx, oy, px=.3):
    """the sheet is a cut that turns while it crosses the bag. returns points, distance per solid"""
    W, H = int(size[0] / px), int(size[1] / px); u = np.linspace(0, 1, W); y = np.arange(H) * px - oy; Rs = np.stack([Rt(a) for a in u]); q = np.stack([np.broadcast_to(sx(u), (H, W)), np.broadcast_to(y[:, None], (H, W)), np.zeros((H, W))], -1)
    P = np.einsum("yxi,xij->yxj", q, Rs).astype(np.float32); return P, [n.d(P.reshape(-1, 3)).reshape(H, W) for n in ns]
def stuff(r, P, d, k):   # a grain: planks, rings or skins, in the solid's own space
    a = unit(r); c = r.normal(size=3) * 25
    if k == 0: return P @ a
    if k == 1: v = P - c; return np.linalg.norm(v - (v @ a)[..., None] * a, axis=-1)
    if k == 2: return P @ a + 5 * np.sin(P @ unit(r) / 7)
    return d * 1.0
def cutsheet(r, names, size=S, turns=.5, travel=1., k=(50, 80), spread=30, sumup=True, px=.3, blank=.25):
    ns = [(REAL[n](r) if n in REAL else nothing(np.random.default_rng(int(r.integers(9999))))).scale(r.uniform(*k)).at(r.normal(size=3) * [spread * 1.6, spread, spread], rrot(r)) for n in names]
    ax = np.array([r.normal() * .25, 1, r.normal() * .25]); ph = r.uniform(0, 6.28); P, D = turning(ns, size, lambda u: turn(ax, ph + u * turns * 6.283), lambda u: (u - .5) * size[0] * travel, size[1] / 2, px)
    o = []; code = np.zeros(P.shape[:2], int); ph = np.zeros(P.shape[:2]); gp = r.choice([1.3, 1.8, 2.6, 4.], len(ns))
    for i, d in enumerate(D):
        m = d < 0; code += m.astype(int) << i; o += st(rim(d, px), .38); g = stuff(r, P, d, int(r.integers(0, 4))) / gp[i]; ph = np.where(m, ph + g if sumup else g, ph)
    em = {int(c) for c in np.unique(code) if np.random.default_rng((int(c), 5)).random() < blank}
    return size, o + grain(ph, code, px, .22, skip=em)
def f01(r): return cutsheet(r, ["handle", "nothing", "gear", "nothing", "bottle"], turns=.45)
def f02(r): return cutsheet(r, ["spring", "vertebra", "nothing", "elbow"], turns=2.5, travel=.7, k=(60, 95), spread=16)
def f03(r): return cutsheet(r, ["wrench", "femur", "carton", "nothing", "bolt", "nothing", "handle"], turns=.9, travel=.9, k=(70, 120), spread=34, blank=.1)
def lens(r, names, lensn, turns, travel, k=(60, 85), deep=2, w=.4):
    parts = [(solid(n, int(r.integers(40)) if n == "nothing" else 0), rrot(r), r.uniform(*k), r.normal(size=3) * [16, 26, 16]) for n in names]; ax = np.array([r.normal() * .3, 1, r.normal() * .3]); a = (lambda u: turn(ax, u * turns * 6.283), lambda u: (u - .5) * S[0] * travel, lambda u: 109)
    h = Slit(group(parts), S, *a); l = Slit(group([(solid(lensn), rrot(r), 88, r.normal(size=3) * 10)]), S, *a); m = despeck(l.C > 0, 7); n = np.clip(l.C // 2, 1, 3) * deep; A = h.lab(0)
    for q in range(1, 9): A = np.where(m & (n == q), h.lab(min(q, 9)), A)
    return h, l, m, n, despeck(A)
def f04(r):   # nobody draws the lens: it only takes skins off
    h, l, m, n, A = lens(r, ["carton", "handle", "nothing"], "vertebra", .9, .5); return S, st(seams(A, h.px), .4)
def f05(r):   # the same, and what it uncovers is made of something
    h, l, m, n, A = lens(r, ["bottle", "gear", "nothing", "elbow"], "scissor", 1.3, .45, deep=1); o = st(seams(A, h.px), .38); ph = np.zeros(A.shape); a, b = unit(r), unit(r)
    for q in range(1, 7): ph = np.where(n == q, h.point(q) @ (a if q % 2 else b) / (1.1 + .5 * q), ph)
    return S, o + grain(ph, np.where(m, A, 0), h.px, .2)
def f06(r):   # one thing passes slowly through another; only the place where they touch, 80 times
    A = _solid("handle", 0, 110); B = REAL["gear"](r) | REAL["spring"](r).at((.2, .3, 0), rrot(r)); o = []; V = rotm(.5, 1.0, .2); Rb = rrot(r); a = unit(r); n = (8, 10); d0 = unit(r)
    for k in range(80):
        t = k / 79; Bk = B.at(d0 * (1.5 - 3 * t), turn(a, 1.4 * t) @ Rb)
        for c in A.level(Bk.d(A.v.astype(np.float32)).astype(float), 0): o += st([(c @ V.T)[:, :2] * 11.5 + [22 + 25 * (k % 8) , 20 + 28.5 * (k // 8)]], .3)
    return (218, 300), o
def f07(r):   # two inks: red knows what is behind
    h = shot(r, ["elbow", "carton", "scissor"], turns=1.5, travel=.3, k=(65, 95), spread=(12, 26)); o = ink1(h, deep=False); L2 = despeck(h.lab(1)); L4 = despeck(h.lab(3)); return S, o + st(seams(L4, h.px), .3, RED) + grain(h.point(3) @ unit(r) / 2., np.where(L4 % 2 == 0, L4, 0), h.px, .22, c=RED)
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); sd = int(nm.split("-")[1]) if "-" in nm else int(nm[1:3])
        try: sz, o = globals()[nm.split("-")[0]](np.random.default_rng(sd)); save("xray", nm, crop(o, sz), sz, sd, {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
