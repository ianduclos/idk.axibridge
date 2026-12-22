from r11_shape_8 import *
W, H = 640, 900; fr = sbox(0, 0, W, H); at = (430, 560)
a = aff.translate(bodyno(15, 1380, 14, turn=97), *at)
# same frame for the later one: body number 15 centred by the early one's box
n, k = src[15]; L = one_line(tangle(n, 370., 0., k), 1, 4)[0][0]; e, l = [whole(x) for x in slack(L, (14, 230))]; f = lambda g: aff.rotate(aff.scale(g, 1380 / 370, 1380 / 370, origin=(0, 0)), 97, origin=(0, 0)); x0, y0, x1, y1 = f(e).bounds; mv = lambda g: aff.translate(f(g), at[0] - (x0 + x1) / 2, at[1] - (y0 + y1) / 2).buffer(0).intersection(fr); e, l = mv(e), mv(l)
print(e.area / W / H, l.area / W / H, e.intersection(l).area / W / H)
out = hatch(e.intersection(l), INK, .95, .8, .06) + hatch(e.difference(l), INK, 2.85, .8, .06) + hatch(l.difference(e), RED, 2.1, .6, 1.42)
look("q09", out, (W, H)); 
if "put" in sys.argv: put("q09-what-the-comb-becomes", out, (W, H), "One shape from an old rope drawing, far larger than the paper. Black is the line stopped early, red the ground the same line takes if it goes slack for longer. Open black is what it will lose.")
