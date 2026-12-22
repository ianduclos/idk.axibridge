"""Crossings: feed + stages, load through a whole heap, rooms for rooms, growth in a carved room."""
from contraption_2 import *
from contraption_2 import odd, stress
import time

def frame_poly(g, S, m=22):
    from shapely.affinity import affine_transform
    x0, y0, x1, y1 = g.bounds; k = min((S[0] - 2 * m) / (x1 - x0), (S[1] - 2 * m) / (y1 - y0)); return lambda h: affine_transform(h, [k, 0, 0, k, S[0] / 2 - k * (x0 + x1) / 2, S[1] / 2 - k * (y0 + y1) / 2])
def geo(B, g, z=0, w=.35, c=None):
    for h in getattr(g, "geoms", [g]):
        if h.geom_type == "Polygon": [B.line(np.array(k.coords), z, w, c) for k in [h.exterior, *h.interiors]]

def c01(seed=21, name="c01-gut-room", cycles=60, gr=1.035, S=(300, 218)):
    """The room an arm needs, with the arm still in it, and something growing there."""
    r = R(seed); part = odd(r, 62); Tn = []
    for i in range(40): u = i / 39; Tn.append(rot(part + [16, 0], 2.6 * u + .6 * np.sin(5 * u)) + [80 + 130 * u, 110 + 30 * np.sin(3.3 * u)])
    room = unary_union([poly(t).buffer(3) for t in Tn]); f = frame_poly(room.buffer(6), S, 14); room = f(room); arm = f(poly(Tn[6])); inn = max(getattr(room, "geoms", [room]), key=lambda h: h.area)
    W = World(0); W.stiff(np.array(inn.exterior.coords)[:-1], fixed=True); W.b[0] = (*W.b[0][:2], False, .5)
    A = W.stiff(np.array(arm.exterior.coords)[:-1], m=30); from shapely.ops import polylabel
    c = polylabel(inn.difference(arm.buffer(4)), 1); q = W.soft(np.c_[8 * np.cos(np.linspace(0, 2 * pi, 30)[:-1]), 8 * np.sin(np.linspace(0, 2 * pi, 30)[:-1])] + [c.x, c.y], d=.7, k=0, bend=.25, th=.7); W.selfs[2] = 2.4; W.sg = 5
    # re-seed the skin finer as it grows
    for i in range(cycles):
        W.run(12, sub=4, damp=.85); x = W.x[2]; L = np.hypot(*(np.roll(x, -1, 0) - x).T).sum()
        if L / len(x) > 1.6: regrow(W, 2, 1.0, 2.4)
        n = W.b[2][1] - W.b[2][0]; W.grow(slice(*W.b[2][:2]), 1 + (gr - 1) * r.uniform(.2, 1.8, n))
        if L > 4200: break
    W.run(60, sub=5, damp=.85); B = Board(); geo(B, inn, 1, .45); geo(B, inn.buffer(3.2, join_style=2), 1, .3); B.body(W.x[1], 2, .5); B.line(smooth(W.x[2], 2, True), 0, .28); return name, B.flat(), S
def regrow(W, b, d, sf):
    """Last body only: resample its skin so the folds stay fine."""
    s, e = W.b[b][:2]; p = rs(W.x[b], d, True); s = W.b[b][0]; W.x.pop(); W.w.pop(); W.G.pop(); W.b.pop(); W.n = s; W.d = [t for t in W.d if t[0] < s]; W.a = [t for t in W.a if t[0] < s]; W.soft(p, d=d, k=0, bend=.25, th=.7); W.rx = None

def c02(seed=22, name="c02-feed", S=(218, 300), N=900, steps=2600):
    """One line is paid out at the top. It must pass a hopper, a ledge and a slot."""
    r = R(seed); W = World(.06); parts = [np.array([[30, 70], [62, 70], [98, 118], [98, 140], [90, 140], [90, 121], [58, 78], [30, 78]]), np.array([[188, 70], [156, 70], [116, 118], [116, 134], [124, 134], [124, 121], [160, 78], [188, 78]]),
        box(120, 190, 70, 6, -.28), box(66, 226, 66, 6, .3), box(109, 288, 200, 7)]
    for p in parts: W.stiff(p, fixed=True)
    n = np.arange(N); p = np.c_[107 + .4 * np.sin(n * .3), 40 - n * 1.5][::-1]; W.rope(p, d=1.5, bend=.45, th=.35); W.selfs[len(parts)] = 1.9; W.sg = 5; W.run(steps, sub=4, fr=.35, damp=.98); B = Board()
    for x in W.x[:-1]: B.body(x, 2, .45)
    for x in (95, 120): B.body(box(x, 12, 15, 16), 2, .45)
    l = W.x[-1]; l = l[l[:, 1] > 3]; B.line(smooth(l, 2), 0, .32); return name, B.flat(), S

def heap(seed, n, S, soft=0, big=(30, 66)):
    r = R(seed); W = World(.05); W.stiff(box(S[0] / 2, S[1] - 14, S[0] - 40, 8), fixed=True); kind = [2]
    for i in range(n):
        x, y = S[0] / 2 + r.normal(0, S[0] * .13), S[1] - 50 - i * 34
        if r.random() < soft: W.soft(blob(r, r.uniform(11, 20), r.uniform(10, 18)) + [x, y], stretch=.3, m=1.5); kind.append(1)
        else: W.stiff(rot(odd(r, r.uniform(*big)), r.uniform(0, 6)) + [x, y], m=4); kind.append(0)
    W.run(1100, sub=5, fr=.6, damp=.985); return r, W, kind
def c03(seed=23, name="c03-heap-load", S=(218, 300), n=9, soft=.0):
    """Odd parts dropped in a heap; the hatching is the weight finding its way to the floor."""
    r, W, kind = heap(seed, n, S, soft); g = unary_union([poly(x).buffer(.9) for x in W.x]); g = max(getattr(g, "geoms", [g]), key=lambda h: h.area)
    top = [np.array([S[0] * .25, S[1] - 12]), np.array([S[0] * .75, S[1] - 12])] + [x[np.argmin(x[:, 1])] for x in W.x[1:]]
    sts = stress2(r, g, S, top); B = Board(); U = unary_union([poly(x).buffer(-.3) for x, k in zip(W.x, kind) if k != 1])
    for st in sts:
        for l in lines(LineString(st).intersection(U)): B.line(l, 0, .2)
    for x in W.x: B.line(close(x), 0, .45)
    return name, B.flat(), S
def stress2(r, g, S, sites, sep=2.0, nl=2):
    """stress(), but the shape stays where it is and only the lines come back."""
    import contraption_2 as c2; keep = c2.unary_union; x0, y0, x1, y1 = g.bounds
    n, st, _ = stress_raw(r, g, S, sites, sep, nl); return st
def stress_raw(r, g, S, sites, sep, nl):
    import inspect, contraption_2 as c2, re
    if not hasattr(c2, "_raw"):
        src = inspect.getsource(c2.stress).replace("def stress(", "def _raw(").replace("S[0] / 2 - k * (x0 + x1) / 2, S[1] / 2 - k * (y0 + y1) / 2", "0, 0").replace("k = min((S[0] - 50) / (x1 - x0), (S[1] - 40) / (y1 - y0))", "k = 1.0").replace('return name, B.flat(), S', 'return name, only, S').replace("B.line(l[::2], 0, w if fam == 0 else w * .8)", "only.append(l[::2])").replace("    B = Board()\n", "    B = Board(); only = []\n", 1); exec(src, c2.__dict__)
    return c2._raw(r, g, "x", S, nl, sep, sites)

def c04(seed=7, name="c04-torn", dp=.42, k=4):
    """The strap that tears: straps drawn far too tight, on purpose this time."""
    r = R(seed); L = Lump(r, 58, o=(-15, 0, 0), sq=(1.3, 1, .9), amp=.3); S = Scene(view(.6, -.4), k=6)
    for i in range(k): L.strap([r.normal(0, .5), 1, r.normal(0, .5)], -36 + 72 * i / (k - 1), 5, dp)
    S.surf(L.grid(140, 260), cv=True)
    for i in range(3):
        d = np.array([1, -.7 + .7 * i, .35]); d /= np.linalg.norm(d); a = L.at(d); n = L.nrm(d); S.surf(tube(bez3(a - n * 3, n * 50, np.array([112., 60 - 34 * i, -30]), np.array([-20, -50, 60]), 120), 4), cv=True)
    return name, S.flat(), (300, 218)

def c05(seed=25, name="c05-rooms", S=(300, 300), gens=4):
    """An arm needs a room to swing in. The room must swing too, so it needs a room."""
    r = R(seed); g = poly(odd(r, 40)); B = Board(); gs = [g]; prev = None
    for k in range(gens):
        x0, y0, x1, y1 = g.bounds; piv = np.array([r.uniform(x0, x1), r.choice([y0, y1])]); am = r.uniform(.5, 1.5) / (1 + .5 * k); dr = r.normal(0, (x1 - x0) * .25, 2); from shapely.affinity import rotate, translate
        g = unary_union([translate(rotate(g, am * u, origin=tuple(piv), use_radians=True), *(dr * u * u)) for u in np.linspace(-.5, .5, 25)]).buffer(1.2); g = unary_union([Polygon(h.exterior) for h in getattr(g, "geoms", [g])]); gs.append(g)
    f = frame_poly(g, S)
    for i, h in enumerate(gs): geo(B, f(h), 0, .5 if i == 0 else .32)
    for i in range(1, len(gs) - 1, 2):
        for l in hatch(f(gs[i + 1]).difference(f(gs[i]).buffer(.5)), .5 + i, 2.2): B.line(l, 0, .18)
    return name, B.flat(), S

def c06(seed=26, name="c06-many-eyes", S=(300, 218), n=26):
    """One closed wire and twenty-six holders, all slightly wrong."""
    r = R(seed); W = World(0); E = []; t = np.linspace(0, 2 * pi, n, endpoint=False)
    for i in range(n): a = t[i]; q = np.array([150 + (95 if i % 2 else 45) * np.cos(a), 109 + (78 if i % 2 else 34) * np.sin(a)]) + r.normal(0, 7, 2); E.append((q, r.uniform(0, pi)))
    p = []
    for q, a in E: u = np.array([np.cos(a), np.sin(a)]) * 3.5; p += [q - u, q + u]
    q = smooth(np.array(p), 16, True); q = np.r_[q, q[:1]]; w = W.rope(q, d=1.8, bend=.4, th=-1, slack=1.12)
    for a in p: W.pin(W.near(w, a))
    W.run(500, sub=5, damp=.95); B = Board(); B.line(smooth(W.x[0], 3), 0, .32)
    for (q, a) in E:
        B.body(box(*q, 8, 4.5, a), 2, .35); d = (q - [150, 109]); d = d / np.hypot(*d); e = q + d * r.uniform(12, 34); B.line(np.array([q, e]), -1, .28)
        B.body(rot(odd(r, 9), r.uniform(0, 6)) + e, 1, .35)
    return name, B.flat(), S

if __name__ == "__main__":
    for n in sys.argv[1:]:
        t0 = time.time()
        try: f = globals()[n]; m, s, z = f(); print(m, len(s), round(time.time() - t0, 1), flush=True); ink.save(T, m, s, z, seed=f.__defaults__[0], params={"doc": f.__doc__})
        except Exception as e: import traceback; traceback.print_exc()
