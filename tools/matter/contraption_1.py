"""First probes, each a different idea of how parts could need each other."""
from contraption_lib import *
R = np.random.default_rng

def blob(r, a, b, amp=.15, n=60):
    t = np.linspace(0, 2 * pi, n, endpoint=False); q = 1 + sum(r.normal(0, amp / k) * np.cos(k * t + r.uniform(0, 6)) for k in range(2, 6)); return np.c_[a * q * np.cos(t), b * q * np.sin(t)]
def box(x, y, w, h, a=0): return rot(np.array([[-w, -h], [w, -h], [w, h], [-w, h]]) / 2., a) + [x, y]

def p01(seed=1):
    """A bag wedged in fixed odd jaws, too big for them."""
    r = R(seed); W = World(.03); jaws = []
    for x, y, w, h, a in [(95, 70, 12, 60, .3), (205, 75, 14, 70, -.2), (120, 150, 50, 9, .15), (190, 160, 9, 46, .5), (150, 38, 60, 8, .05)]:
        W.stiff(box(x, y, w, h, a), fixed=True); jaws.append(len(W.b) - 1)
    W.soft(blob(r, 34, 30) + [150, 95], fill=2.6, stretch=.03, bend=.02, k=.6); W.run(500)
    B = Board()
    for j in jaws: B.body(W.x[j], 2, .4)
    B.body(W.x[-1], 1, .3); return "a01-wedged", B.flat(), (300, 218)

def p02(seed=2):
    """Heavy rods leaning on bags, bags leaning on rods. Nothing is fixed but the floor."""
    r = R(seed); W = World(.05); W.stiff(box(150, 204, 280, 8), fixed=True); W.stiff(box(12, 130, 6, 150), fixed=True); W.stiff(box(288, 130, 6, 150), fixed=True)
    K = []
    for i in range(15):
        x = r.uniform(50, 250); y = 185 - i * 27
        if i % 2: W.stiff(box(x, y, r.uniform(60, 150), r.uniform(3, 8), r.uniform(-.7, .7)), m=5)
        else: W.soft(blob(r, r.uniform(11, 26), r.uniform(10, 20)) + [x, y], stretch=.25, fill=1.05, bend=.02, m=1)
    W.run(1500, fr=.5); B = Board()
    for q in W.x: B.body(q, 0, .35)
    return "a02-lean", B.flat(), (300, 218)

def p03(seed=3):
    """One wire pushed through fixed eyelets that are in the wrong places."""
    r = R(seed); W = World(0); E = [(40, 60), (95, 120), (80, 170), (150, 60), (170, 150), (215, 95), (262, 165)]; p = []
    for i, e in enumerate(E):
        a = r.uniform(0, pi); u = np.array([np.cos(a), np.sin(a)]); p += [np.array(e) - 5 * u, np.array(e) + 5 * u]
        n = np.array([-u[1], u[0]])
    q = smooth(np.r_[[[20, 30]], p, [[285, 200]]], 20); w = W.rope(q, d=2, bend=.35, th=-1, slack=1.45)
    X = np.concatenate(W.x)
    for a in p: W.pin(W.near(w, a))
    W.run(900, damp=.96); B = Board(); B.line(smooth(W.x[0], 3), 0, .45)
    for i in range(len(E)):
        a, b = p[2 * i], p[2 * i + 1]; B.body(ribbon(np.array([a + (a - b) * .1, b + (b - a) * .1]), 5), 1, .3)
        d = (b - a)[::-1] * [1, -1] / 10; B.line(np.array([(a + b) / 2 + d * 2.5, (a + b) / 2 + d * 14]), 0, .3); B.body(box(*((a + b) / 2 + d * 16), 7, 4, np.arctan2(*d[::-1])), 1, .3)
    return "a03-eyelets", B.flat(), (300, 218)

def lash(p, half, n, w, r, slop=.5):
    """Turns of cord round a beam at p[0..1]."""
    a, b = p; d = (b - a) / np.hypot(*(b - a)); nn = np.array([-d[1], d[0]]); o = []
    for i in range(n):
        c = a + (b - a) * (i + .5) / n + d * r.normal(0, slop * .4); t = np.linspace(-1, 1, 9); lean = .9 + r.normal(0, slop * .5)
        o.append(np.c_[c + nn * t[:, None] * half + d * (lean * t)[:, None] + d * (.5 * (1 - t**2))[:, None]])
    return o
def p04(seed=4, gen=6):
    """A beam that keeps breaking and is splinted each time, the splints then break too."""
    r = R(seed); B = Board(); sticks = [(np.array([28., 120]), np.array([272., 100]), 9.)]; z = 0
    for g in range(gen):
        new = []
        for a, b, w in sticks:
            L = np.hypot(*(b - a))
            if L < 26: B.body(ribbon(np.array([a, b]), w), z, .35); continue
            f = r.uniform(.3, .7); m = a + (b - a) * f; n = np.array([-(b - a)[1], (b - a)[0]]) / L; k = m + n * r.normal(0, L * .05) + [0, L * .035]
            jag = [r.normal(0, 1.6, 2) for _ in range(4)]
            for u, v in ((a, k), (k, b)):
                d = (v - u) / np.hypot(*(v - u)); nn = np.array([-d[1], d[0]]); e = [k + nn * w * h + d * r.uniform(-3, 1.5) for h in np.linspace(-.5, .5, 5)]
                far = u if v is k else v; B.body(np.r_[[far - nn * w / 2], e, [far + nn * w / 2]], z, .35)
            z += 1; s = r.uniform(.13, .24) * L; aa = np.arctan2(*(b - a)[::-1]) + r.normal(0, .12); q = np.array([np.cos(aa), np.sin(aa)]); off = n * r.choice([-1, 1]) * w * .3
            sp = (k - q * s + off, k + q * s + off, w * .72); new.append(sp)
            sp2 = z + .5
            for h in (.12, .8):
                u = sp[0] + (sp[1] - sp[0]) * h; v = u + q * s * .18
                for l in lash((u, v), w * .75, int(s * .18 / .75) + 2, .3, r): B.line(l, z + gen, .25)
        sticks = new + [(a, b, w) for a, b, w in []]
    for a, b, w in sticks: B.body(ribbon(np.array([a, b]), w), z, .35)
    return "a04-splints", B.flat(), (300, 218)

def solve_flow(mask, bc, it=6000):
    return _relax(mask, bc.copy(), it)
@njit(cache=True)
def _relax(m, u, it):
    H, W = m.shape
    for _ in range(it):
        for i in range(1, H - 1):
            for j in range(1, W - 1):
                if m[i, j] == 1:
                    s = 0.; n = 0
                    for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if m[i + a, j + b]: s += u[i + a, j + b]; n += 1
                    if n: u[i, j] += 1.85 * (s / n - u[i, j])
    return u
def p05(seed=5):
    """A vessel with baffles; what passes through it, drawn as its lines of flow."""
    from skimage.draw import polygon2mask
    from skimage.measure import find_contours
    r = R(seed); k = 2; H, W = 218 * k, 300 * k; body = smooth(blob(r, 105, 78, .22, 14) + [150, 109], 10, True)
    m = polygon2mask((H, W), body[:, ::-1] * k).astype(int); B = Board(); w = []
    for i in range(9):
        a = r.uniform(0, 2 * pi); j = int(a / (2 * pi) * len(body)); b = body[j]; c = body.mean(0); e = b + (c - b) * r.uniform(.5, 1.15) + r.normal(0, 14, 2); w.append(ribbon(np.array([b + (b - c) * .06, e]), 5))
    for q in w: m[polygon2mask((H, W), q[:, ::-1] * k)] = 0
    # stream function: walls connected to the upper bank carry 0, the lower bank 1
    from scipy.ndimage import label
    out = 1 - m; bc = np.zeros((H, W)); t = np.arctan2(np.mgrid[:H, :W][0] / k - 109, np.mgrid[:H, :W][1] / k - 150); bank = (t > 0).astype(float)
    full = np.where(m == 1, 1, 2); u = np.where(m == 1, .5, bank); u = _relax(full, u, 5000)
    for l in np.linspace(.03, .97, 34):
        for c in find_contours(np.where(m == 1, u, np.nan), l):
            if len(c) > 12: B.line(c[:, ::-1] / k, 0, .25)
    B.line(close(body), 0, .5)
    for q in w: B.body(q, 1, .4)
    return "a05-vessel", B.flat(), (300, 218)

def p06(seed=6):
    """Belts round a lump that is not drawn. Only its harness."""
    r = R(seed); L = Lump(r, 62, sq=(1.25, 1, .9), amp=.3); S = Scene(view(.5, -.35), k=6)
    for i in range(6):
        n = r.normal(0, 1, 3); L.strap(n, r.uniform(-28, 28), r.uniform(5, 9), .16)
    S.surf(L.grid(), cv=True, sil=False)
    for i in range(6): S.surf(L.band(i, L.st[i][2] / .55, up=.7 + .25 * i), cv=True, sil=False, rim=("u0", "u1"), hide=False)
    return "a06-harness", S.flat(ghost=(1.2, 1.6)), (300, 218)

def p07(seed=7):
    """The lump seen, strapped to a post, fed by hoses."""
    r = R(seed); L = Lump(r, 50, o=(-25, 0, 0), sq=(1.2, 1, .9), amp=.28); S = Scene(view(.6, -.4), k=6)
    for i in range(3): L.strap([r.normal(0, .35), 1, r.normal(0, .3)], -28 + 28 * i, 6, .22)
    S.surf(L.grid(), cv=True)
    for i in range(3): S.surf(L.band(i, 6, .7), cv=True, sil=False, rim=("u0", "u1"))
    bx = np.array([95, 25, 0.]); G = lathe(bx + [0, 45, 0], [0, -1, 0], [(0, 0), (17, 0), (17, 30), (14, 34), (14, 60), (18, 62), (18, 70), (0, 70)], 6); S.surf(np.repeat(G, 1, 0), cv=True, sil=False, iso_u=range(1, 7), iso_v=range(6))
    for i in range(4):
        d = np.array([1, r.uniform(-.9, .9), r.uniform(-.6, .9)]); d /= np.linalg.norm(d); a = L.at(d); n = L.nrm(d); rr = r.uniform(2.5, 5)
        S.surf(lathe(a - n * 2, n, [(rr + 4, 0), (rr + 3.4, 3), (rr + 1.6, 4), (rr + 1.6, 9), (rr, 9)]), cv=True, rim=("u1",), iso_u=(1, 3))
        b = bx + [0, 35 - 16 * i, 0]; S.surf(tube(bez3(a + n * 5, n * 60, b, np.array([-60, r.uniform(-20, 60), 40]), 120), rr), cv=True)
    return "a07-fed", S.flat(), (300, 218)

def p08(seed=8):
    """Soft turned pieces threaded on a bent axis, pulled apart."""
    r = R(seed); S = Scene(view(.75, -.55, .1), k=6); ax = bez3((-150, 40, 0), (60, -90, 0), (150, -30, 0), (-70, 100, 60), 400); t, n, b = frame3(ax); i = 18
    while i < 380:
        h = r.uniform(4, 16); q = [(0, 0)]; R0 = r.uniform(5, 30)
        for j in range(r.integers(2, 6)): R1 = max(2, R0 * r.uniform(.6, 1.3)); q += [(R0, q[-1][1] + (0 if j == 0 else h * r.uniform(.05, .5)))]; R0 = R1
        q += [(0, q[-1][1])]; q = np.array(q); s = smooth(q, 6) if r.random() < .5 else rs(q, 1.5); s[:, 0] = np.maximum(s[:, 0], 0.01)
        S.surf(lathe(ax[i], t[i], s), cv=True, w=.35, iso_u=[int(k) for k in np.linspace(3, len(s) - 4, 3)] if len(s) > 9 else ()); i += int((q[-1, 1] + r.uniform(4, 26)) * 1.05)
    S.curve(ax, .25); return "a08-threaded", S.flat(), (300, 218)

def p09(seed=9):
    """Two bodies, and between them a part that can only fit there."""
    r = R(seed); a, b = poly(smooth(blob(r, 48, 62, .35, 11) + [95, 105], 10, True)), poly(rot(np.array([[0, 0], [70, 0], [70, 22], [40, 22], [40, 60], [88, 60], [88, 88], [0, 88]]), .22) + [175, 60])
    hull = unary_union([a, b]).convex_hull.buffer(7, join_style=1); fit = hull.difference(a.buffer(1.6)).difference(b.buffer(1.6)).buffer(-1).buffer(1); B = Board()
    for g in (a, b): B.line(np.array(g.exterior.coords), 0, .5)
    for g in getattr(fit, "geoms", [fit]):
        B.line(np.array(g.exterior.coords), 0, .3)
        for h in g.interiors: B.line(np.array(h.coords), 0, .3)
    for l in hatch(fit, .7, 2.2): B.line(l, 0, .2)
    return "a09-shim", B.flat(), (300, 218)

def bone(a, b, w, r):
    a, b = np.asarray(a, float), np.asarray(b, float); L = np.hypot(*(b - a)); t = np.linspace(0, 1, 60); kn = lambda c, q: np.exp(-((t - c) / q)**2)
    h1 = w * (.34 + .5 * kn(.04, .1) + .75 * kn(.98, .09) + .12 * np.sin(t * 9 + r.uniform(0, 6))); h2 = w * (.34 + .8 * kn(.0, .08) + .55 * kn(.95, .12) + .12 * np.sin(t * 7 + r.uniform(0, 6)))
    e = np.sqrt(np.clip(1 - (np.abs(t - .5) * 2)**14, 0, 1)); q = np.r_[np.c_[t * L, h1 * e], np.c_[t * L, -h2 * e][::-1]]; return smooth(rot(q, np.arctan2(*(b - a)[::-1])) + a, 2, True)
def p10(seed=10):
    """A limb of bones worked by cords over blocks from a rack of levers."""
    r = R(seed); B = Board(); J = np.array([[45, 60], [100, 38], [150, 70], [196, 52], [232, 92], [262, 88.]]); 
    for i in range(5): B.body(bone(J[i], J[i + 1], 15 - i * 1.6, r), 5 - i, .38)
    for i in range(5):
        lx = 70 + i * 30; ly = 176 + 4 * np.sin(i * 2); a = -1.2 + .22 * i; tip = np.array([lx, ly]) + 24 * np.array([np.cos(a), np.sin(a)])
        B.body(ribbon(np.array([[lx, ly], tip]), [5, 3]), 7, .35); B.body(box(lx + 1, ly + 5, 13, 9), 8, .35)
        for s in (-1, 1):
            k = J[i + 1] + [r.uniform(-9, -3), s * (8 - i * .7)]; via = [J[j] + [0, s * (13 - j)] for j in range(i, 0, -1)][:: -1]
            B.line(np.array([tip + [0, s * 1.2]] + [J[0] + [-20 + 2.2 * i, 60 + 3 * i]] + [J[0] + [-14 + 2 * i, s * 11]] + via + [k]), 6 if s < 0 else -1, .22)
    return "a10-tendons", B.flat(), (300, 218)

if __name__ == "__main__":
    for f in [globals()[n] for n in (sys.argv[1:] or [f"p{i:02d}" for i in range(1, 11)])]:
        try: n, s, z = f(); print(n, len(s)); ink.save(T, n, s, z, seed=f.__defaults__[0], params={"doc": f.__doc__})
        except FileExistsError: raise
        except Exception as e: import traceback; traceback.print_exc()
