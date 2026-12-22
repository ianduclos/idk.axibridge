"""Parts grown from need: brackets that grow around what must not be touched, levers tipped by what lands on them."""
from contraption_3 import *
from contraption_3 import odd, frame_poly, geo, stress2
from shapely.affinity import rotate, translate, scale
from shapely.geometry import Point

def d01(seed=31, S=(300, 218)):
    """One grown bracket, bare: three bosses held off two walls, two rooms to avoid."""
    r = R(seed); v = unary_union([Point(120, 90).buffer(34), Polygon(box(205, 130, 50, 60, .4))]); lo = [((70, 60), (0, 1)), ((165, 160), (.5, 1)), ((250, 60), (-.3, 1))]
    so = unary_union([Point(p).buffer(5) for p, _ in lo]); g = growpart(S, v, so, [(10, 190), (10, 120), (290, 200)], lo, .2); B = Board(); geo(B, g, 0, .4); geo(B, v, 0, .25)
    for p, _ in lo: geo(B, Point(p).buffer(2.4), 0, .35)
    return "d01-grown", B.flat(), S

def lever(r, s):
    """A long unequal arm: a paddle, a neck, a counterweight. Pivot at 0,0."""
    L, M = s * r.uniform(.7, 1.1), s * r.uniform(.25, .55); w = s * r.uniform(.05, .09); sg = r.choice([-1, 1])
    g = LineString([(-M, 0), (0, 0), (L * .6, r.uniform(-.1, .1) * s), (L, r.uniform(-.15, .05) * s)]).buffer(w / 2 + .6, cap_style=2)
    k = r.integers(4); e = (-M, 0)
    if k == 0: g = g.union(translate(poly(odd(r, s * .34)), *e))
    elif k == 1: g = g.union(translate(poly(smooth(blob(r, s * .17, s * .13, .5, 9), 8, True)), *e))
    elif k == 2: g = g.union(Polygon([(-M, -w), (-M - s * .2, s * .2), (-M + s * .02, s * .26), (-M + s * .05, 0)]))
    else: g = g.union(LineString([(-M, 0), (-M - s * .05, s * .3)]).buffer(w)).union(Point(-M - s * .05, s * .32).buffer(s * .09))
    c = LineString([(L * .55, 0), (L * .75, 0), (L, 0), (L * 1.12, -s * r.uniform(.08, .28))]).buffer(1.6, cap_style=2); g = g.union(translate(c, 0, -s * .04)).union(Point(0, 0).buffer(w * .9 + 1.5)).buffer(.6).buffer(-.6)
    if hasattr(g, "geoms"): g = max(g.geoms, key=lambda h: h.area)
    g = Polygon(g.exterior); return rotate(g if sg > 0 else Polygon([(-x, y) for x, y in g.exterior.coords]), r.uniform(-.25, .25), origin=(0, 0), use_radians=True)

def apparatus(seed, name, S=(218, 300), nl=4, N=900, steps=2600, vol=.17, load=True, paste=True, sz=(48, 82), bw=.42, fixn=5, out=None):
    """Levers at random; each needs its room; a frame grows to hold the pivots without entering the rooms; then the line is let go."""
    r = R(seed); W = World(.05); piv, rooms, arms = [], [], []
    for _ in range(400):
        if len(piv) == nl: break
        g = lever(r, r.uniform(*sz)); p = np.array([r.uniform(.2, .8) * S[0], r.uniform(.24, .84) * S[1]]); a0 = r.uniform(.25, .7)
        rm = unary_union([translate(rotate(g, u, origin=(0, 0), use_radians=True), *p) for u in np.linspace(-a0, a0, 15)]).buffer(1.5); rm = Polygon(rm.exterior)
        b = rm.bounds
        if b[0] < 8 or b[1] < 34 or b[2] > S[0] - 8 or b[3] > S[1] - 14 or any(rm.intersects(q.buffer(4)) for q in rooms): continue
        piv.append(p); rooms.append(rm); arms.append(translate(g, *p))
    x = float(np.mean([piv[0][0], piv[-1][0]])) if out is None else out; x = np.clip(r.normal(arms[int(np.argmin([p[1] for p in piv]))].centroid.x, 12), 30, S[0] - 30) if out is None else x
    ways = [LineString([(x, 0), (x, S[1] * .55)]).buffer(9)] if paste else []; bosses = [Point(*p).buffer(5) for p in piv] + [Polygon(box(x - 13, 13, 11, 18)), Polygon(box(x + 13, 13, 11, 18))][:2 if paste else 0]
    fix = [(r.uniform(12, S[0] - 12), S[1] - 6) for _ in range(fixn - 2)] + [(6, r.uniform(.2, .8) * S[1]), (S[0] - 6, r.uniform(.2, .8) * S[1])]; so = unary_union(bosses + [Point(*f).buffer(5) for f in fix]).intersection(Polygon([(2, 2), (S[0] - 2, 2), (S[0] - 2, S[1] - 2), (2, S[1] - 2)]))
    vd = unary_union(rooms + ways); lo = [(p, (r.normal(0, .35), 1)) for p in piv] + ([((x - 13, 13), (-.2, .5)), ((x + 13, 13), (.2, .5))] if paste else [])
    g = growpart(S, vd, so, fix, lo, vol, cell=2 if S[0] * S[1] < 70000 else 2.4); gs = [h for h in getattr(g, "geoms", [g]) if h.area > 20]
    # physics: the frame's skin is still, the levers turn on their pivots
    behind = [h for h in gs]
    fr = [np.array(h.exterior.coords)[:-1] for h in gs]
    k0 = len(W.x); aq = []
    for a, p in zip(arms, piv): q = W.stiff(np.array(a.exterior.coords)[:-1], d=2.2, m=7, th=.35); W.pivot(q, p); aq.append(len(W.x) - 1)
    for a, p in zip(arms, piv): # stops at the ends of the swing
        b = a.bounds; W.stiff(box(b[0] + 5, b[3] + 13, 5, 5), fixed=True); W.stiff(box(b[2] - 5, b[3] + 13, 5, 5), fixed=True)
    W.stiff(box(S[0] / 2, S[1] - 3, S[0], 5), fixed=True)
    if paste:
        n = np.arange(N); W.rope(np.c_[x + .5 * np.sin(n * .31), 30 - n * 1.5][::-1], d=1.5, bend=.45, th=.35); W.selfs[len(W.x) - 1] = 1.9; W.sg = 5
    W.run(steps, sub=4, fr=.35, damp=.98)
    B = Board(); geo(B, g, 0, bw)
    if load:
        try:
            big = max(gs, key=lambda h: h.area)
            for l in stress2(r, big, S, [np.array(f) for f in fix[:2]] + [np.array(p) for p, _ in lo], sep=2.0, nl=1): B.line(l, -1, .18)
        except Exception as e: print("no load lines", e)
    for i, p in zip(aq, piv): B.body(W.x[i], 2, .42); geo(B, Point(*p).buffer(2.2), 3, .35)
    for k in range(len(piv)):
        for x_ in W.x[aq[-1] + 1 + 2 * k:aq[-1] + 3 + 2 * k]: B.body(x_, 1, .35)
    if paste: l = W.x[-1]; l = l[l[:, 1] > 2]; B.line(smooth(l, 2), 4, .3)
    return name, B.flat(), S

def d02(seed=32): return apparatus(seed, "d02-apparatus")
def d03(seed=33): return apparatus(seed, "d03-apparatus", S=(300, 218), nl=5, sz=(36, 62))
def d04(seed=34): return apparatus(seed, "d04-frame-only", paste=False, load=False, nl=5, sz=(40, 70), vol=.12)
if __name__ == "__main__":
    for n in sys.argv[1:]:
        t0 = time.time()
        try: f = globals()[n]; m, s, z = f(); print(m, len(s), round(time.time() - t0, 1), flush=True); ink.save(T, m, s, z, seed=f.__defaults__[0], params={"doc": f.__doc__})
        except Exception as e: import traceback; traceback.print_exc()
