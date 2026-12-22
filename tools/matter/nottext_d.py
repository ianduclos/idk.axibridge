from nottext_wind import *
from nottext_b import knead
from nottext_c import handled
import time
def part(r):
    k = r.integers(6); u = r.uniform; a = u(-40, 40)
    if k == 0: P = box(-.5, -.13, .5, .13)
    elif k == 1: P = Point(0, 0).buffer(.36, quad_segs=9).difference(Point(u(-.1, .1), .05).buffer(u(.1, .2), quad_segs=7))
    elif k == 2: P = Polygon([(-.4, .3), (u(-.2, .3), -.4), (.5, .1), (.3, .35)])
    elif k == 3: P = Point(0, 0).buffer(.4, quad_segs=9).difference(box(-1, u(-.05, .1), 1, 1))
    elif k == 4: P = box(-.35, -.3, .35, .3).difference(box(-.12, -.05, .1, .5))
    else: P = Polygon([(-.55, -.1), (.1, -.3), (.55, -.05), (.5, .12), (.1, .02), (-.5, .16)])
    return af.rotate(P, a, origin=(0, 0))
def built(r, stock, n=None, spread=.55):
    """a body put together from a small stock of parts, so that a page of them shares its pieces"""
    n = n or int(r.integers(2, 5)); P = None
    for i in range(n):
        q = af.scale(stock[int(len(stock)*r.random()**1.6)], *([r.uniform(.8, 1.7)]*2)); q = af.rotate(q, r.choice([0, 0, 90, 180, 35, -55])+r.normal(0, 6), origin=(0, 0)); m = None
        if P is None: P = q; continue
        e = P.exterior.interpolate(r.random(), normalized=True); c = q.centroid; q2 = af.translate(q, e.x-c.x+r.normal(0, .1), e.y-c.y+r.normal(0, .1))
        P = P.difference(q2) if r.random() < .22 and i > 1 else P.union(q2); P = big(P.buffer(0))
    P = big(P.buffer(-.015).buffer(.015)); c = P.centroid; P = af.translate(P, -c.x, -c.y); L = np.hypot(*np.array(P.exterior.coords).T).max(); return af.scale(P, 1/L, 1/L, origin=(0, 0))
def pose(S, q): return place(S, q[0], q[1], 1, q[2])
def life(P, r, gens=2, d=.03, n=6, push=30, far=.35, turn=.5, **kw):
    """wound where it lies, pushed somewhere else, wound again. everything it left stays."""
    q = np.zeros(3); S = []; W = []
    for g in range(gens):
        S += pose(wind(P, r, n, d=d, fine=[.45, .8, 1, 1.4], **kw), q); to = np.r_[r.normal(0, far, 2), r.normal(0, turn)]
        T, ps = handled(P, r, push); S += pose(T, q); e = ps[-1]; w = np.array([e[0]/15, e[1]/15]); q2 = q.copy(); q = np.r_[rot(w[None], q2[2])[0]+q2[:2], q2[2]+e[2]]+to*(g < gens-1)
    return S
def one(name, seed, gens, d, n, push, s=62, pen=.3, k=None, **kw):
    r = np.random.default_rng(seed); st = [part(r) for _ in range(5)]; P = built(r, st, k); go(name, place(life(P, r, gens, d, n, push, **kw), 110, 105, s), (220, 210), seed, pen=pen, gens=gens)
def d1(): one("d01-one-a", 21, 1, .013, 14, 90, 74, k=4)
def d2(): one("d02-one-gens", 22, 3, .016, 8, 45, 66, k=4)
def d3(): one("d03-one-gens", 23, 6, .02, 5, 22, 60, far=.16, turn=.25, k=3)
def d4():   # a set sharing five parts, unequal sizes, placed as they were put down
    r = np.random.default_rng(24); st = [part(r) for _ in range(4)]; S = []; put = []
    for i in range(400):
        s = r.choice([9, 14, 24], p=[.45, .4, .15]) if len(put) > 2 else 30; x, y = r.uniform([s+8, s+8], [292-s, 210-s])
        if any(math.hypot(x-a, y-b) < (s+c)*1.03 for a, b, c in put): continue
        put.append((x, y, s)); S += place(life(built(r, st), r, 1, .5/s, 6, int(r.integers(6, 60))), x, y, s*.86)
        if len(put) > 34: break
    go("d04-set", S, (300, 218), 24, pen=.26)
def d5():   # rows of small ones
    r = np.random.default_rng(25); st = [part(r) for _ in range(6)]; S = []; y = 20
    while y < 200:
        x = 18+r.exponential(5)
        while x < 280:
            s = r.choice([5, 6.5, 9], p=[.4, .4, .2]); S += place(life(built(r, st), r, 1, .42/s, 4, int(r.integers(4, 34))), x+s, y, s*.92); x += s*2.1+1.5+(r.exponential(20) if r.random() < .14 else 0)
        y += 21
    go("d05-rows", S, (300, 218), 25, pen=.2)
def d6():   # soft: kneaded, then wound, then kneaded on from there
    r = np.random.default_rng(26); S = []
    for i in range(6):
        P = built(r, [part(r) for _ in range(3)]); T, sn = knead(P, r, 26, gap=.06, deep=.35, wide=.22, fav=2); Q = big(Polygon(sn[-1]).buffer(0)); S += place([soft(T[len(T)//2:], .7)]+wind(Q, r, 9, d=.03, fine=[.5, 1, 1.4], round_=1, flat=.4), 48+82*(i % 3), 46+80*(i//3), 30)
    go("d06-soft-wound", S, (260, 172), 26, pen=.28)
def d7():   # tied: two bodies pushed together, and thread that treats them as one
    r = np.random.default_rng(27); S = []; st = [part(r) for _ in range(4)]
    for i in range(3):
        A, B = built(r, st, 2), built(r, st, 3); S += place(life(A, r, 1, .03, 5, 26), 55+95*i, 45, 26)+place(life(B, r, 1, .03, 5, 26), 66+95*i, 88, 28)
        U = unary_union([af.translate(af.scale(A, 26, 26, origin=(0, 0)), 0, -21), af.translate(af.scale(B, 28, 28, origin=(0, 0)), 11, 22)]).convex_hull; U = af.scale(U, 1/40, 1/40, origin=(0, 0)); th = r.uniform(0, 3); S += place(wind(U, r, 3, d=.012, turns=(9, 16), tips=.5), 55+95*i, 66, 40)
    go("d07-tied", S, (300, 132), 27, pen=.28)
if __name__ == "__main__":
    for n in sys.argv[1:]: t = time.time(); globals()[n](); print(n, round(time.time()-t, 1))
