from nottext_d import *
from nottext_b import clip
FN = dict(fine=[.45, .8, 1, 1.4])
def hull_of(S, g=1.): 
    U = unary_union([LineString(q).buffer(g) for q in S if len(q) > 1]); U = U.buffer(3).buffer(-3); return unary_union([Polygon(p.exterior) for p in getattr(U, "geoms", [U])])
def e1():  # tied construction: five bodies pushed together and lashed, one on the sheet
    r = np.random.default_rng(31); st = [part(r) for _ in range(5)]; S = []; ps = []
    for i, (x, y, s) in enumerate([(70, 70, 34), (112, 60, 26), (150, 85, 38), (88, 118, 30), (138, 135, 34)]):
        P = built(r, st, 2+i % 2); S += place(life(P, r, 1, .6/s, 7, 30), x, y, s); ps.append(af.translate(af.scale(P, s, s, origin=(0, 0)), x, y))
    for a, b in [(0, 1), (1, 2), (0, 3), (3, 4), (2, 4), (0, 4)]:
        U = ps[a].union(ps[b]).convex_hull; c = U.centroid; U = af.scale(af.translate(U, -c.x, -c.y), 1/50, 1/50, origin=(0, 0)); S += place(wind(U, r, int(r.integers(1, 4)), d=.013, turns=(5, 16), tips=.6), c.x, c.y, 50)
    go("e01-lashed", S, (220, 200), 31, pen=.28)
def e2():  # same body again and again; each time wound a little more, pushed a little more
    r = np.random.default_rng(32); st = [part(r) for _ in range(4)]; P = built(r, st, 4); S = []
    for i in range(24):
        q = np.random.default_rng(320+i//8); W = wind(P, q, 2+i//3, d=.035, **FN); T, _ = handled(P, r, 4+i*3, turn=.0009*i); S += place(W+T, 24+(i % 8)*36, 32+(i//8)*50, 14.5)
    go("e02-again", S, (300, 165), 32, pen=.24)
def e3(seed=33, name="e03-softening", rows=4, cols=7):  # stiff to soft: the same body kneaded further each time, wound at every stage
    r = np.random.default_rng(seed); S = []
    for j in range(rows):
        P = built(r, [part(r) for _ in range(3)]); T, sn = knead(P, r, cols*5, gap=.07, deep=.28, wide=.2, fav=3)
        for i in range(cols):
            Q = P if i == 0 else big(Polygon(sn[min(len(sn)-1, i*i)]).buffer(0)); c = Q.centroid; Q = af.translate(Q, -c.x, -c.y); L = np.hypot(*np.array(Q.exterior.coords).T).max(); Q = af.scale(Q, 1/L, 1/L, origin=(0, 0)); u = i/(cols-1)
            S += place(wind(Q, r, 6, d=.036, round_=u, flat=.5-.1*u, **FN), 26+i*41, 28+j*44, 17)+place(handled(Q, r, 22, gap=2.2)[0], 26+i*41, 28+j*44, 17)
    go(name, S, (298, 188), seed, pen=.24)
def e4():  # enormous, leaves the sheet
    r = np.random.default_rng(34); P = built(r, [part(r) for _ in range(4)], 4); S = place(wind(P, r, 40, d=.0052, turns=(10, 70), fine=[.5, .8, 1, 1.5, 2.4], n=0) if 0 else wind(P, r, 40, d=.0052, turns=(10, 70), fine=[.5, .8, 1, 1.5, 2.4])+handled(P, r, 70, gap=1.6)[0], 140, 112, 175); go("e04-enormous", S, (300, 218), 34, pen=.28)
def heap(name, seed, size, n, smin, smax, pen, m=5):  # a heap: whatever is put down later covers
    r = np.random.default_rng(seed); st = [part(r) for _ in range(5)]; S = []
    for i in range(n):
        s = r.uniform(smin, smax); x = size[0]/2+r.normal(0, size[0]*.19); y = size[1]/2+r.normal(0, size[1]*.18); L = place(life(built(r, st), r, 1, .5/s, m, int(r.integers(5, 30))), x, y, s, r.uniform(0, 6)); S = clip(S, hull_of(L, .5))+L
    go(name, S, size, seed, pen=pen, n=n)
def e5(): heap("e05-heap", 35, (260, 200), 42, 11, 27, .24)
def e6():  # strands: thread runs from one body into the next, and is wound there
    r = np.random.default_rng(36); st = [part(r) for _ in range(5)]; S = []; B = []
    for i in range(400):
        s = r.uniform(10, 24); x, y = r.uniform([30, 28], [270, 190])
        if len(B) < 11 and all(math.hypot(x-a, y-b) > (s+c)*1.35 for a, b, c, _ in B): B.append((x, y, s, built(r, st)))
    for x, y, s, P in B: S += place(life(P, r, 1, .55/s, 6, int(r.integers(8, 36))), x, y, s)
    for i in range(len(B)-1):
        a, b = B[i], B[i+1]; m = int(r.integers(3, 15)); v = np.array(b[:2])-a[:2]; L = np.hypot(*v); n = np.array([-v[1], v[0]])/L; sag = r.uniform(4, 16); u = np.linspace(0, 1, 60)[:, None]; k1, k2 = r.uniform(.3, .7, 2)*1.
        for j in range(m): o = (j-m/2); S.append(np.array(a[:2])+v*u+n*o*(k1+(k2-k1)*u)*1.1+np.array([0, 1.])*(4*u*(1-u))*(sag+o*.35)+n*(o % 2)*.0)
    go("e06-strands", S, (300, 218), 36, pen=.24)
def e7():  # one body on a journey, bound again at every stop
    r = np.random.default_rng(37); P = built(r, [part(r) for _ in range(4)], 3); s = 15; q = np.array([26/s, 40/s, 0.]); S = []; stops = [(75, 95, 1), (130, 45, 2.5), (180, 120, 4), (110, 165, 5), (215, 175, 6.5), (265, 60, 8)]; hand = (0, -17); P15 = af.scale(P, 15, 15, origin=(0, 0)); t = Thing(P15, r, gap=2.4); q = np.array([28, 40, 0.]); hand = (5, 5)
    S += pose(place(wind(P, r, 6, d=.034, **FN), 0, 0, s), q)
    for g in stops:
        T, ps = t.handle(q, g, hand, 34, tol=1., look=30); S += [soft(z) for z in T if len(z) > 2]; q = ps[-1]; hand = T[-1][-1]; S += pose(place(wind(P, r, 6, d=.034, **FN), 0, 0, s), q)
    go("e07-journey", S, (300, 218), 37, pen=.3)
def e8():  # tight wall of small ones, no rows, no margin
    r = np.random.default_rng(38); st = [part(r) for _ in range(6)]; S = []; put = []
    for i in range(9000):
        s = 13-9.2*min(1, i/3000)**.5+r.uniform(0, .6); x, y = r.uniform(0, [220, 170])
        if any((x-a)**2+(y-b)**2 < ((s+c)*.93)**2 for a, b, c in put): continue
        put.append((x, y, s)); 
        if len(put) >= 330: break
    for x, y, s in put: S += place(life(built(r, st), r, 1, .42/s, 4, int(r.integers(4, 26)), ), x, y, s*.86)
    go("e08-wall", S, (220, 170), 38, pen=.17)
if __name__ == "__main__":
    for n in sys.argv[1:]: t = time.time(); globals()[n](); print(n, round(time.time()-t, 1))
