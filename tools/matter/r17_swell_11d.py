from r17_swell_11c import *
def go3(nm, g, x_top, x_bot, s0, s1, xb, xe, lean2, a1, a2, col, size=L.A2, boxes=()):
    "The place where the black rows change sides is one sharp line at the top and spreads to s1 mm at the bottom."
    H = size[1]; y = np.linspace(-20, H + 20, 200); u = y / H; B = (11, 11, size[0] - 22, H - 22); pl = lambda x: shapely.Polygon(np.r_[np.c_[x, y], [(-190, H + 20), (-190, -20)]])
    S = swap(rows(B, .6, .5, INK, a1), g, lambda t: pl(x_top + (x_bot - x_top) * u + (s0 + (s1 - s0) * np.clip(u, 0, 1) ** 1.7) * (t - .5))) + inside(rows(B, .98, .7, col, a2), pl(xe + lean2 * (y - H / 2)).difference(pl(xb + lean2 * (y - H / 2)))); show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    for nm, h, sd, box, turn, fl in [("q11d", "mime_monkey_hands", 5, (-60, -50, 700, 520), 0, (1, 1)), ("q11e", "matisse", 4, (-40, -60, 660, 540), -.4, (1, 1)), ("q11f", "dance_levitation", 5, (-60, -30, 720, 480), 0, (1, 1))]:
        go3(nm, limb_(h, sd, 1.3, box, turn, 3, 30, fl, 50), 250, 330, 3, 260, 150, 505, .12, -.1, .7, "#8B7EC8")
    if len(sys.argv) > 1: L.save(sys.argv[1], go3("q11d", limb_("mime_monkey_hands", 5, 1.3, (-60, -50, 700, 520), 0, 3, 30, (1, 1), 50), 250, 330, 3, 260, 150, 505, .12, -.1, .7, "#8B7EC8"), "One line in four states: paper in the black, lilac in the black, black in the lilac, black on paper. The black rows change sides, all at once at the top, each at its own place further down.", T)
