from r11_shape_lib import *
src = [(h, k) for h, k in (("marden", 3), ("matisse", 7), ("river_oxbow", 5), ("dance_thrusting", 9), ("mime_mantis", 4), ("hokusai", 11), ("ingres", 8), ("aaron", 6), ("marden", 21), ("mime_mantis", 17), ("aaron", 23), ("dance_thrusting", 31))] + [(n, 0) for n in POOL + MECH]
def bodyno(i, box=370., t=25, seed=1, turn=0., mirror=False):
    "Body i of the first sheet of 27, at any size (it goes slack in proportion)."
    n, k = src[i]; g = whole(slack(one_line(tangle(n, 370., 0., k), seed, 4)[0][0], (t,))[0]); g = aff.rotate(aff.scale(g, (-1 if mirror else 1) * box / 370, box / 370, origin=(0, 0)), turn, origin=(0, 0)); x0, y0, x1, y1 = g.bounds; return aff.translate(g, -(x0 + x1) / 2, -(y0 + y1) / 2)
def axis(g): m = A(g.minimum_rotated_rectangle.exterior.coords); e = np.diff(m, axis=0)[:2]; v = e[np.argmax(np.hypot(*e.T))]; return float(np.arctan2(v[1], v[0]))
def hatch(g, c, pitch, w, ang, off=0.): return cut(P(straight(g.bounds, pitch, ang, off), c, w), g, least=.6)
if __name__ == "__main__":
    W, H = 900, 640; out = []; cell = 122; order = list(range(27))
    for i in order:
        g = bodyno(i, 112); x, y = 24 + (i % 7 + .5) * cell, 26 + (i // 7 + .5) * 147; g = aff.translate(g, x, y); out += hatch(g, INK, .55, .6, axis(g) + np.pi / 2)
    put("q08-twenty-seven", out, (W, H), "Twenty-seven old tangles. In each, only the crossings were turned until it was one closed line, and the small squiggles were let go. What is left inside is hatched by one pen, across its long axis.")
