"Fat strokes that turn into their own outlines where a gesture crosses them."
from r17_skin_lib import *
import sys, shapely.affinity as F
def capsule(p, w): return shapely.LineString(p).buffer(w / 2, quad_segs=16)
def t1():
    sz = L.A2; sp = curve((-120, 330), (60, 352), (250, 268), (400, 180), (560, 170), (720, 220)); N = normal(sp); seam = silk(hand("matisse", 14, 4., (170, 10, 230, 400))[0], 10)
    side = shapely.Polygon(np.vstack([curve((300, -40), (268, 60), (330, 130), (236, 206), (214, 290), (322, 330), (300, 460)), [(-200, 460), (-200, -40)]])).buffer(0); g = np.random.default_rng(6); S = []; P = Pile()
    for v in np.arange(-31, 26):
        q = sp + N * (v * 5.9); l = shapely.LineString(q); env = shapely.box(16, 20, 578, 400)
        a = l.intersection(side).intersection(env)
        for r in shapely.get_parts(a):
            if r.length > 9: S.append(dict(p=shapely.get_coordinates(r.simplify(.01)), w=5., c="#AF3029"))
        b = l.difference(side.buffer(5.6)).intersection(env)
        for r in shapely.get_parts(b):
            if r.length < 12: continue
            z = res(shapely.get_coordinates(r), .5); reach = r.length * (.30 + .7 * g.random() ** 1.1) if z[-1, 0] > 400 else r.length; n = int(reach / .5)
            if n > 12: S += ring(capsule(z[:n], 5.), .4, K)
    return L.crop(S, (12, 12, 570, 396)), [(200, 180, 130, 110), (420, 120, 120, 100)]
def fall(p0, th, Ln, soft, floor=None, wig=0., g=None, h=.6):
    "A limp tube clamped at p0 in direction th: it bends towards straight down, fastest near the clamp; soft is how fast (1/mm). On the floor it slides on to the right."
    P_ = [p0]; n = int(Ln / h); a = wig * gaussian_filter1d(g.normal(size=n), 45) * 7 if g is not None else np.zeros(n)
    for i in range(n):
        tgt = np.pi / 2 + a[i]
        if floor is not None: f = np.clip((P_[-1][1] - floor + 34) / 34, 0, 1); tgt = tgt * (1 - ease(f)) + .02 * ease(f)
        d = (tgt - th); th += h * soft * (np.sin(d) if abs(d) < 1.57 else np.sign(d)) * (1 if floor is None else 1 + 2.4 * f); P_.append(P_[-1] + h * A([np.cos(th), np.sin(th)]))
    return A(P_)
def t2():
    g = np.random.default_rng(12); ang = np.radians(-13); u, m = A([np.cos(ang), np.sin(ang)]), A([-np.sin(ang), np.cos(ang)]); o = A([14, 96.]); seam = curve((0, 236), (30, 300), (70, 292), (104, 200), (150, 176), (190, 214)); S = []; P = Pile(); T_ = []
    for k in range(31):
        v = k * 5.35; e = np.interp(v, seam[:, 0], seam[:, 1]); st = 0 if k < 30 else 40; a, z = o + m * v + u * (3 + 26 * g.random() ** 3), o + m * v + u * e; a = a + u * max(0, 14 - a[0]) / u[0]
        S.append(dict(p=A([a, z]), w=5., c=K)); T_.append((k, z + u * 5.6, e))
    for k, z, e in T_[::-1]:
        q = fall(z, ang, 170 + 210 * g.random() + (30 - k) * 4, .0062 * (.62 + 1.0 * g.random() ** 1.5) * (1 + k / 40), 392 - 34 * g.random() ** 1.5, .16, g); b = capsule(q, 5.); P.put(b, ring(b, .4, K), .0)
    return L.crop(S + P.S, (10, 10, 574, 400)), [(200, 100, 130, 110), (380, 280, 130, 110)]
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(show("q8-" + n, r[0], T, *([r[2]] if len(r) > 2 else []), boxes=r[1]))
