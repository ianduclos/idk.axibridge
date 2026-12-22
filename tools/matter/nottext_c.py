from nottext_wind import *
from nottext_b import knead, turned, bound, resample, normals
import time, shapely.ops
def ticks(P, r, n, prob=.0, turn=.004, **k):   # only the pushes themselves, never the walking round
    t = Thing(P, r, gap=.16*15); out = []; q = np.array([0, 0, 0.]); 
    T, _ = t.handle((0, 0, 0), (0, 0, 0), (0, -30), n, tol=.1, goals=lambda i: (0, 0, i*turn), **k)
    return T
def handled(P, r, n, turn=0., gap=2.6, wob=0, **k):  # simulated at radius 15, returned at unit size
    t = Thing(af.scale(P, 15, 15, origin=(0, 0)), r, gap=gap); T, ps = t.handle((2, 1, .3), (0, 0, 0), (0, -17), n, tol=.05, wob=wob, goals=(lambda i: (0, 0, i*turn)) if turn else None, **k); T[0] = T[0][1:]
    return [soft(q)/15 for q in T if len(q) > 2], ps
def c1(seed=11):  # wound, not convex, six
    r = np.random.default_rng(seed); S = []
    for i in range(6): S += place(wind(body(r, 1, [0, 1, 6, 3, 4, 2][i]), r, 6+3*i, fine=[.6, 1, 1, 1.6]), 48+82*(i % 3), 46+80*(i//3), 33)
    go("c01-wound", S, (260, 172), seed, pen=.3)
def c2(seed=12):  # one large wound thing, soft and dented
    r = np.random.default_rng(seed); go("c02-wound-one", place(wind(body(r, 1, 6), r, 34, d=.013, turns=(8, 60), fine=[.8, 1, 1.5, 2.2], dents=7, round_=1), 105, 105, 88), (210, 210), seed, pen=.28)
def c3(seed=13):  # tiny page again at the right scale
    r = np.random.default_rng(seed); S = []; y = 18
    while y < 285:
        x = 15+r.exponential(8)
        while x < 190:
            s = r.choice([2.6, 3.6, 5.2], p=[.4, .42, .18]); T, _ = handled(body(r, 1), r, int(r.integers(5, 40)), turn=r.choice([0, .01])); S += place(T, x+s, y+r.normal(0, .4), s); x += 2.2*s+1.6+(r.exponential(14) if r.random() < .16 else 0)
        y += r.uniform(11, 15)
    go("c03-tiny", S, (210, 297), seed, pen=.18)
def c4(seed=14):  # pokes only
    r = np.random.default_rng(seed); S = []
    for i in range(8):
        t = Thing(body(r, 15), r, gap=2.6); T, ps = t.handle((2, 1, .3), (0, 0, 0), (0, -17), 260, tol=.05, goals=lambda k: (0, 0, k*.0025*(i % 4)))
        q = np.concatenate(T); d = np.hypot(*np.diff(q, axis=0).T); run = []
        for a, b in zip(q[:-1], q[1:]):   # keep the slow steps: the finger is slow when it carries weight
            if np.hypot(*(b-a)) < .95 or np.hypot(*(b-a)) > 1.4 and np.hypot(*(b-a)) < 2.9: run.append((a, b))
        S += place([np.array(z) for z in run], 40+66*(i % 4), 45+76*(i//4), 1.5)
    go("c04-pokes", S, (280, 170), seed, pen=.3)
def c5(seed=15):  # one lump kneaded along the line: each body is what the last one became
    r = np.random.default_rng(seed); P = body(r, 1, 0); S = []; x = 24; y = 34; last = None
    for i in range(18):
        T, sn = knead(P, r, int(r.integers(10, 46)), gap=.08, deep=.42, wide=.2, fav=2); T = soft(T, .7)*13+[24+(i % 6)*42, 36+(i//6)*56]; S.append(T if last is None or i % 6 == 0 else np.r_[last[-1:], T]); last = T; c = sn[-1]; P = big(Polygon(c-c.mean(0)).buffer(0)); q = math.sqrt(1.6/P.area); P = af.scale(P, q, q, origin=(0, 0)); S[-1] = S[-1]
    go("c05-sentence", S, (270, 185), seed, pen=.3)
def c6(seed=16):  # chipped: every push takes a little off. slab to pebble
    r = np.random.default_rng(seed); S = []
    for i in range(3):
        P = body(r, 1, [0, 4, 2][i]); T = []
        for k in range(70):
            c = resample(np.array(P.exterior.coords)[:-1], 200); th = r.normal(-.6, 1.1); e = np.array([math.cos(th), math.sin(th)]); v = c @ e; q = v.max()-r.uniform(.01, .05); a = r.normal(0, .12); n = rot(e[None], a)[0]; j = np.argmax(v); p = c[j]-e*(v.max()-q)
            cut = LineString([p-3*np.array([-n[1], n[0]]), p+3*np.array([-n[1], n[0]])]); ps = shapely.ops.split(P, cut)
            if ps is None or len(ps.geoms) < 2: continue
            g = cut.intersection(P); Q = big(ps); Q = Q if Q.geom_type == "Polygon" else P; P = Q
            for h in getattr(g, "geoms", [g]):
                if h.length > .02:
                    for u in range(3): T.append(np.array(h.coords)+r.normal(0, .008, (2, 2)))
        T += [np.array(P.exterior.coords)]+[np.array(h.coords) for h in P.interiors]; S += place(T, 48+82*i, 50, 38)
    go("c06-chipped", S, (260, 100), seed, pen=.3)
def c7(seed=17):  # winding round something the finger has handled: both hands on one body
    r = np.random.default_rng(seed); S = []
    for i in range(5):
        P = body(r, 1); A = wind(P, r, 5, d=.035, fine=[.5, 1]); T, ps = handled(P, r, 45); S += place(A, 36+52*i, 45, 20)+place(T, 36+52*i, 45, 20)
    go("c07-both", S, (280, 90), seed, pen=.28)
if __name__ == "__main__":
    for n in sys.argv[1:]: t = time.time(); globals()[n](); print(n, round(time.time()-t, 1))
