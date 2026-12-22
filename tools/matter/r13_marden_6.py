"""An opening where the order can be read. Late joining, of loose ends only. Two sheets that are each other's study."""
from r13_marden_lib import *
from r13_marden_2 import roost
from r13_marden_3 import corner
def n10_the_open_place():
    "Six pens in a fixed order cover the sheet with whole strokes, each until the paper is as dark as its turn allows. One place is kept open: a stroke that would enter it is left out, not cut, and every later pen keeps farther off."
    W, H = 640, 760; r = np.random.default_rng(12); T = Tone(W, H); hole = Polygon(corner(W, H, (150, 210), (110, 330), 7, hug=90, most=9)).buffer(0); hole = __import__('shapely').affinity.translate(hole, 175, -70); hole = max(getattr(hole, "geoms", [hole]), key=lambda g: g.area); print("open place", round(hole.area / W / H, 2)); o = []
    from shapely.geometry import LineString
    for k, (c, w, t, want, L) in enumerate(((YELLOW, .8, .1, .3, (120, 480)), (ORANGE, .6, 1.45, .46, (60, 300)), (RED, .6, -.5, .58, (60, 260)), (MAGENTA, .5, .95, .68, (40, 180)), (BLUE, .5, -.95, .78, (40, 220)), (INK, .35, .02, .86, (30, 420)))):
        g = hole.buffer(-26 + 17 * k); shapely.prepare(g); a = [p for p in arm(W, H, .9 if k == 0 else .7, r, long=L, turn=t, lean=.05, sway=4.) if g.is_empty or not g.intersects(LineString(p))]; s = T.cover(a, want, w=w, c=c, k=1, least=70, slack=.07); o += s; print(c, len(a), "strokes kept; tone", round(T.look(3).mean(), 2))
    return o, (W, H)
def meet(a, da, b, db, far):
    "Two loose ends run on straight until they meet. Returns the corner, or None if they never do."
    M = A([da, -db]).T; q = np.linalg.det(M)
    if abs(q) < .12: return None
    t, u = np.linalg.solve(M, b - a); return a + da * t if 1 < t < far and 1 < u < far else None
def close_(P, far, r, most=9999, busy=None, inside=None):
    "Join loose ends two by two, nearest first; a join is each end going straight on, and one corner."
    E = [(i, e, p[0] if e == 0 else p[-1], (p[0] - p[min(4, len(p) - 1)]) if e == 0 else (p[-1] - p[max(0, len(p) - 5)])) for i, p in enumerate(P) for e in (0, 1)]; E = [(i, e, a, d / np.hypot(*d)) for i, e, a, d in E]; C = []
    for m in range(len(E)):
        for n in range(m):
            if E[m][0] != E[n][0]:
                c = meet(E[m][2], E[m][3], E[n][2], E[n][3], far)
                if c is not None and (inside is None or inside(c)): C.append((np.hypot(*(c - E[m][2])) + np.hypot(*(c - E[n][2])), m, n, c))
    C.sort(key=lambda x: x[0]); used = set(); par = list(range(len(P))); J = []
    def root(i):
        while par[i] != i: i = par[i]
        return i
    for L, m, n, c in C:
        if m in used or n in used or root(E[m][0]) == root(E[n][0]) or len(J) >= most: continue
        used |= {m, n}; par[root(E[m][0])] = root(E[n][0]); J.append(A([E[m][2], c, E[n][2]]))
    return J, 2 * len(P) - len(used), len({root(i) for i in range(len(P))})
def n11_joined_late():
    "Pins thrown down in three drifts, four hundred things that have nothing to do with each other. The second pass may touch loose ends only: each runs straight on until it meets another, and that makes a corner. Four hundred things become a few."
    W, H = 760, 560; r = np.random.default_rng(23); P = []; from shapely.geometry import LineString
    drift = [((150, 330), (95, 120), 1.25, .22), ((430, 170), (170, 60), .12, .3), ((610, 400), (90, 90), -.75, .16)]; G = []
    while len(P) < 400:
        k = r.choice(3, p=[.36, .34, .3]); c, sp, a, da = drift[k]; q = A(c) + r.normal(0, 1, 2) * sp; t = a + r.normal(0, da); L = np.exp(r.uniform(np.log(14), np.log(95))); d = A([np.cos(t), np.sin(t)]) * L / 2; l = A([q - d, q + d])
        if l.min() < 8 or l[:, 0].max() > W - 8 or l[:, 1].max() > H - 8: continue
        g = LineString(l)
        if any(g.distance(x) < 2.2 for x in G if x.bounds[0] - 3 < g.bounds[2] and g.bounds[0] < x.bounds[2] + 3): continue
        P.append(l); G.append(g)
    J, loose, n = close_(P, 260., r, inside=lambda c: 5 < c[0] < W - 5 and 5 < c[1] < H - 5); print("things", len(P), "joins", len(J), "loose ends left", loose, "bodies", n)
    return [dict(p=res(p, .5), w=2., c=INK) for p in P] + [dict(p=j, w=.8, c=BLUE) for j in J], (W, H)
def n12_each_others_study():
    "Two sheets on one table, a large and a small one, worked in turn with the same pens. Each time, a sheet is given what the other has and it lacks, by a hand that is a little off. They started as two different things."
    W, H = 780, 520; r = np.random.default_rng(9); a = (18., 18., 480., 484.); b = (520., 188., 242., 244.); k = b[2] / a[2]
    X = [corner(480, 484, (60, 60), (60, 330), 41, hug=40, most=34)]; Y = [p for p in roost(0, 7., 480, 484, .9, 12.)]; Y = [q["p"] for q in keep([dict(p=res(p, 1.), w=1, c=INK) for p in Y], lambda p: (p[:, 0] > 0) & (p[:, 0] < 480) & (p[:, 1] > 0) & (p[:, 1] < 484))]; Y = [p for p in Y if len(p) > 60][:26]
    S = [[(p, INK) for p in X], [(p, INK) for p in Y]]; turn_ = 0
    for c in (RED, BLUE, GREEN, ORANGE, INK):
        for me in (0, 1):
            mine = Wire([res(p, 1.) for p, _ in S[me]], 1.); new = []; tol = 7. if me == 0 else 10.
            th = r.normal(0, .035); sh = r.normal(0, 7, 2); R = A([[np.cos(th), np.sin(th)], [-np.sin(th), np.cos(th)]])
            for p, _ in S[1 - me]:
                q = res(p, 1.); m = mine.near(q)[0] > tol; e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0]))
                for u, v in zip(e[::2], e[1::2]):
                    if v - u > 16: z = (q[u:v] - 241) @ R * r.uniform(.97, 1.03) + 241 + sh; new.append((smooth(z, 2.5 if me == 0 else 6.), c))
            S[me] += new; print(c, "large" if me == 0 else "small", "took", len(new), round(sum(len(p) for p, _ in new) / 1000, 1), "m")
    o = []
    for i, (x, z) in enumerate(((a, 1.), (b, k))): o += keep([dict(p=res(p * z + [x[0], x[1]], .5), w=.8, c=c) for p, c in S[i]], lambda p, x=x: (p[:, 0] > x[0]) & (p[:, 0] < x[0] + x[2]) & (p[:, 1] > x[1]) & (p[:, 1] < x[1] + x[3]))
    return o, (W, H)
if __name__ == "__main__": run(globals())
