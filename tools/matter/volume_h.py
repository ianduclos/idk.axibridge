from volume_g import *
up = lambda a: qm(np.array([math.cos(a/2), 0, 0, math.sin(a/2)]))
stand = lambda h, x, y, rad: body(4, (x, y, h/2), qm(np.array([.707, 0, .707, 0])), (h/2, 0, rad), 1)
crate = lambda x, y, a, w, d, h, z0=0: body(0, (x, y, z0+h/2), up(a), (w, d, h/2), 1)
def furniture(r, n, size, hs=(12, 90), ws=(8, 34), m=30):
    B = []
    for i in range(n):
        x, y = r.uniform([m, m], [size[0]-m, size[1]-m]); h = r.uniform(*hs)
        B.append(stand(h, x, y, r.uniform(*ws)*.8) if r.random() < .3 else crate(x, y, r.uniform(-.5, .5), r.uniform(*ws), r.uniform(*ws), h))
    return np.array(B)
def lay_over(S, B, tilt=-.85, turn=0., about=(109, 150, 0), size=V, soft_=0):
    T = np.maximum(np.nan_to_num(relief(B, 0., size[0], size[1], 2)[:, :, 0], nan=0.), 0)
    return [resample(cam(np.c_[s["p"], at(T[:, :, None], s["p"])[:, 0]], turn, tilt, about)) for s in S]
def h01():  # more of it, taller, and red stands on other furniture than black
    S, z = pushed(6); S = [dict(s, w=min(s.get("w", .4), .7)) for s in S]; r = np.random.default_rng(61); B1, B2 = furniture(r, 7, z), furniture(r, 7, z)
    a = [s for s in S if s.get("c", ink.INK) == ink.INK]; b = [s for s in S if s.get("c", ink.INK) != ink.INK]; C, *_ = fit(lay_over(a, B1)+lay_over(b, B2), z, 10)
    out("h01-two-furnitures", [{"p": q, "w": s.get("w", .4), "c": s.get("c", ink.INK)} for s, c in zip(a+b, C) for q in runs(c[:, :2], inside(c, z))], z, 61)
def h02():  # a page of writing over the same sort of furniture
    r = np.random.default_rng(3); S = []; i = 0; W, H = 300, 300; B = np.array([crate(95, 120, .35, 44, 26, 60), crate(200, 180, -.25, 30, 48, 34), stand(95, 205, 85, 24), crate(100, 225, .1, 22, 22, 18)])
    for y in np.arange(10, 292, 9.4):
        for x in np.arange(8, 292, 9.4): i += 1; S += [{"p": resample(np.c_[t, t[:, 0]*0]*.052, .15)[:, :2]+[x, y], "w": .22} for t in scrawl(i, dw=.0006, n=480)]
    C, *_ = fit(lay_over(S, B, -.8, 0, (150, 150, 0), (300, 300)), Z, 8); out("h02-writing-over-furniture", [{"p": q, "w": .22} for c in C for q in runs(c[:, :2], inside(c, Z), 2)], Z, 3)
def h03():  # nothing drawn but writing; what it says depends on how thick the hidden thing is there
    r = np.random.default_rng(14); T = relief(np.array([body(1, (92, 105, 0), rotm(r), (74, 52, 46), 0), body(0, (140, 205, 0), rotm(r), (52, 40, 26), 12)]), 14., 218, 300, 2); S = []
    for y in np.arange(12, 292, 7.):
        for x in np.arange(10, 212, 7.2):
            t = at(T, np.array([[x, y]]))[0]; th = 0 if np.isnan(t[0]) else t[0]-t[1]; k = th*.42
            S += [{"p": resample(np.c_[u, u[:, 0]*0]*.041, .12)[:, :2]+[x, y], "w": .2} for u in scrawl(k, dw=.003, n=int(120+th*6))]
    out("h03-writing-thickens", S, V, 14)
def h04():  # an interior, only touched
    r = np.random.default_rng(19); R = qm(np.array([.94, .22, .2, .0])); f = lambda x, y, z: R@np.array([x, y, z], float)+[150, 109, 0]; bx = lambda x, y, z, a, b, c: body(0, f(x, y, z), R, (a, b, c), 1); B = []
    for sx in (-1, 1):
        for sz in (-1, 1): B += [bx(-60+sx*40, 32, sz*28, 3.5, 34, 3.5), bx(72+sx*20, 44, 10+sz*20, 3, 22, 3)]
    B += [bx(-60, -4, 0, 46, 4, 34), bx(72, 20, 10, 25, 4, 25), bx(72, -8, -13, 24, 26, 3), body(4, f(-70, -22, 0), R@qm(np.array([.707, 0, 0, .707])), (14, 0, 12), 1), body(2, f(118, -10, -30), R@qm(np.array([.707, 0, 0, .707])), (70, 0, 4), 0), body(1, f(118, -80, -30), R, (22, 14, 22), 0)]
    B = np.array(B); C = throw(r, B, 110, 1300, Z, grip=70, turn=.012, stiff=400, corr=80, depth=60, spread=.45); out("h04-touched-room", [{"p": soft(q[:, :2], 1), "w": .4} for c in C for q in runs(c, (c[:, 4] < .35) & inside(c, Z), 12)], Z, 19)
def h05():  # frays, few and uneven, nearer cuts farther
    out("h05-frays-few", fray(12, 11, .03, n=1500, pts=3, dims=(40, 20, 12), v=(70, -120, 10), damp=5, h=True, w=.4), Z, 12)
def h06():  # rain, wide: a queue
    r = np.random.default_rng(66); L = (300, 140); B = [FLOOR(200)]+[body(0, (x, 200-h, z), up(0), (w, h, 12), 1) for x, h, w, z in ((40, 14, 16, 0), (105, 24, 10, 10), (165, 8, 22, -10), (240, 30, 12, 0))]; C = []
    for i in range(34):
        x = r.uniform(5, 295); z = r.uniform(-30, 30); y = r.uniform(80, 104)
        for j in range(2): O = toss(r, box8(5, 4, 3), B, (x, y, z), (0, 0, 0), int(r.integers(210, 330)), damp=6, spin=11, g=300); C.append(cam(way(O, np.array([5., 4, 3])), .1, .2))
    C, *_ = fit(C, L, 6); out("h06-queue", S_(C, L, .35, hk=dict(g0=.5, g1=.02)), L, 66)
if __name__ == "__main__":
    for n in sys.argv[1:]: globals()[n]()
