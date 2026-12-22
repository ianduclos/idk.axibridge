from r11_shape_lib import *
W, H = 660, 920; r = np.random.default_rng(5); ed = weather(31, W, H, 30)
names = [("rope/final-run-past-25", 250), ("solids/f-12", 200), ("rope/c-page", 235), ("solids/f-s02-13", 215), ("dance_thrusting", 190), ("edge/a-solids-2", 165), ("xray/e05", 190), ("solids/f-06", 150)]
occ = np.zeros((int(500 / 2), W // 2), bool); bodies = []
for n, z in names:
    p = tangle(n, z, seed=9); V = [body(p, sd, t) for sd, t in ((1, 12), (5, 22), (9, 34))]; g = unary_union(V); x0, y0, x1, y1 = g.bounds
    for _ in range(4000):
        mv = A([r.uniform(14 - x0, W - 14 - x1), r.uniform(14 - y0, 490 - y1)]); m = nd.binary_dilation(mask(aff.translate(g, *mv), W, 500), iterations=2)
        if not (m & occ).any(): occ |= m; bodies.append([aff.translate(v, *mv) for v in V]); break
    else: print("no room", n)
print(len(bodies)); pile = np.zeros((H // 2, W // 2), bool); lay = []
for V in sorted(bodies, key=lambda v: -v[0].area):
    a, mv, o = fall(pile, unary_union(V), W, H - 16, rng=r); lay.append((V, a, mv, o)); pile |= mask(carry_area(unary_union(V), a, mv, o), W, H)
C = [(YELLOW, .7), (RED, .5), (INK, .35)]; s0 = ground(W, H, 2.2, -.1, 22, 8); w = weather(3, W, H, 38); out = []
for i, (c, wd) in enumerate(C):
    s1 = P(bend(s0, lambda q: (2.2 * (.75 * (i - 1) + .8 * (i - 1) * w.at(q)))[:, None] * side(-.1)), c, wd); holes = unary_union([V[i] for V in bodies]); landed = unary_union([carry_area(V[i], a, mv, o) for V, a, mv, o in lay])
    sheet = cut(cut(s1, holes, False), landed, False); out += keep(sheet, lambda q: q[:, 1] < 505 + 26 * ed.at(q) + 9 * i)
    for V, a, mv, o in lay: out += carry(cut(s1, V[i]), a, mv, o)
out = trim(out, W, H, 6); look("q05", out, (W, H)); put("q05-what-fell-out", out, (W, H), "Eight shapes, each found in an old tangle, are cut out of a sheet and have fallen in a heap under their own holes. They lie where they came to rest.")
