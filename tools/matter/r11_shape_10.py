from r11_shape_8 import *
W, H = 940, 640; fr = sbox(0, 0, W, H); n, k = src[21]; z = 1250; a = np.deg2rad(-35)
p = one_line(tangle(n, 370., 0., k), 1, 4)[0][0]; p = p * z / 370 @ A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); p += A([540, 250]) - (p.min(0) + p.max(0)) / 2
p0 = slack(p, (10,), 1.)[0]; tr, into, end = journeys(p0, 5200, 1.7, 1.); g0, g1 = whole(p0).intersection(fr), whole(end).intersection(fr); print(tr.shape, g0.area / W / H, g1.area / W / H)
near = [i for i, x in enumerate(tr) if ((x > -30) & (x < [W + 30, H + 30])).all(1).any()]; paths = uncrowd([tr[i] for i in near], W, H, .6, 2)
out = [s for i, x in zip(near, paths) if len(x) > 6 for s in P([x], RED if into[i] else BLUE, .4)]
out = keep(out, lambda q: (q > 0).all(1) & (q < [W, H]).all(1)) + hatch(g0.intersection(g1).buffer(-1.5), INK, .95, .8, -.35); print(ink_time(out))
look("q10", out, (W, H))
if "put" in sys.argv: put("q10-the-shape-and-its-cost", out, (W, H), "Black: where the body stayed. Red: the way it went while giving up its corners. Blue: the way it went while filling its bays. A path stops where two others already lie, so no seam is drawn to death.")
