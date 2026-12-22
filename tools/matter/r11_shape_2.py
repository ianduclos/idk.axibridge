from r11_shape_lib import *
W, H = 600, 820
q, _ = black(9, (20, 20, 560, 780)); p = chain([smooth(x, 3) for x in q])
B = (0, 0, W, H); s = []
for i, (sd, t, c, w) in enumerate(((3, 14, YELLOW, .7), (8, 30, RED, .5), (21, 60, BLUE, .5))):
    g = body(p, sd, t).intersection(sbox(12, 12, W - 12, H - 12)); s += cut(P(straight(B, 1.5, .16, i * .5), c, w), g)
look("q02", s, (W, H)); put("q02-three-verdicts", s, (W, H), "Three pens receive the same tangle and each turns the crossings its own way, so each finds one shape in it. No outline: a shape is only where a pen stops. Dark where all three agree.")
