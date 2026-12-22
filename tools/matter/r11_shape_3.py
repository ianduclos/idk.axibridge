from r11_shape_lib import *
W, H = 600, 820
q, _ = black(9, (30, 60, 520, 700)); p = chain([smooth(x, 3) for x in q]); s0 = ground(W, H, 2.3, .16, 26, 4); s = []; hinge = A([150, 330]); w = weather(12, W, H, 40)
for i, (sd, t, c, a) in enumerate(((3, 14, YELLOW, .5), (8, 30, RED, -.22), (21, 60, BLUE, .1))):
    g = body(p, sd, t); g2 = swing_area(g, a, hinge); s1 = P(bend(s0, lambda q: (2.3 * (i - 1) * .9 * w.at(q))[:, None] * side(.16)), c, [.8, .6, .6][i])
    s += cut(s1, g.union(g2), False) + swing(cut(s1, g), a, hinge)
s = trim(s, W, H); look("q03", s, (W, H)); put("q03-hinge", s, (W, H), "Each pen cuts its own verdict of the tangle out of the same sheet and swings the piece on one common hinge, by its own angle. The hole stays open; the piece covers only its own colour.")
