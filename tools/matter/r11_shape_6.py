from r11_shape_lib import *
W, H = 860, 620; pt = 2.4; an = .5; r = np.random.default_rng(2)
B = [("rope/final-run-past-25", 620, -.4, (330, 300), 3), ("solids/f-12", 560, 1.2, (560, 330), 5), ("mime_mantis", 600, .5, (600, 260), 17), ("solids/f-s02-13", 520, 2.2, (250, 340), 1), ("rope/c-page", 430, .9, (470, 420), 2)]
G = []
for n, z, a, c, sd in B: g = body(tangle(n, z, a, sd), sd, 40); x0, y0, x1, y1 = g.bounds; G.append(aff.translate(g, c[0] - (x0 + x1) / 2, c[1] - (y0 + y1) / 2))
n = [mask(g, W, H, 4) for g in G]; k = np.sum(n, 0); print([round(float((k == j).mean()), 2) for j in range(6)])
pens = [INK, RED, BLUE]; out = []; w = weather(6, W, H, 60)
level = [sbox(-99, -99, W + 99, H + 99)] + [shapely.Polygon()] * 2
for g in G: level = [level[j].difference(g).union(level[j - 1].intersection(g)) for j in range(3)]
s0 = straight((-60, -60, W + 60, H + 60), pt, an); s0 = [res(p, .8) for p in s0]
for j in range(3): out += cut(P(bend(s0, lambda q: (30 * w.at(q) + j * pt / 3)[:, None] * side(an)), pens[j], [.7, .8, .8][j]), level[j])
out = trim(out, W, H); look("q06", out, (W, H)); put("q06-three-make-nothing", out, (W, H), "Five shapes lie over one ground. Each only pushes the lines on by a third of a step, into the next pen. Where three overlap, the step is whole again and the ground closes over them. No line crosses another.")
