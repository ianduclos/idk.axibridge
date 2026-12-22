"""mechanism2 (o), second probes: wire wound on what is not drawn; the room a chain of arms needs."""
from mechanism2_o_lib import *

def chain(r, n, size, R=(9, 24), pad=16, reach=(8, 60)):
    """Pin round a circle; each arm goes through a swivel and hands the motion on. -> curves, swivels"""
    for t in range(2000):
        c = r.uniform((40, 40), A(size) - 40); a = np.linspace(0, 2 * pi, 241); P0 = c + r.uniform(*R) * np.c_[np.cos(a), np.sin(a) * r.uniform(.4, 1)]; S = []; ok = [True]
        def copy(P, i):
            m = P.mean(0); th = r.uniform(0, 2 * pi); d = np.linalg.norm(P - m, axis=1).max() * 1.12 + r.uniform(4, 30); q = m + d * A([np.cos(th), np.sin(th)]); v = q - P; l = np.hypot(*v.T); L = l.max() + r.uniform(*reach); S.append(q); Q = q + v / l[:, None] * (L - l)[:, None]
            if (Q < pad).any() or (Q > A(size) - pad).any() or np.ptp(Q, 0).max() < 8: ok[0] = False
            return Q
        C = carry(P0, copy, n + 1)
        if ok[0] and np.ptp(np.vstack(C), 0).max() > .55 * size[0]: return C, S
    raise RuntimeError("no chain fits")

def wind(s, g, a, b, r, pitch=.9, z=0, w=.32, lean=1.5, slack=.5, tail=.5, gaps=0., bow=.8):
    """Wire wound round the shape g along the axis a-b: every turn is as wide as g is there. Nothing of g is drawn."""
    a, b = A(a, float), A(b, float); L = np.hypot(*(b - a)); u = unit(b - a); n = perp(u); k = 0.; p = pitch; last = None; cover = []
    while k < L:
        p = np.clip(p * np.exp(r.normal(0, .12)), pitch * .55, pitch * 1.8); k += p
        if r.random() < gaps: k += r.uniform(4, 22)
        e = [np.nan, np.nan]
        for j, (kk, sg) in enumerate(((k, -1), (k + lean, 1))):
            c = a + u * kk; X = LineString([c - n * 400, c + n * 400]).intersection(g)
            if not X.is_empty: v = (np.vstack(lines(X) or [np.array(X.representative_point().coords)]) - c) @ n; e[j] = (v.min() if sg < 0 else v.max()) + sg * slack
        if np.isnan(e).any(): continue
        t = np.linspace(0, pi, 20); y = (e[0] + e[1]) / 2 - np.cos(t) * (e[1] - e[0]) / 2; x = k + lean * (1 - np.cos(t)) / 2 + bow * np.sin(t); q = a + u * x[:, None] + n * y[:, None]; s.line(q, z, w); last = q; cover.append(q)
    if last is not None and r.random() < tail:
        i = r.choice([0, -1]); d = (last[i] - last[1 if i == 0 else -2]); d = unit(d) * .5 + u; v = np.linspace(0, 1, 16)[:, None]; l = r.uniform(8, 34); s.line(last[i] + d * l * v + n * r.normal(0, 9) * v ** 2, z, w)
    return cover

def bodyaxis(g):
    q = A(g.minimum_rotated_rectangle.exterior.coords)[:4]; e = [np.hypot(*(q[1] - q[0])), np.hypot(*(q[2] - q[1]))]
    return ((q[0] + q[1]) / 2, (q[2] + q[3]) / 2) if e[1] > e[0] else ((q[1] + q[2]) / 2, (q[3] + q[0]) / 2)

def wound(seed, big=150, layers=1, pitch=.9, gaps=0., cross=False, size=(300, 218)):
    """A body wound from end to end, and left out. Every further layer is wound on the layer before it, not on the body."""
    r = rg(seed, 11); s = Sh(seed); g = hidden(r, (size[0] / 2, size[1] / 2), big); a, b = bodyaxis(g); 
    def copy(q, i):
        g, a, b = q; q0 = wind(s, g, a, b, r, pitch, z=i, gaps=gaps); h = unary_union([LineString(c).buffer(1) for c in q0]) if q0 else g; h = g.union(h)
        u, v = r.uniform(.05, .4), r.uniform(.6, .95); a2, b2 = a + (b - a) * u, a + (b - a) * v
        if cross: m = (a + b) / 2 + (b - a) * r.uniform(-.3, .3); d = perp(b - a) * .8 + (b - a) * r.normal(0, .25); a2, b2 = m - d, m + d
        return h, a2, b2
    carry((g, a, b), copy, layers + 1); return s.out(size)

def lashed(seed, n=4, w=6., what="arms", kept=(), pins=True, curves=False, pitch=.9, size=(300, 218), splice=0):
    """The chain of arms stopped at one moment, every arm wound with wire, and the arms left out."""
    r = rg(seed, 12); s = Sh(seed); C, S = chain(r, n, size); j = r.integers(240)
    for i in range(n):
        a, b = C[i][j], C[i + 1][j]; ww = w * r.uniform(.6, 1.8); g = slot(a, b, ww)
        for _ in range(splice): f, l = r.uniform(.1, .6), r.uniform(.2, .45); d = perp(unit(b - a)) * ww * r.choice([-1, 1]) * r.uniform(.5, 1.1); g = g.union(bar(a + (b - a) * f + d, a + (b - a) * (f + l) + d * r.uniform(.2, 1.4), ww * r.uniform(.5, 1.1)))
        if i in kept: s.part(g, i * 3, solid=True)
        else: wind(s, g, a, b, r, pitch, z=i * 3, tail=.3); s.bo.append((g, i * 3 - .5))
        if pins: s.part(disc(S[i], ww * .75), i * 3 + 1); s.part(disc(b, ww * .3), i * 3 + 1)
        if curves: s.part(LineString(C[i + 1]).buffer(ww * .3, 16), -50 + i, solid=False)
    return s.out(size)

def room(seed, n=4, w=7., plate="sheet", arms_=False, size=(300, 218), wall=0., stops=0):
    """Everywhere the arms go in one full turn, cut out of a block. The arms are left out."""
    r = rg(seed, 13); s = Sh(seed); C, S = chain(r, n, size, pad=22); G = []; ks = range(0, 240, 2) if not stops else np.linspace(0, 240, stops + 1).astype(int)[:-1]
    for i in range(n): ww = w * r.uniform(.6, 1.5); G.append(unary_union([slot(C[i][k], C[i + 1][k], ww) for k in ks]))
    g = unary_union(G); g = g if stops else g.buffer(.4).simplify(.05)
    if plate == "sheet": s.part(box(*g.bounds).buffer(9, join_style=2).difference(g))
    elif plate == "case": s.part(g.buffer(wall or 4, join_style=2).difference(g))
    elif plate == "each":
        for i, h in enumerate(G): s.part(h.buffer(.4).simplify(.05), i, solid=False)
    else: s.part(g)
    if arms_:
        j = r.integers(240)
        for i in range(n): s.part(slot(C[i][j], C[i + 1][j], w * .6), 5 + i, solid=False); s.part(disc(S[i], w * .4), 20 + i)
    return s.out(size)

def held(seed, n=26, w=(3, 8), wire=True, size=(300, 218)):
    """Rods pushed in against the room the arms need; the ends that got there are bound. No arms, no room."""
    r = rg(seed, 14); s = Sh(seed); C, S = chain(r, 3, size, pad=45, reach=(5, 30)); G = unary_union([slot(C[i][k], C[i + 1][k], 6) for i in range(3) for k in range(0, 240, 4)]); made = [G]; c0 = A(G.centroid.coords[0]); E = max(np.ptp(G.exterior.coords if G.geom_type == "Polygon" else C[1], 0))
    for i in range(n):
        th = r.choice(4) * pi / 2 + r.normal(0, .05); u = A([np.cos(th), np.sin(th)]); q = c0 + perp(u) * r.uniform(-.5, .5) * E; b = r.uniform(*w); stop = unary_union(made); d = 240.
        while d > -90 and not bar(q + u * d, q + u * (d + 3), b).intersects(stop): d -= .5
        if d <= -90 or d > 150: continue
        d += .8; g = bar(q + u * d, q + u * 420, b)
        if g.intersects(stop): continue
        made.append(g); s.part(g)
        if wire and r.random() < .5: k = d + r.uniform(4, 40); wind(s, g, q + u * k, q + u * (k + r.uniform(6, 30)), r, 1., z=2)
    return s.out(size)

if __name__ == "__main__":
    J = [("wound-a", 1, wound, {}), ("wound-b", 2, wound, dict(layers=3, pitch=1.3)), ("wound-c", 3, wound, dict(layers=2, cross=True)), ("wound-d", 4, wound, dict(gaps=.08, big=190)),
         ("lash-a", 1, lashed, {}), ("lash-b", 2, lashed, dict(splice=3, n=3, w=9.)), ("lash-c", 3, lashed, dict(kept=(0, 2), curves=True)), ("lash-d", 4, lashed, dict(n=7, w=4., splice=1, pins=False)),
         ("room-a", 1, room, {}), ("room-b", 2, room, dict(plate="case", n=3)), ("room-c", 3, room, dict(plate="bare", n=5, w=4.)), ("room-d", 4, room, dict(stops=7, n=3)), ("room-e", 5, room, dict(plate="each", n=3)), ("held-a", 1, held, {}), ("held-b", 2, held, dict(n=60, w=(2, 5)))]
    for n, s, f, k in J: go("o-2-" + n, s, f, **k)
