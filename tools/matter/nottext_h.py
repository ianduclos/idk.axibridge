from nottext_g import *
def windc(Q, B, r, n, **kw):
    L = lump(Q, n=n, r=r, **kw); S = []
    for b in B:
        f = (np.cos(b["th"])*L["X"]+np.sin(b["th"])*L["Y"])*math.cos(b["tip"])+L["z"]*math.sin(b["tip"]); v = f[L["M"]]; A, cov = bundle(L, b["th"], b["tip"], v.min()+b["at"]*np.ptp(v), b["m"], b["d"], r, .05); S = cover(S, cov, L)+A
    return [gf1(q, 1.2, axis=0, mode="nearest") if len(q) > 8 and np.hypot(*(q[0]-q[-1])) > .02 else q for q in S]
def col(r, path, size, n, d=.045, nb=3, soft_=True, hands=.4, spin=.05, th=None, turn=0., cov=.3, grid=170, slow=1.1, deep=.2, push=(1, 5), P=None, back=False, round_=.6, body_cov=True):
    """a body carried along a path; every state covers what it lands on, thread and all"""
    P = P or built(r, [part(r) for _ in range(4)], 3); sn = knead(P, r, max(4, n), gap=.07, deep=deep, wide=.2, fav=3)[1] if soft_ else None; B = bundles(r, nb, d); S = []; th = r.uniform(0, 6) if th is None else th
    sp = np.exp(slow*gf1(r.normal(0, 1, n)*4, 4)); u = np.cumsum(sp); u = (u-u[0])/(u[-1]-u[0]); w = 0
    for i in range(n):
        Q = P if not soft_ or i < 2 else norm(Polygon(sn[i])); w = w*.9+r.normal(0, spin*.5); th += w+turn; L = windc(Q, B, r, grid, round_=round_)
        if r.random() < hands: L += smooth(handled(Q, r, int(r.integers(*push)))[0], .03)
        s = size(u[i]); L = place(L, *path(u[i]), s, th); G = hull_of(L, cov)
        if body_cov and i % 1 == 0: G = G.union(af.translate(af.rotate(af.scale(Q, s*.97, s*.97, origin=(0, 0)), th, origin=(0, 0), use_radians=True), *path(u[i])))
        S = clip(S, G)+L; drift(B)
    return S
def h1():
    r = np.random.default_rng(61); S = []
    for j in range(3): x = 42+j*66; e = [232, 150, 258][j]; S += col(r, lambda u: (x+3*math.sin(4*u+j), 38+(e-38)*u), lambda u: 27, [58, 34, 66][j], d=.026, nb=4, grid=240)
    go("h01-three", S, (216, 297), 61, pen=.22)
def h2():
    r = np.random.default_rng(62); go("h02-single", col(r, lambda u: (105+9*math.sin(3.2*u), 62+178*u), lambda u: 52, 64, d=.0135, nb=4, grid=300, hands=.3), (210, 297), 62, pen=.24)
def h3():
    r = np.random.default_rng(63); go("h03-in-place-covered", col(r, lambda u: (110, 105), lambda u: 88-46*u, 26, d=.014, nb=4, grid=300, hands=.35, spin=.12, deep=.3), (220, 210), 63, pen=.24)
def h4():  # swells and shrinks as it goes
    r = np.random.default_rng(64); c = CubicSpline([0, .3, .6, 1], [(45, 60), (150, 70), (235, 120), (110, 175)]); go("h04-swell", col(r, lambda u: c(u), lambda u: 6+34*math.sin(math.pi*min(1, u*1.02))**1.5, 120, d=.032, nb=3, grid=200), (300, 218), 64, pen=.2)
def h5():  # two crossing, a third over them
    r = np.random.default_rng(65); S = []
    for a, b in [((25, 60), (275, 160)), ((40, 185), (250, 30)), ((150, 15), (170, 205))]:
        L = col(r, lambda u: np.array(a)+(np.array(b)-a)*u, lambda u: 21, 74, d=.036, nb=3); S = clip(S, hull_of(L, .5))+L
    go("h05-crossed", S, (300, 218), 65, pen=.2)
def h6():  # stiff bodies, never softened, turned steadily: no kneading at all
    r = np.random.default_rng(66); S = []
    for j in range(5): x = 32+j*46; S += col(r, lambda u: (x, 30+190*u), lambda u: 18, 62, d=.045, nb=3, soft_=False, turn=[.0, .05, .1, -.18, .35][j], spin=.0, hands=.15, slow=.7, round_=.1)
    go("h06-stiff", S, (250, 250), 66, pen=.2)
def h7(seed=67, name="h07-page"):  # a page, columns of short and long
    r = np.random.default_rng(seed); S = []; x = 17
    while x < 200:
        y = 18+r.exponential(6); s = r.uniform(5.2, 7.6)
        while y < 262:
            l = min(r.choice([r.uniform(4, 16), r.uniform(25, 90)]), 282-y); S += col(r, lambda u: (x, y+s+l*u), lambda u: s, max(3, int(l/1.35)), d=.078, nb=int(r.integers(2, 4)), grid=80, hands=.3); y += l+2*s+r.uniform(2, 5)+(r.exponential(14) if r.random() < .15 else 0)
        x += 16.5
    go(name, S, (210, 297), seed, pen=.16)
def h8():  # rings: it comes back to where it began, changed
    r = np.random.default_rng(68); S = []
    for i, (x, y, R, s) in enumerate([(75, 78, 34, 17), (175, 70, 22, 19), (238, 150, 30, 12), (120, 158, 26, 15)]): S += col(r, lambda u: (x+R*math.cos(2*math.pi*u*.96+i), y+R*math.sin(2*math.pi*u*.96+i)), lambda u: s, 76, d=.05, nb=3, turn=.08, hands=.3)
    go("h08-rings", S, (290, 218), 68, pen=.2)
def h9():  # carried to and fro over the same ground, never quite in its own track
    r = np.random.default_rng(69); go("h09-to-and-fro", col(r, lambda u: (150+95*math.sin(u*2*math.pi*3.5), 45+130*u), lambda u: 24, 190, d=.03, nb=3, hands=.2, grid=180), (300, 218), 69, pen=.2)
if __name__ == "__main__":
    for n in sys.argv[1:]: t = time.time(); globals()[n](); print(n, round(time.time()-t, 1))
