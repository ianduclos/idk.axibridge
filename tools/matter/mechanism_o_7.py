"""The steal: a seam is the room one part needs to leave. The stock is whittled by its own taking apart."""
from mechanism_o_lib import *
from mechanism_o_1 import cutline
from mechanism_o_2 import part, KS
from mechanism_o_3 import cutters
def quads(a, b):
    """Everything the outline a covers on its way to b (same points, small move)."""
    o = []
    for r0, r1 in zip([a.exterior, *a.interiors], [b.exterior, *b.interiors]):
        p, q = np.array(r0.coords), np.array(r1.coords)
        for i in range(len(p) - 1):
            h = Polygon([p[i], p[i + 1], q[i + 1], q[i]])
            h = h if h.is_valid else unary_union([Polygon([p[i], p[i + 1], q[i + 1]]).buffer(0), Polygon([p[i], q[i + 1], q[i]]).buffer(0)]); 
            if h.area > 1e-7: o.append(h)
    return o
def sweep(g, moves, clear=.5, stops=0):
    """moves: ('turn', pivot, angle) or ('slide', vector), one after another. stops: only resting places leave a mark."""
    g = max(polys(g), key=lambda p: p.area).simplify(.02); o = [g]; at = g
    for m in moves:
        n = stops if stops else max(2, int(np.ceil(abs(np.degrees(m[2])) / 1.2))) if m[0] == "turn" else 1
        f = (lambda u: af.rotate(at, m[2] * u, origin=tuple(m[1]), use_radians=True)) if m[0] == "turn" else (lambda u: af.translate(at, *(V(*m[1]) * u)))
        K = [f(i / n) for i in range(n + 1)]; o += K
        if not stops:
            for a, b in zip(K[:-1], K[1:]): o += quads(a, b)
        at = K[-1]
    return unary_union(o).buffer(clear, join_style=2) if clear else unary_union(o), at
def leave(r, pcs, order=None, turn=(.25, .9), clear=.5, stops=0, out=None, far=260, greedy=False):
    """Parts leave one by one; each takes from all that remain whatever is in its way."""
    P = [max(polys(p), key=lambda q: q.area) for p in pcs]; n = len(P); order = list(order if order is not None else r.permutation(n)); c0 = np.array(unary_union(P).centroid.coords[0]); gone = []; rest = set(range(n))
    for i in order[:-1]:
        g = P[i]
        if g.is_empty: continue
        c = np.array(g.centroid.coords[0]); d = unit(c - c0 + r.normal(0, 3, 2)); 
        # hinge on the corner of its own outline that is furthest out, turned so that it opens away from the middle
        q = np.array(g.exterior.coords[:-1]); pv = q[np.argsort(-(q @ perp(d)) * r.choice([-1, 1]) - .6 * (q @ d))[0]]; a = r.uniform(*turn); e = c - pv
        a *= np.sign(np.dot(perp(e), d)) or 1; S, at = sweep(g, [("turn", pv, a), ("slide", rotv(d, a * .3) * far)], clear, stops); rest.discard(i)
        if greedy:   # of a few ways out take the one that costs the others most, short of breaking them
            best = -1
            for u in q[r.permutation(len(q))[:5]]:
                for b in (a, -a):
                    d2 = unit(rotv(d, r.normal(0, .4))); S2, at2 = sweep(g, [("turn", u, b), ("slide", rotv(d2, b * .3) * far)], clear, stops); lost = [P[j].intersection(S2).area / max(P[j].area, 1) for j in rest]
                    if lost and max(lost) < .5 and sum(lost) > best: best, S, at, pv, a2 = sum(lost), S2, at2, u, b
        for j in rest:
            h = polys(P[j].difference(S)); P[j] = max(h, key=lambda q: q.area) if h else Polygon()
        gone.append((i, pv, a, at))
    return P, gone, order
def blk(r, W, H, d, gap=0, kinds=KS):
    o = []; part(r, (150 - W / 2, 109 - H / 2, 150 + W / 2, 109 + H / 2), box(150 - W / 2, 109 - H / 2, 150 + W / 2, 109 + H / 2), V(0, 0), d, gap, o, kinds); return [g for g, _ in o if g.area > 25]
def show(s, P, w=.4):
    for p in P:
        if not p.is_empty: s.part(p, 0, w, solid=False)
def g01(seed=1, name="o-g01-two-leave"):
    r = np.random.default_rng(seed); s = Sheet(seed); P, _, _ = leave(r, blk(r, 190, 120, 1, kinds=["tee", "dove", "hook"]), [0, 1], (.6, 1.)); show(s, P); s.save(name, seed=seed)
def g02(seed=2, d=3, name="o-g02-took-itself-apart", W=210, H=140, **k):
    r = np.random.default_rng(seed); s = Sheet(seed); P, _, _ = leave(r, blk(r, W, H, d), **k); show(s, P); s.save(name, seed=seed)
def g05(seed=5, name="o-g05-last-one", d=3):
    """Only the last part, which had to make room for all the others."""
    r = np.random.default_rng(seed); s = Sheet(seed); P, _, o = leave(r, blk(r, 220, 150, d), turn=(.3, .8)); show(s, [max(P, key=lambda p: 0) if 0 else P[o[-1]]]); s.save(name, seed=seed)
def g08(seed=8):
    """A block, and a bar that has to swing in it. The block is what is left."""
    s = Sheet(seed); b = bar((20, 109), (262, 109), 13).union(box(188, 88, 201, 130)); S, _ = sweep(b, [("turn", (138, 112), .42)], .7); S2, _ = sweep(b, [("turn", (138, 112), -.16)], .7); g = box(62, 26, 238, 192).difference(S.union(S2))
    for q in polys(g): s.part(q, 0, .4, solid=False)
    s.part(b, 1, .4); s.cross((138, 112), 5); s.save("o-g08-swing")
def g03(seed=3, name="o-g03-ring-opens", stops=0):
    """A ring whose parts swing out one after another, each on its own end."""
    r = np.random.default_rng(seed); s = Sheet(seed); n = 6; R = 78; xs = (np.arange(n) + r.uniform(-.2, .2, n)) / n * 2 * pi; Q = []; rg = disc((150, 109), R).difference(disc((150, 109), 44))
    for i in range(n):
        a, b = xs[i], xs[(i + 1) % n] + 2 * pi * (i == n - 1); t = np.linspace(a, b, 40); Q.append(rg.intersection(Polygon(np.r_[[(150, 109)], np.c_[150 + 200 * np.cos(t), 109 + 200 * np.sin(t)]])))
    P, _, _ = leave(r, Q, turn=(.4, .9), stops=stops); show(s, P); s.save(name, seed=seed)
def g04(seed=4, name="o-g04-bar-opens", w=34, n=6):
    r = np.random.default_rng(seed); s = Sheet(seed); xs = np.linspace(0, 240, n + 1)[1:-1] + r.uniform(-12, 12, n - 1); rest = box(30, 109 - w / 2, 270, 109 + w / 2); G = []
    for c in cutters(r, xs, r.choice(KS, n - 1), w): l = Polygon(np.r_[[(-99, c[0, 1] * 2)], c, [(-99, c[-1, 1] * 2)]] + [30, 109]).buffer(0); G.append(rest.intersection(l)); rest = rest.difference(l)
    P, _, _ = leave(r, G + [rest], turn=(.3, .8)); show(s, P); s.save(name, seed=seed)
if __name__ == "__main__":
    g01(); g01(6, "o-g01b-two-leave"); g02(); g02(7, 2, "o-g02b-took-itself-apart"); g05(); g05(9, "o-g06-last-one", 2); g03(); g03(6, "o-g07-ring-stops", 5); g04(); g08(); g02(11, 3, "o-g09-stops", stops=4)
