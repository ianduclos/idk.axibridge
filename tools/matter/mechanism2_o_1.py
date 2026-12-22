"""mechanism2 (o), first probes: rods, sleeves, bindings, arms, feelers."""
from mechanism2_o_lib import *

def rods(seed, n=7, wide=(9, 22), heal=.25, push=9., unit_=1.5, drop=0., cuts=12, size=(300, 218), long=True):
    """Rods lying side by side. Each is milled to clear the one above it, and to clear a thing that is not drawn; its own far edge keeps most of that."""
    r = rg(seed, 1); s = Sh(seed); W, H = size; X = np.sort(np.r_[-5, r.uniform(20, W - 20, cuts), W + 5]); mid = (X[1:] + X[:-1]) / 2
    G = hidden(r, (W * r.uniform(.3, .7), H * r.uniform(.25, .5)), H * .45); w = r.uniform(*wide, n); w *= (H * .72) / w.sum(); y0 = (H - w.sum() - 3 * n) / 2
    def copy(d, i):
        y = y0 + w[:i].sum() + 3 * i; on = A([bar((a, y + e), (b, y + e), max(w[i], 2)).intersection(G).area / ((b - a) * w[i]) for a, b, e in zip(X, X[1:], d)])
        q = d * (1 - heal * r.random(len(d))) + on * push * r.uniform(.6, 1.4); return np.round(q / unit_) * unit_
    E = carry(np.zeros(len(mid)), copy, n + 1)if n < len(w) else carry(np.zeros(len(mid)), lambda d, i: copy(d, min(i, n - 1)), n + 1)
    step = lambda e, y: [(x, y + v) for a, b, v in zip(X, X[1:], e) for x in (a, b)]
    for i in range(n):
        if r.random() < drop: continue
        y = y0 + w[:i].sum() + 3 * i; g = Polygon(step(E[i], y) + step(E[i + 1], y + w[i])[::-1]).buffer(0)
        a, b = (r.uniform(-20, 60), W - r.uniform(-20, 60)) if long else sorted(r.uniform(5, W - 5, 2)); s.part(g.intersection(box(a, 0, b, H)))
    return s.out(size)

def sleeves(seed, n=5, pull=1., wall=(3, 9), slide=6., open_=0., size=(300, 218)):
    """A shaft nobody draws; a sleeve bored to it, a sleeve bored to that sleeve. Cut through, then drawn along the axis."""
    r = rg(seed, 2); s = Sh(seed); W, H = size; L = 90.; x = np.linspace(0, L, 361); k = np.sort(r.uniform(4, L - 4, r.integers(3, 7))); v = r.choice([4, 6, 9, 13, 17], len(k) + 1); core = v[np.searchsorted(k, x)].astype(float)
    def copy(p, i):
        f, t = p; z = np.interp(x - r.normal(0, slide), x, t + r.uniform(*wall)); z = np.round(z); j = r.integers(30, 330); z[j:j + r.integers(15, 90)] += r.choice([0, 0, 3, 5]); return t, z
    P = carry((core * 0, core), copy, n + 1)[1:]; o = 0.; spans = []
    for i, (a, b) in enumerate(P):
        lo, hi = np.sort(r.choice(361, 2, replace=False)); hi = max(hi, min(360, lo + 90)); lo = min(lo, hi - 90); spans.append((lo, hi, o)); o += pull * r.uniform(15, 55) * (1 if i % 2 else .6)
    ox = (W - o - L) / 2; m = H / 2
    for i, ((a, b), (lo, hi, d)) in enumerate(zip(P, spans)):
        X = x[lo:hi] + ox + d; t = open_ * i
        for sg in (-1, 1): s.part(Polygon(np.r_[np.c_[X, m + sg * (a[lo:hi] + .5 + t)], np.c_[X, m + sg * (b[lo:hi] + t)][::-1]]).buffer(0).simplify(.02), solid=False)
    return s.out(size)

def bindings(seed, bars=4, ties=6, turns=(6, 22), kept=0, tilt=.08, size=(300, 218), tails=True):
    """Bars lashed together, then the bars left out. The wire is still tight."""
    r = rg(seed, 3); s = Sh(seed); W, H = size; B = []; x = 25.
    for i in range(bars):
        l = r.uniform(80, 170); a = x + r.uniform(-10, 10); w = r.choice([4, 7, 11, 18]); y = H / 2 + r.normal(0, 7); q = r.normal(0, tilt); B.append((a, min(a + l, W - 15), y, q, w)); x += (W - 110) / bars
    def env(u):
        e = [(y + q * (u - a) - w / 2, y + q * (u - a) + w / 2) for a, b, y, q, w in B if a <= u <= b]; return (min(p[0] for p in e), max(p[1] for p in e)) if e else None
    for j in range(ties):
        u = r.uniform(30, W - 30); p = r.uniform(.55, 1.3); lean = r.uniform(.6, 3)
        for k in range(r.integers(*turns)):
            u += p * r.uniform(.8, 1.25); e, f = env(u), env(u + lean)
            if not e or not f: continue
            t = np.linspace(0, pi, 24); a, b = e[0] - .4, f[1] + .4; y = (a + b) / 2 - np.cos(t) * (b - a) / 2; s.line(np.c_[u + lean * (1 - np.cos(t)) / 2 + .8 * np.sin(t), y], w=.35)
        if tails and e: s.line(np.c_[u + np.linspace(0, r.uniform(8, 30), 12), e[0] - np.linspace(0, 1, 12) ** 1.6 * r.uniform(3, 14)], w=.35)
    for i in r.permutation(bars)[:kept]: a, b, y, q, w = B[i]; s.part(Polygon([(a, y - w / 2), (b, y + q * (b - a) - w / 2), (b, y + q * (b - a) + w / 2), (a, y + w / 2)]), -1, solid=False)
    return s.out(size)

def arms(seed, n=4, plates=True, arm=True, w=5., size=(300, 218), show=None):
    """A pin goes round. An arm through a swivel hands that on: its other end wears a slot, the next arm's pin rides in that slot, and so on."""
    r = rg(seed, 4); s = Sh(seed); W, H = size
    for t in range(300):
        c = r.uniform((40, 40), (W - 40, H - 40)); R = r.uniform(9, 24); a = np.linspace(0, 2 * pi, 241); P0 = c + R * np.c_[np.cos(a), np.sin(a) * r.uniform(.4, 1)]; S = []; ok = [True]
        def copy(P, i):
            m = P.mean(0); th = r.uniform(0, 2 * pi); d = np.abs(P - m).max() * 1.15 + r.uniform(5, 30); q = m + d * A([np.cos(th), np.sin(th)]); v = q - P; l = np.hypot(*v.T); L = l.max() + r.uniform(8, 60); S.append((q, L)); Q = q + v / l[:, None] * (L - l)[:, None]
            if (Q < 12).any() or (Q > A(size) - 12).any() or np.ptp(Q, 0).max() < 8: ok[0] = False
            return Q
        C = carry(P0, copy, n + 1)
        if ok[0]: break
    j = r.integers(240)
    for i, P in enumerate(C):
        if i and (show is None or i in show):
            g = LineString(P).buffer(w * .5 + .5, 16); s.part(g, i * 3)
            if plates: h = LineString(P).convex_hull.buffer(w * r.uniform(1.2, 2.4), 16, join_style=1); s.part(h if r.random() < .5 else box(*h.bounds), i * 3 - 1)
        if arm and i < n: q, L = S[i]; s.part(slot(P[j], C[i + 1][j], w), i * 3 + 2); s.part(disc(P[j], w * .22), i * 3 + 2.5, solid=False); s.part(disc(C[i + 1][j], w * .22), i * 3 + 2.5, solid=False); s.part(disc(q, w * .95), i * 3 + 2.6)
    return s.out(size)

def feelers(seed, n=16, w=(3, 9), sides=1., head=True, rest=0., size=(300, 218)):
    """Rods pushed in from all round until each touches something that is not drawn, or a rod that came before."""
    r = rg(seed, 5); s = Sh(seed); W, H = size; c = A([W * r.uniform(.4, .6), H * r.uniform(.4, .6)]); G = hidden(r, c, r.uniform(45, 110)); made = [G]
    for i in range(n):
        th = r.choice(4) * pi / 2 * (1 if r.random() < sides else 0) + r.normal(0, .06 if r.random() < .7 else .5); u = A([np.cos(th), np.sin(th)]); q = c + perp(u) * r.normal(0, 26); b = r.uniform(*w); stop = unary_union(made); t = 0
        d = 200.
        while d > -40 and not (bar(q + u * d, q + u * (d + 4), b).intersects(stop)): d -= 1.
        if d <= -40 or d > 150: continue
        d += 1 + r.exponential(3) * (r.random() < rest); g = bar(q + u * d, q + u * 400, b)
        if head and r.random() < .5: g = g.union(bar(q + u * d, q + u * (d + r.uniform(3, 9)), b * r.uniform(1.5, 2.6)))
        if g.intersects(stop): continue
        made.append(g); s.part(g)
    return s.out(size)

if __name__ == "__main__":
    J = [("rods-a", 1, rods, {}), ("rods-b", 2, rods, dict(n=16, wide=(4, 8), cuts=22)), ("rods-c", 3, rods, dict(n=4, wide=(20, 40), cuts=7, push=26)), ("rods-d", 4, rods, dict(n=11, drop=.5, heal=.1)), ("rods-e", 5, rods, dict(n=9, long=False, cuts=16, push=14)),
         ("sleeves-a", 1, sleeves, {}), ("sleeves-b", 2, sleeves, dict(pull=0., n=4)), ("sleeves-c", 3, sleeves, dict(n=3, pull=1.8, wall=(6, 16))), ("sleeves-d", 4, sleeves, dict(n=6, open_=7., pull=.4)),
         ("bind-a", 1, bindings, {}), ("bind-b", 2, bindings, dict(ties=14, turns=(20, 70), bars=6)), ("bind-c", 3, bindings, dict(kept=1, ties=4)), ("bind-d", 4, bindings, dict(ties=2, turns=(120, 190), bars=5, tilt=.2)),
         ("arms-a", 1, arms, {}), ("arms-b", 2, arms, dict(plates=False)), ("arms-c", 3, arms, dict(arm=False, n=5)), ("arms-d", 4, arms, dict(n=7, w=3.)), ("arms-e", 5, arms, dict(n=2, w=11.)),
         ("feel-a", 1, feelers, {}), ("feel-b", 2, feelers, dict(n=60, w=(2, 4))), ("feel-c", 3, feelers, dict(n=7, w=(9, 24))), ("feel-d", 4, feelers, dict(n=30, head=False, sides=0.))]
    for n, s, f, k in J: go("o-1-" + n, s, f, **k)
