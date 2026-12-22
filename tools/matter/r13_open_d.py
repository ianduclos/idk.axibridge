from r13_open_c import *
from shapely.geometry import Polygon, LineString
def d1():
    "there and back, the way back a little wrong"
    W, H = 900, 640; n = 60; q = [z * 900 / 700 for z in wander(n, 700, 498, 26, 7, 11, 22)]; r = np.random.default_rng(5); P = Pegs(q[0], (0, -1, W, H + 1)); ruled(P, 1); P.path(q[1:]); print("out", P.total())
    back = [z + r.normal(0, 3.2, z.shape) for z in q[-2:0:-1]] + [q[0] + r.normal(0, .01, q[0].shape)]; P.path(back); print("back", P.total())
    return finish(P, W, H, 1.6, .5, 1.5, (INK,), "d1")
def fill(g, w, ang, c, gap=.8):
    "Parallel passes of one pen inside an area, and once round its edge."
    import shapely.affinity as af
    o = []; h = af.rotate(g.buffer(-w / 2), -np.degrees(ang), origin=(0, 0))
    for y in np.arange(h.bounds[1], h.bounds[3], w * gap) if not h.is_empty else []:
        x = h.intersection(LineString([(h.bounds[0] - 1, y), (h.bounds[2] + 1, y)]))
        for l in getattr(x, "geoms", [x]):
            if l.geom_type == "LineString" and l.length > .3: o.append(A(af.rotate(l, np.degrees(ang), origin=(0, 0)).coords))
    run_ = []                                                    # neighbouring passes joined end to end: far fewer lifts
    for x in o:
        for c_ in run_[-12:]:
            z = x if np.hypot(*(c_[-1] - x[0])) < np.hypot(*(c_[-1] - x[-1])) else x[::-1]
            if np.hypot(*(c_[-1] - z[0])) < 2.2 * w: c_.extend(z); break
        else: run_.append(list(x))
    o = [A(x) for x in run_]
    for p in getattr(g.buffer(-w / 2), "geoms", [g.buffer(-w / 2)]):
        if not p.is_empty: o += [A(p.exterior.coords)] + [A(i.coords) for i in p.interiors]
    return [dict(p=x, w=w, c=c) for x in o]
def d2():
    "territories: each colour a country round two or three pegs, stirred. Countries stay whole and never overlap."
    W, H = 700, 900; n = 26; q = wander(n, W, H, 60, 11, 21, 90); P = Pegs(q[0], (-50, -50, W + 50, H + 50)); used = set(); r = np.random.default_rng(2)
    for s in range(n):
        if s in used: continue
        g = {s}
        for _ in range(2):
            c = [(np.hypot(*(P.p[a] - P.p[b])), b if a in g else a) for a, b in P.edges() if (a in g) != (b in g) and max(a, b) < n and not ({a, b} - g) & used]
            if c: g.add(min(c)[1])
        if len(g) > 1: used |= g; P.loop(g)
    i = stir(P, q[1:], 620); print("step", i, "countries", P.k, P.total(), [P.total(k) for k in range(P.k)])
    L = lay(P, 5.5, 5); print(P.info, crossings(L)); S = []; cols = (INK, RED, BLUE, YELLOW, INK, GREEN, ORANGE, INK, CYAN)
    for k, z in L:
        g = Polygon(soften(z)).buffer(0); S += fill(g, 1., r.uniform(0, 3), cols[k % len(cols)])
    print(passes(S, (W, H)), ink_time(S)); look("d2", S, (W, H)); return S, (W, H)
def d3():
    "one tangle, and the same tangle after two pegs were pulled out"
    W, H = 900, 640; k = 900 / 700; q = [z * k for z in wander(30, 700, 498, 60, 9, 8, 30)]; P = Pegs(q[0], (0, -1, W, H + 1)); ruled(P, 1); print(stir(P, q[1:], 5000), P.total()); L = lay(P, 1.6, 2, ends=(6, H - 6)); deg = {j: sum(sum(w) for e, w in P.w.items() if j in e) for j in range(P.n)}
    gone = sorted(deg, key=deg.get)[-3:]; Q = without(P, L, gone); print("pulled", gone, "before", P.total(), "after", Q.total(), "bad triangles", sum(1 for t in Q.tris() for x in [[sum(Q.w[key(t[i], t[(i + 1) % 3])]) for i in range(3)]] if sum(x) % 2 or 2 * max(x) > sum(x)))
    a, _ = finish(P, W, H, 1.6, .4, 2, (YELLOW,), "d3-before"); b, _ = finish(Q, W, H, 1.6, .5, 2, (INK,), "d3-after"); look("d3", a + b, (W, H)); return a + b, (W, H)
def s2(): put("n02-there-and-nearly-back", *d1(), "Sixty pegs walk over ruled paper and then walk home again, but every step home is a few millimetres off; most of the lines come back straight and two places cannot be undone.")
def s3(): put("n03-three-pegs-pulled-out", *d3(), "Yellow is a finished tangle, black is the same lines after the three busiest pegs were pulled out and everything only they had held fell straight.")
def s4(): put("n04-an-old-drawing-as-a-score", *c4(0), "Each of the 29 strokes of an older drawing (run-past 21) became the walk of one peg over ruled paper; the old drawing itself is not shown, only what it did.")
def s5(): put("n05-what-was-sworn-as-a-score", *c4(1), "Another old drawing walked as a score, forty pegs at once; it hardly stirs the sheet but drags its lines from one side to the other.")
def s6(): put("n06-asleep-in-one-nest", *c2(), "Five young storks on 24 June 2015, three of them asleep in one nest: almost all of this was wound by the error of their GPS while they lay still.")
if __name__ == "__main__":
    for a in sys.argv[1:]: globals()[a]()
