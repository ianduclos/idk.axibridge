from r11_shape_8 import *
W, H = 760, 900; q, _ = black(14, (0, 0, 1000, 1000)); q = [x[:, ::-1] * [1, 1] + [-90, -40] for x in q]; L = few_lines(chain([smooth(x, 3) for x in q]), 4, 2, 4); fr = sbox(0, 0, W, H); out = []; done = []
G = sorted([whole(slack(l, (70,))[0]) for l in L], key=lambda g: -g.area); print([int(g.area) for g in G], [[g.contains(h) for h in G] for g in G])
for g, c, pt, w, a in zip(G, (INK, BLUE, RED, YELLOW), (1.05, 1.5, 1.5, 1.2), (.8, .6, .6, .8), (.1, 1.3, -.6, .7)): out += hatch(g.intersection(fr), c, pt, w, a)
stage("q14-four-out-of-one", out, (W, H), "One tangle, its crossings turned until it was four closed lines. None crosses itself or another. Each got its own pen and went slack a little: they keep the edges they once had in common.")
