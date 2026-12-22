from nottext_e import *
from scipy.interpolate import CubicSpline
def smooth(S, d=.012):  # for big sizes: the finger's path without the corners of its 1 mm steps
    out = []
    for q in S:
        k = np.r_[True, np.hypot(*np.diff(q, axis=0).T) > 1e-4]; q = q[k]
        if len(q) < 4: out.append(q); continue
        u = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; out.append(CubicSpline(u, q)(np.linspace(0, u[-1], max(4, int(u[-1]/d)))))
    return out
def norm(Q):
    Q = big(Q.buffer(0)); c = Q.centroid; Q = af.translate(Q, -c.x, -c.y); L = np.hypot(*np.array(Q.exterior.coords).T).max(); return af.scale(Q, 1/L, 1/L, origin=(0, 0))
def f1():  # heap edge to edge, no outside
    r = np.random.default_rng(41); st = [part(r) for _ in range(5)]; S = []; W, H = 240, 180
    for i in range(150):
        s = 34*math.exp(-i/70)+7; x, y = r.uniform([0, 0], [W, H]); L = place(life(built(r, st), r, 1, .5/s, 6, int(r.integers(4, 26))), x, y, s, r.uniform(0, 6)); S = clip(S, hull_of(L, .4))+L
    go("f01-heap-field", clip(S, box(0, 0, W, H), True), (W, H), 41, pen=.22)
def strip(name, seed, n=34, s=21, dx=11.5, cover_=True, hand=(4, 14), mode="soft", W=None):  # one body changing along a strip, each state laid over the last
    r = np.random.default_rng(seed); P = built(r, [part(r) for _ in range(4)], 3); S = []; W = W or int(2*s+20+dx*(n-1))
    if mode == "soft": T, sn = knead(P, r, n*3, gap=.07, deep=.24, wide=.2, fav=3)
    th = 0
    for i in range(n):
        Q = P if i == 0 or mode != "soft" else norm(Polygon(sn[min(len(sn)-1, i*3)])); u = i/(n-1); th += r.normal(.05, .05)
        L = place(wind(Q, r, 5, d=.55/s, round_=u, **FN)+handled(Q, r, int(r.integers(*hand)))[0], s+10+i*dx, s+12+3*math.sin(i*.5), s, th); S = (clip(S, hull_of(L, .4)) if cover_ else S)+L
    go(name, S, (W, 2*s+26), seed, pen=.24)
def f2(): strip("f02-strip", 42)
def f3(): strip("f03-strip-clear", 43, 46, 26, 5.2, False, (2, 5))
def f4():  # the ground is wound; the bodies are only where it has been kept off
    r = np.random.default_rng(44); st = [part(r) for _ in range(5)]; W, H = 240, 180; g = box(-.5, -.375, .5, .375); S = place(wind(g, r, 40, d=.0052, turns=(10, 60), tips=.35, fine=[.6, 1, 1.5, 2.2], round_=1, flat=.35), W/2, H/2, W*1.03); put = []
    for i in range(500):
        s = r.uniform(11, 32); x, y = r.uniform([20, 20], [W-20, H-20])
        if any(math.hypot(x-a, y-b) < (s+c)*.95 for a, b, c in put) or len(put) > 13: continue
        put.append((x, y, s)); P = built(r, st); T, _ = handled(P, r, 18, gap=2.); S = clip(S, hull_of(place(T, x, y, s), .3))+place(T, x, y, s)
    go("f04-kept-off", clip(S, box(0, 0, W, H), True), (W, H), 44, pen=.22)
def f5():  # large thing made of small things, laid along its own handling
    r = np.random.default_rng(45); st = [part(r) for _ in range(5)]; P = built(r, st, 3); T, _ = handled(P, r, 9, gap=2.8); S = []; q = np.concatenate(T)*82+[110, 100]; u = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; x = 0
    while x < u[-1]:
        s = r.uniform(2.6, 7.5); c = np.array([np.interp(x, u, q[:, 0]), np.interp(x, u, q[:, 1])]); L = place(life(built(r, st), r, 1, .4/s, 3, int(r.integers(3, 14))), *c, s, r.uniform(0, 6)); S = clip(S, hull_of(L, .25))+L; x += s*1.75
    go("f05-made-of", S, (220, 200), 45, pen=.18)
def f6():  # wound where they were found, pushed into a row
    r = np.random.default_rng(46); st = [part(r) for _ in range(5)]; S = []; x = 24; hand = (290, 10); n = 0
    while x < 285:
        s = r.uniform(9, 17); P = built(r, st); a = np.array([np.clip(x+r.normal(0, 60), 25, 275), r.uniform(25, 125), r.uniform(-2.5, 2.5)]); t = Thing(af.scale(P, s, s, origin=(0, 0)), r, gap=2.2); W = place(wind(P, r, 6, d=.55/s, **FN), 0, 0, s); S += pose(W, a); T, ps = t.handle(a, (x, 182, 0), hand, 34, tol=.4, look=26); hand = T[-1][-1]; S += [soft(z) for z in T if len(z) > 2]; x += s*1.95; n += 1
    go("f06-into-line", S, (300, 218), 46, pen=.28)
def f7():  # single, large, soft, much wound, little handled
    r = np.random.default_rng(47); P = built(r, [part(r) for _ in range(4)], 4); T, sn = knead(P, r, 34, gap=.05, deep=.3, wide=.2, fav=3); Q = norm(Polygon(sn[-1])); S = wind(Q, r, 26, d=.0085, turns=(8, 44), fine=[.5, .8, 1, 1.5, 2.2], round_=1, flat=.4, n=0) if 0 else wind(Q, r, 26, d=.0085, turns=(8, 44), fine=[.5, .8, 1, 1.5, 2.2], round_=1, flat=.4); S += smooth(handled(Q, r, 26, gap=1.5)[0]); go("f07-organ", place(S, 110, 105, 84), (220, 210), 47, pen=.28)
def f8():  # only pokes, huge, on one body, with a few turns of thread
    r = np.random.default_rng(48); P = built(r, [part(r) for _ in range(4)], 4); t = Thing(af.scale(P, 15, 15, origin=(0, 0)), r, gap=2.8); T, ps = t.handle((2, 1, .3), (0, 0, 0), (0, -17), 900, tol=.05, goals=lambda k: (0, 0, k*.0004)); S = []
    for q in T:
        d = np.hypot(*np.diff(q, axis=0).T); i = np.flatnonzero((d > 1.9) & (d < 3))   # the drawing back after each push
        S += [q[j:j+2]/15 for j in i]
    go("f08-pokes-one", place(S+wind(P, r, 5, d=.009, turns=(8, 30)), 110, 105, 80), (220, 210), 48, pen=.3)
if __name__ == "__main__":
    for n in sys.argv[1:]: t = time.time(); globals()[n](); print(n, round(time.time()-t, 1))
