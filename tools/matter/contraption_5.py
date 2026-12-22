"""Detours: brackets as a slowly changing series, a heap of grown bones, rooms inside rooms, one machine loaded more each time."""
from contraption_4 import *
import contraption_gen as G
from contraption_gen import tidy

def cells(seed, nx, ny, c, fn, S, w=.3):
    o = []; mx, my = (S[0] - nx * c) / 2, (S[1] - ny * c) / 2
    for i in range(nx * ny):
        for s in fn(i / (nx * ny - 1), i): o.append({**s, "p": s["p"] + [mx + (i % nx) * c, my + (i // nx) * c]})
    return o
def g1(seed=51, name="g1-one-load-moves", nx=10, ny=7, S=(300, 218), c=28., two=False):
    """Seventy brackets. Between one and the next, the load has moved a little. Nothing else."""
    r = R(seed); path = smooth(np.c_[r.uniform(4, c - 4, 6), r.uniform(4, c - 8, 6)], 40); fx = [(r.uniform(2, c / 2), c - 2), (r.uniform(c / 2, c - 2), c - 2), (2, r.uniform(3, c / 2))]; hole = Point(r.uniform(8, c - 8), r.uniform(8, c - 8)).buffer(r.uniform(2.5, 4.5)); d = r.uniform(0, 2 * pi)
    def one(u, i):
        p = path[int(u * (len(path) - 1))]; a = d + 5 * u; so = unary_union([Point(*p).buffer(1.5)] + [Point(*f).buffer(1.2) for f in fx]).intersection(Polygon(G.box(c / 2, c / 2, c - 1, c - 1)))
        g = growpart((c, c), hole, so, fx, [(tuple(p), (np.cos(a), np.sin(a)))], .3, cell=.7, it=22, rad=1.3); B = Board()
        for h in getattr(g, "geoms", [g]): [B.line(np.array(k.coords), 0, .3) for k in [h.exterior, *h.interiors] if Polygon(k).area > .8]
        B.line(np.array(Point(*p).buffer(.6).exterior.coords), 1, .25); return B.flat()
    return name, cells(seed, nx, ny, c, one, S), S

def g2(seed=52, name="g2-ossuary", S=(218, 300), n=11):
    """Grown brackets thrown on a heap once their job is gone; the hatching is the new job."""
    r = R(seed); bones = []
    for i in range(n):
        q = r.uniform(55, 95); lo = [((r.uniform(8, q - 8), r.uniform(6, q * .5)), (r.normal(0, .6), 1)) for _ in range(r.integers(1, 4))]; fx = [(r.uniform(5, q - 5), q - 4) for _ in range(2)] + [(4, r.uniform(9, q))]
        so = unary_union([Point(*p).buffer(4) for p, _ in lo] + [Point(*p).buffer(3.4) for p in fx]); g = growpart((q, q), Point(*r.uniform(15, q - 15, 2)).buffer(q * .16), so, fx, lo, r.uniform(.14, .3), cell=1.8, it=22); t = tidy(g)
        if t: bones.append(max(t, key=lambda h: h.area))
    W = World(.05); W.stiff(G.box(S[0] / 2, S[1] - 8, S[0] - 24, 6), fixed=True); fr = [None]
    for i, b in enumerate(bones): b = translate(rotate(b, r.uniform(0, 360)), *(np.array([S[0] / 2 + r.normal(0, 22), S[1] - 50 - 62 * i]) - np.array(b.centroid.coords[0]))); W.stiff(np.array(b.exterior.coords)[:-1], m=4); fr.append(b)
    X0 = [x.copy() for x in W.x]; W.run(1500, sub=5, fr=.6); B = Board(); out = [poly(W.x[0])]
    for b, a, z in zip(fr[1:], X0[1:], W.x[1:]):
        c0, c1 = a.mean(0), z.mean(0); u, v = a - c0, z - c1; th = np.arctan2((u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]).sum(), (u * v).sum()); out.append(translate(rotate(b, th, origin=tuple(c0), use_radians=True), *(c1 - c0)))
    for b in out: geo(B, b, 0, .4)
    U = unary_union([b.buffer(.9) for b in out]); U = max(getattr(U, "geoms", [U]), key=lambda h: h.area); inn = unary_union([b.buffer(-.7) for b in out])
    for l in stress2(r, U, S, [np.array([30, S[1] - 6.]), np.array([S[0] - 30, S[1] - 6.])] + [np.array(b.exterior.coords)[np.argmin(np.array(b.exterior.coords)[:, 1])] for b in out[1:]], sep=1.8, nl=1):
        for q in lines(LineString(l).intersection(inn)): B.line(q, 0, .18)
    return name, B.flat(), S

def g3(seed=53, name="g3-rooms-deep", S=(300, 300), gens=6):
    """Rooms for rooms, six deep; the walls are filled with the load they carry."""
    r = R(seed); g = G.lever(r, 46, False)[0]; gs = [g]
    for k in range(gens):
        x0, y0, x1, y1 = g.bounds; piv = (r.uniform(x0, x1), r.uniform(y0, y1)); am = r.uniform(.4, 1.6) / (1 + .7 * k); dr = r.normal(0, (x1 - x0) * .16, 2)
        q = unary_union([translate(rotate(g, am * u, origin=piv, use_radians=True), *(dr * u * abs(u))) for u in np.linspace(-.5, .5, 25)]).buffer(1); q = Polygon(biggest_(q).exterior); gs.append(q); g = Polygon(biggest_(q.buffer(r.uniform(2, 9), join_style=2, mitre_limit=2)).exterior); gs.append(g)
    f = frame_poly(g, S, 10); gs = [f(h) for h in gs]; B = Board()
    for i, h in enumerate(gs): geo(B, h, 0, .45 if i == 0 else .32)
    for i in range(1, len(gs), 2):
        w = gs[i + 1].difference(gs[i]); w = biggest_(w); b = w.bounds; mid = [np.array(w.exterior.coords)[j] for j in r.integers(0, len(w.exterior.coords), 4)]
        for l in stress2(r, w, S, mid, sep=1.7, nl=1):
            for q in lines(LineString(l).intersection(w)): B.line(q, 0, .17)
    return name, B.flat(), S
def biggest_(g): return max(getattr(g, "geoms", [g]), key=lambda h: h.area)

def g4(seed=20, name="g4-more-each-time", S=(300, 218), n=8, **kw):
    """One machine, eight times, with more let go on it each time."""
    memo = {}; real = G.growpart
    G.growpart = lambda *a, **k: memo.setdefault("g", None) or memo.update(g=real(*a, **k)) or memo["g"]
    o = []; kw = dict(dict(feed="line", levers=3, format="tall", case="none", flesh="none", repairs=2, bladders=0, absent="nothing"), **kw)
    for i in range(n):
        st, z = G.generate(seed, amount=.02 + .75 * i / (n - 1), **kw); k = 101 / 300
        for s in st: o.append({**s, "p": s["p"] * k + [3 + (i % 4) * 74, 5 + (i // 4) * 106], "w": .25 if s["w"] > .3 else .18})
    G.growpart = real; return name, o, S

if __name__ == "__main__":
    for n in sys.argv[1:]:
        t0 = time.time()
        try: f = globals()[n]; m, s, z = f(); print(m, len(s), round(time.time() - t0, 1), flush=True); ink.save(T, m, s, z, seed=f.__defaults__[0], params={"doc": f.__doc__})
        except Exception as e: import traceback; traceback.print_exc()
