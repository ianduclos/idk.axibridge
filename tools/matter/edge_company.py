"""probe E: the settled engine. A contour = lobes along a guide, with a solid side and a material that both change along it.
Every piece of ink is an obstacle for whatever is drawn after it, including the same line coming back to itself."""
from edge_limb import *

def shape(rng, n, mat):
    u = np.linspace(0, 1, n)
    if mat == "soft": return bump(rng, n, 0)
    if mat == "hard":                       # straight runs, one or two real corners
        k = np.zeros(n)
        for _ in range(rng.integers(1, 3)): k[int(rng.uniform(.12, .88) * n)] += rng.uniform(.3, 1)
        k += .03 / n; return k / k.sum()
    k = np.full(n, .5 / n)                  # sag: loose, almost all the turning at one end
    c = rng.choice([.06, .94]); k += np.exp(-((u - c) / .1) ** 2) * 6 / n; return k / k.sum()

def lob(rng, p, h, side, ell, turn, mat):
    n = max(6, int(ell / ST)); a = h + np.cumsum(shape(rng, n, mat)) * turn * side
    if mat == "hard": a = a + 0
    return np.vstack([p, p + ell / n * np.cumsum(np.c_[np.cos(a), np.sin(a)], 0)]), a[-1]

def wrap(a): return np.arctan2(np.sin(a), np.cos(a))

def contour(rng, G, sides, scale, mats, turn=1.1, spread=.5, tail=.25, deep=.1):
    G = resample(np.asarray(G, float), 1.0); L = len(G); i = 0; p = G[0].copy(); out = []; h1 = None; pside = None; pell = None; joint_open = False
    while i < L - 4:
        u = i / L; mat = mats(u); ell = float(np.clip(scale(u) * np.exp(rng.normal() * spread), 3.5, L - i + 6)); side = sides(min(1, (i + ell / 2) / L))
        tn = float(np.clip(rng.gamma(2.5, turn / 2.5), .1, 2.6)); j = min(L - 1, int(i + ell)); aim = G[j] - p; want = np.arctan2(aim[1], aim[0])
        el = float(np.clip(np.hypot(*aim) / max(.4, np.sinc(tn / 2 / np.pi)), 3, 1.8 * ell)); h = want - side * tn / 2; joint = h1 is not None
        if joint:
            d = wrap(h - h1) * -side
            if side != pside or (abs(d) < .3 and rng.random() < .5): h = h1; tn = float(np.clip(wrap(want - h) * 2 * side, .08, 2.8)); joint = False
            elif d < .3: h = h1 - side * rng.uniform(.35, 1.1)
            elif d > 2.1: h = h1 - side * 2.1
        q, he = lob(rng, p, h, side, el, tn, mat); pc = dict(p=q, sides=np.full(len(q), side), new=joint, pre=None, post=None)
        if joint:
            t = min(pell, el) * np.clip(np.exp(rng.normal(np.log(max(tail, 1e-4)), .7)), 0, 1.3)
            if rng.random() < deep: t = max(pell, el) * rng.uniform(.6, 1.3)
            if t > 1.5:
                if rng.random() < (.75 if pell > el else .25): out[-1]["post"] = lob(rng, p, h1, pside, t, rng.uniform(.05, .8), mat)[0]
                else: pc["pre"] = lob(rng, p, h + np.pi, -side, t, rng.uniform(.05, .8), mat)[0]
        out.append(pc); p = q[-1]; h1 = he; pside = side; pell = el
        k = np.argmin(((G[i:min(L, i + int(3 * ell) + 5)] - p) ** 2).sum(1)) + i; i = max(i + 3, k)
    return out

@njit(cache=True)
def first(A, B, I, ux, uy, vx, vy, r0, r1):
    best = 2.0; k = -1; left = False; x0, x1, y0, y1 = min(ux, vx), max(ux, vx), min(uy, vy), max(uy, vy); rx, ry = vx - ux, vy - uy
    for i in range(len(A)):
        ax, ay, bx, by = A[i, 0], A[i, 1], B[i, 0], B[i, 1]
        if (ax < x0 and bx < x0) or (ax > x1 and bx > x1) or (ay < y0 and by < y0) or (ay > y1 and by > y1) or I[i] == r0 or I[i] == r1: continue
        ex, ey = bx - ax, by - ay; den = rx * ey - ry * ex
        if abs(den) < 1e-12: continue
        wx, wy = ax - ux, ay - uy; t = (wx * ey - wy * ex) / den; q = (wx * ry - wy * rx) / den
        if t > 0 and t <= 1 and q >= 0 and q <= 1 and t < best: best = t; k = i; left = (ex * ry - ey * rx) < 0
    return k, best, left

class Sheet:
    def __init__(s, phantom=False): s.ink = Ink(); s.st = []; s.n = 0; s.phantom = phantom   # phantom: stretches that were hidden still hide others
    def walk(s, p, sd, under, recent, tail=False):
        out = []; hid = under; cur = [] if hid else [p[0]]; cs = [] if hid else [sd[0]]
        for k in range(len(p) - 1):
            a = p[k]; far = p[k + 1]
            for _ in range(4):
                h = s.hit(a, far, recent)
                if not h: break
                x = a + h[0] * (far - a)
                if hid:
                    if not h[1]: hid = False; cur, cs = [x], [sd[k]]
                else:
                    cur.append(x); cs.append(sd[k]); out.append((np.array(cur), np.array(cs))); cur, cs = [], []
                    if tail: return out, hid
                    if h[1]: hid = True
                    else: cur, cs = [x], [sd[k]]      # leaving a surface it lay on: goes on, now as something in front
                a = x + (far - a) * 1e-6
            if not hid: cur.append(far); cs.append(sd[k + 1])
        if len(cur) > 1: out.append((np.array(cur), np.array(cs)))
        return out, hid
    def hit(s, u, v, recent):
        n = len(s.ink.a)
        if not n: return None
        r = np.array([*recent, -1, -1][:2] if recent else [-1, -1], float)
        k, t, left = first(s.ink.a, s.ink.b, s.ink.id, float(u[0]), float(u[1]), float(v[0]), float(v[1]), r[0], r[1])
        return None if k < 0 else (t, bool(left == (s.ink.side[k] > 0)), int(s.ink.id[k]))
    def draw(s, pcs, w=.7, c=None, under=False, solid=True, ghost=False, until_hidden=False):
        """lines are joined across quiet changes; solid=False: seen by nobody (it obeys, but hides nothing)."""
        hid = under; run = None; todo = []; hist = []
        for k, q in enumerate(pcs):
            rec = hist[-2:]
            if q["pre"] is not None and not hid:
                o, _ = s.walk(q["pre"], np.full(len(q["pre"]), -q["sides"][0]), False, rec, True)
                pre = o[0][0][::-1] if o else None
            else: pre = None
            segs, h2 = s.walk(q["p"], q["sides"], hid, rec)
            if not hid and segs and pre is not None: segs[0] = (np.vstack([pre, segs[0][0][1:]]), np.r_[np.full(len(pre), q["sides"][0]), segs[0][1][1:]])
            fresh = list(segs)
            if not hid and segs and not q["new"] and run is not None: run[0] = np.vstack([run[0], segs[0][0][1:]]); run[1] = np.r_[run[1], segs[0][1][1:]]; segs = segs[1:]
            for g, sd in segs: run = [g, sd]; todo.append(run)
            hid = h2
            if hid: run = None
            if q["post"] is not None and not hid and run is not None:
                o, _ = s.walk(q["post"], np.full(len(q["post"]), q["sides"][-1]), False, rec, True)
                if o: run[0] = np.vstack([run[0], o[0][0][1:]]); run[1] = np.r_[run[1], np.full(len(o[0][0]) - 1, q["sides"][-1])]; run = None
            s.n += 1; hist.append(s.n)
            for g, sd in (segs if s.phantom else fresh) if solid else []: s.ink.add(g, sd, s.n)
            if s.phantom and solid and not q["new"] and not h2: s.ink.add(q["p"], q["sides"], s.n)
            if until_hidden and hid: break
        for g, sd in todo:
            if len(g) > 2 and np.hypot(*np.diff(g, axis=0).T).sum() > 1.2 and not ghost: s.st.append({"p": g, "w": w, **({"c": c} if c else {})})
        s.last = todo[-1][0][-1] if todo else None
        return hid
    def relay(s, rng, G, personas, L0=0):
        """follow G; each time the line goes under something it comes out as the next persona."""
        G = resample(np.asarray(G, float), 1.0); i = 0; k = 0
        while i < len(G) - 8 and k < 12:
            P = personas[k % len(personas)]
            pcs = contour(rng, G[i:], P["sides"], P["scale"], P["mats"], P.get("turn", 1.0), P.get("spread", .5), P.get("tail", .25), P.get("deep", .1))
            hid = s.draw(pcs, P.get("w", .7), P.get("c"), until_hidden=True); k += 1
            if not hid or s.last is None: break
            i = i + int(np.argmin(((G[i:] - s.last) ** 2).sum(1))) + 2; up = False
            while i < len(G) - 1:              # out of sight: only the plain guide, until some edge lets it out
                h = s.hit(G[i], G[i + 1], None); i += 1
                if h and not h[1]: up = True; i += 1; break
            if not up: break
        return k

def mats(rng, names, n=3):
    cut = np.sort(rng.uniform(.1, .9, n)); pick = [names[i] for i in rng.integers(0, len(names), n + 1)]
    return lambda u: pick[int(np.searchsorted(cut, u))]

def normal(A):
    q = gaussian_filter1d(A, 12, axis=0, mode="nearest"); t = np.gradient(q, axis=0); t /= np.hypot(*t.T)[:, None] + 1e-9
    return q, np.c_[t[:, 1], -t[:, 0]]

def beside(rng, A, side, mean, var=.6, span=(0, 1), knots=6):
    q, n = normal(A); u = np.linspace(0, 1, len(q)); w = gaussian_filter1d(np.exp(np.interp(u, np.linspace(0, 1, knots), rng.normal(np.log(mean), var, knots))), 20)
    B = (q + n * (side * w)[:, None])[int(span[0] * len(q)):int(span[1] * len(q))]; return resample(gaussian_filter1d(B, 8, axis=0, mode="nearest"), 1.0)

def sweep(rng, size, a=None, knots=5, wob=.3, over=1.05, off=0):
    W, H = size; a = rng.uniform(0, 2 * np.pi) if a is None else a; d = np.array([np.cos(a), np.sin(a)]); n = np.array([-d[1], d[0]])
    R = .5 / max(abs(d[0]) / W, abs(d[1]) / H); C = np.array(size) / 2 + n * off
    return curve(rng, [C + d * R * t + n * rng.normal() * wob * min(W, H) for t in np.linspace(-over, over, knots)])

def far(rng, sh, size, a, k, w=.35, spread=.45, c=None):
    S = max(size)
    for o in np.sort(rng.uniform(-spread, spread, k)) * S:
        G = sweep(rng, size, a + rng.normal() * .1, 4, .05, 1.3, o)
        sh.draw(contour(rng, G, stepper(rng.choice([-1, 1]), [rng.uniform(.2, .8)]), lambda u: S * .8, lambda u: "soft", .3, .3, .05, 0), w, c)

# ---------- populations that differ in kind
def alone(rng, size):
    """one line, folded back so that it is its own neighbour."""
    W, H = size; S = max(size); sh = Sheet(phantom=True); a = rng.uniform(0, 2 * np.pi)
    n = rng.integers(2, 4); d = np.array([np.cos(a), np.sin(a)]); m = np.array([-d[1], d[0]]); C = np.array(size) / 2; pts = []
    for i in range(n + 1):
        y = (i - n / 2) * min(W, H) * rng.uniform(.22, .36); s = 1 if i % 2 else -1
        for x in (-.8, 0, .8): pts.append(C + d * s * x * S * .42 * rng.uniform(.5, 1.15) + m * (y + rng.normal() * S * .05))
    pts[0] = C + (pts[0] - C) * 2.2
    G = curve(rng, pts)
    sh.draw(contour(rng, G, stepper(rng.choice([-1, 1]), rng.uniform(.1, .95, rng.integers(2, 5))), bumpy(rng, rng.uniform(5, 9), rng.uniform(70, 170), 5), mats(rng, ["soft", "hard", "sag"], 4), 1.1), .8)
    return sh

def hybrid(rng, size):
    """a soft edge and a hard edge holding one strip; far lines."""
    S = max(size); sh = Sheet(phantom=True); a = rng.uniform(0, 6.28); A = sweep(rng, size, a, 5, .25); s0 = rng.choice([-1, 1]); f = rng.uniform(.35, .65)
    B = beside(rng, A, s0, S * .13, .7, (rng.uniform(0, .25), 1))
    sh.draw(contour(rng, A, stepper(s0, [f]), bumpy(rng, 6, 130, 3), lambda u: "hard", .9), .8)
    sh.draw(contour(rng, B, stepper(-s0, [np.clip(f + rng.normal() * .25, .1, .9)]), bumpy(rng, 6, 90, 4), lambda u: "soft", 1.3), .8)
    far(rng, sh, size, a + 1.57 + rng.normal() * .4, rng.integers(3, 7)); return sh

def crowd(rng, size):
    """bodies of very different scale, near ones first."""
    S = max(size); sh = Sheet(phantom=True)
    for i, m in enumerate([.22, .07, .1, .03][:rng.integers(3, 5)]):
        a = rng.uniform(0, 6.28); A = sweep(rng, size, a, 5, .3, rng.uniform(.7, 1.1), rng.normal() * S * .15); s0 = rng.choice([-1, 1]); f = rng.uniform(.25, .75)
        mt = mats(rng, ["soft", "hard", "sag"], 2); hi = S * m * 4
        sh.draw(contour(rng, A, stepper(s0, [f]), bumpy(rng, 4, hi, 4), mt, 1.1), .8)
        sh.draw(contour(rng, beside(rng, A, s0, S * m, .6, (rng.uniform(0, .3), rng.uniform(.6, 1))), stepper(-s0, [np.clip(f + rng.normal() * .2, .1, .9)]), bumpy(rng, 4, hi, 4), mt, 1.1), .8)
    return sh

def field(rng, size):
    """one strip that turns into a gap, told almost entirely by many far lines."""
    S = max(size); sh = Sheet(phantom=True); a = rng.uniform(0, 6.28); A = sweep(rng, size, a, 5, .25, 1.1); s0 = rng.choice([-1, 1]); f = rng.uniform(.4, .6)
    sh.draw(contour(rng, A, stepper(s0, [f]), bumpy(rng, 6, 150, 3), mats(rng, ["soft", "sag", "hard"], 2), 1.0), .8)
    sh.draw(contour(rng, beside(rng, A, s0, S * .16, .5), stepper(-s0, [f + rng.normal() * .1]), bumpy(rng, 6, 110, 3), mats(rng, ["soft", "sag", "hard"], 2), 1.0), .8)
    far(rng, sh, size, a + 1.57 + rng.normal() * .3, rng.integers(12, 20), .3, .6); return sh

KINDS = dict(alone=alone, hybrid=hybrid, crowd=crowd, field=field)
SZ = [(300, 218), (218, 300), (260, 260), (300, 170), (190, 300)]
def out(name, sh, size, seed, params): save("edge", name, [{**s, "p": simplify(s["p"], .03)} for s in sh.st], size, seed, params, pen=.6); print(name, size, len(sh.st))
if __name__ == "__main__":
    kind = sys.argv[1]
    for seed in map(int, sys.argv[2:]):
        rng = np.random.default_rng(seed); size = SZ[rng.integers(5)]; out(f"e-{kind}-{seed}", KINDS[kind](rng, size), size, seed, {"kind": kind})
