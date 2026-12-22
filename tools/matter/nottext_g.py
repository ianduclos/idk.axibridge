from nottext_f import *
# g: writing with a body. it is moved along, turned, wound again at every rest. where it slows it goes dark.
def bundles(r, n, d): return [dict(th=r.uniform(0, 6.3), tip=r.uniform(-.9, .9), at=r.uniform(.05, .75), m=int(r.integers(4, 15)), d=d*r.choice([.45, .8, 1, 1.4]), dth=r.normal(0, .05), dat=r.normal(0, .02), dtip=r.normal(0, .04)) for _ in range(n)]
def windb(Q, B, r, **kw):
    L = lump(Q, n=150, r=r, **kw); S = []
    for b in B:
        f = (np.cos(b["th"])*L["X"]+np.sin(b["th"])*L["Y"])*math.cos(b["tip"])+L["z"]*math.sin(b["tip"]); v = f[L["M"]]; A, cov = bundle(L, b["th"], b["tip"], v.min()+b["at"]*np.ptp(v), b["m"], b["d"], r, .05); S = cover(S, cov, L)+A
    return S
def drift(B):
    for b in B:
        b["th"] += b["dth"]; b["tip"] += b["dtip"]; b["at"] += b["dat"]
        if not 0 < b["at"] < .85: b["dat"] *= -1
        if abs(b["tip"]) > 1.1: b["dtip"] *= -1
def written(r, path, s, n, d=.045, nb=3, soft_=True, hands=.25, spin=.06, keep=True, P=None, deep=.2, coverp=0., gap=None):
    """path(u) -> x, y. returns strokes"""
    P = P or built(r, [part(r) for _ in range(4)], 3); sn = knead(P, r, max(4, n), gap=.07, deep=deep, wide=.2, fav=3)[1] if soft_ else None; B = bundles(r, nb, d); S = []; th = r.uniform(0, 6)
    sp = np.exp(1.1*gf1(r.normal(0, 1, n)*4, 4)); u = np.cumsum(sp); u = (u-u[0])/(u[-1]-u[0]); w = 0
    for i in range(n):
        Q = P if not soft_ or i < 2 else norm(Polygon(sn[i])); w = w*.9+r.normal(0, spin*.5); th += w; L = windb(Q, B, r, round_=.6)
        if r.random() < hands: T, _ = handled(Q, r, int(r.integers(1, 5))); L += smooth(T, .03)
        L = place(L, *path(u[i]), s, th); drift(B)
        if coverp and r.random() < coverp: S = clip(S, hull_of(L, .3))
        if not keep: B = bundles(r, nb, d)
        S += L
    return S
def g1(seed=51, name="g01-letter", rows=6, W=300, H=218, s=(9, 13), pen=.17):
    r = np.random.default_rng(seed); S = []; y = 26
    for j in range(rows):
        x = 20+r.uniform(0, 14); 
        while x < W-45:
            l = min(W-22-x, r.uniform(28, 120)); q = r.uniform(*s); a, b = x+q*.7, x+l; yy = y+r.normal(0, 1); S += written(r, lambda u: (a+(b-a)*u, yy), q, int(l/2.3)+3); x += l+q+r.uniform(5, 12)
        y += (H-46)/(rows-1)
    go(name, S, (W, H), seed, pen=pen)
def g2():  # one large word
    r = np.random.default_rng(52); go("g02-word", written(r, lambda u: (55+190*u, 62+5*math.sin(5*u)), 40, 60, d=.022, nb=4), (300, 124), 52, pen=.22)
def g3():  # hard body, never softens, only turns
    r = np.random.default_rng(53); go("g03-hard-word", written(r, lambda u: (50+200*u, 62), 38, 54, d=.024, nb=3, soft_=False, spin=.1), (300, 124), 53, pen=.22)
def g4():  # the path wanders over the whole sheet and comes back on itself
    r = np.random.default_rng(54); K = r.uniform([45, 40], [255, 178], (8, 2)); c = CubicSpline(np.linspace(0, 1, 8), K); go("g04-wander", written(r, lambda u: c(u), 22, 190, d=.036, nb=3, coverp=1.), (300, 218), 54, pen=.2)
def g5():  # stands still: one body changing in place
    r = np.random.default_rng(55); go("g05-in-place", written(r, lambda u: (110, 105), 74, 30, d=.018, nb=3, spin=.05, hands=.15), (220, 210), 55, pen=.2)
def g6():  # nothing kept from state to state
    r = np.random.default_rng(56); go("g06-forgetful-word", written(r, lambda u: (50+200*u, 62), 36, 50, d=.024, nb=3, keep=False), (300, 124), 56, pen=.22)
def g7():  # columns, downward, covered as it goes
    r = np.random.default_rng(57); S = []
    for j in range(6): x = 30+j*37; e = r.uniform(120, 262); S += written(r, lambda u: (x+2*math.sin(6*u+j), 28+(e-28)*u), 14, int(e/3), d=.05, coverp=1., hands=.5)
    go("g07-columns", S, (245, 297), 57, pen=.19)
if __name__ == "__main__":
    for n in sys.argv[1:]: t = time.time(); globals()[n](); print(n, round(time.time()-t, 1))
