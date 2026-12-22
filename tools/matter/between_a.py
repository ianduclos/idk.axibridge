from between import *
from shapely import affinity
from shapely.geometry import Point, box as sb
def blob(q, w): return Shape(shapely.buffer(shapely.geometry.MultiLineString([res(p, 1.) for p in q]), w))

def a01_rope_under_it():
    "Rope's best sheet lies under the page and drags red along its own direction, blue away to its side."
    W, H = 300, 218; s = rows("crook", W, H, 4, 3); r = Wire(old("rope/final-f-past-7", (14, 14, 272, 190)))
    def al(q): d, t, n, k, u = r.near(q); return t * (2. * ease(1 - d / 9))[:, None]
    def aw(q): d, t, n, k, u = r.near(q); return n * (k * 1.6 * ease(1 - d / 7))[:, None]
    return pen(s, RED, .4, al) + pen(s, BLUE, .4, aw) + pen(s, INK, .4), (W, H)

def a02_one_hand_big():
    "One Matisse line, much too large for the sheet. Its two sides belong to two pens."
    W, H = 218, 300; s = rows("step", W, H, 4.3, 3.6); r = Wire(hand("matisse", 11, 2.5, (-40, -10, 300, 330)))
    def side(z, v):
        def f(q): d, t, n, k, u = r.near(q); return n * ((k == z) * v * ease(1 - d / 26))[:, None]
        return f
    return pen(s, RED, .42, side(1, 1.9)) + pen(s, BLUE, .42, side(-1, -1.9)) + pen(s, INK, .42), (W, H)

def a03_only_the_quarrel():
    "The sheet is drawn only where the pens disagree. Where they agree there is nothing."
    W, H = 300, 218; s = rows("crook", W, H, 4, 3); r = Wire(hand("dance_levitation", 3, 4, (20, 16, 262, 186))); near = lambda q: r.near(q)[0] < 8.5
    def f(z): return lambda q: (lambda d, t, n, k, u: (t * z[0] + n * z[1]) * ease(1 - d / 8.5)[:, None])(*r.near(q))
    return keep(pen(s, RED, .42, f((1.7, .5))) + pen(s, BLUE, .42, f((-.9, 1.5))) + pen(s, INK, .42), near), (W, H)

def a04_turned_a_little():
    "Two big plain things. Inside each, one pen has been turned three degrees around the thing's middle."
    W, H = 300, 218; s = rows("flat", W, H, 4, 1, rowh=2.2); s = s + [res(A([[x, 6], [x, H - 6]]), .5) for x in np.arange(7, W - 5, 2.2)]
    a = Shape(affinity.rotate(sb(28, 40, 178, 250), 17)); b = Shape(Point(214, 74).buffer(62))
    return pen(s, RED, .32, lambda q: turn(q, a.c, .052) * a.inside(q, 3)[:, None]) + pen(s, BLUE, .32, lambda q: turn(q, b.c, -.07) * b.inside(q, 3)[:, None]) + pen(s, INK, .3), (W, H)

def a05_whole_steps():
    "The hidden hand lifts red by whole rows. Where the lift is exactly a row the pens agree again, so its height shows as rings."
    W, H = 300, 218; p = 3.4; s = rows("key", W, H, p, 2.6, rowh=p); r = Wire(hand("river_meander", 3, 4, (40, 30, 220, 160)))
    def f(q): d = r.near(q)[0]; h = np.exp(-(d / 17) ** 2) * 5; return np.c_[0 * h, -h * p]
    return pen(s, RED, .46, f) + pen(s, INK, .4), (W, H)

def a06_agree_only_here():
    "Black and red draw different marks. Only over the hidden thing does red learn black's."
    W, H = 218, 300; a, b = [res(MARKS[k], .001) for k in ("crook", "key")]; g = Shape(shapely.union_all([affinity.rotate(sb(60, -30, 128, 210), 24), Point(150, 214).buffer(50)])); n = 60
    ra, rb = [np.c_[np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(z)), z[:, 0]), np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(z)), z[:, 1])] for z in (a, b)]
    def m(i, j, u, v): w = g.inside(A([[u * W + 2.5, v * H]]), 16)[0]; return rb * (1 - w) + ra * w
    return pen(rows(m, W, H, 5, 3.9, d=.25), RED, .45) + pen(rows(ra, W, H, 5, 3.9, d=.25), INK, .42), (W, H)

def a07_no_black():
    "Red and blue only. Where nothing is hidden they make one dark sheet; a solid pulls them apart."
    W, H = 300, 218; s = rows("latch", W, H, 5, 3.6); r = Wire(old("edge/a-solids-3", (-20, -30, 330, 280)))
    def f(z): return lambda q: (lambda d, t, n, k, u: (t * 1.3 + n * k[:, None] * .9) * (z * ease(1 - d / 10))[:, None])(*r.near(q))
    return pen(s, RED, .55, f(1)) + pen(s, BLUE, .55, f(-1)), (W, H)

def a08_where_it_was():
    "One shape that moved across the sheet. Each pen saw it at a different moment."
    W, H = 300, 218; s = rows("crook", W, H, 3.6, 2.7); g = affinity.scale(Polygon(res(hand("hokusai", 7, 1.2, (0, 0, 120, 150))[0], 1)).buffer(0).buffer(3), 1, 1); out = []
    for i, c in enumerate((YELLOW, RED, BLUE)):
        h = Shape(affinity.translate(affinity.rotate(g, i * 14), -10 + i * 74, 34 + i * 8 - i * i * 9)); out += pen(s, c, .42, lambda q, h=h, i=i: h.inside(q, 5)[:, None] * [1.3 - i * .4, -1.2 + .9 * i])
    return out + pen(s, INK, .36), (W, H)

def a09_stretched():
    "Inside the thing red's marks are four in the hundred wider, so they fall out of step and back into it."
    W, H = 218, 300; s = rows("tooth", W, H, 3.2, 2.7); g = Shape(affinity.rotate(sb(-20, 70, 190, 262), -11).difference(Point(128, 160).buffer(34)))
    return pen(s, RED, .42, lambda q: (q - [30, 60]) * [.045, .02] * (g.d(q) > 0)[:, None]) + pen(s, INK, .4), (W, H)

def a10_the_sheet_is_a_drawing():
    "No rows. The sheet itself is one Gesture hand, drawn by three pens, and a plain box moves two of them."
    W, H = 300, 218; s = [res(p, .4) for p in hand("mime_mantis", 5, 7, (14, 12, 272, 194))]; a = Shape(affinity.rotate(sb(70, 20, 168, 190), 9)); b = Shape(affinity.rotate(sb(140, 90, 290, 150), -14))
    return pen(s, RED, .7, lambda q: (a.d(q) > 0)[:, None] * A([5., -3.])) + pen(s, BLUE, .7, lambda q: (b.d(q) > 0)[:, None] * A([-4., 5.])) + pen(s, INK, .7), (W, H)

def a11_opposite_shoves_cancel():
    "Two things shove the same pen in opposite ways. Where they overlap it is back in place, so the overlap is a hole."
    W, H = 300, 218; s = rows("crook", W, H, 3.6, 2.8); a = blob(hand("river_oxbow", 4, 2.4, (10, 20, 210, 170)), 15); b = blob(hand("marden", 9, 1.6, (90, 6, 200, 206)), 13)
    f = lambda q: (a.inside(q, 3) - b.inside(q, 3))[:, None] * [1.5, 1.4]
    return pen(s, MAGENTA, .5, f) + pen(s, INK, .4), (W, H)

def a12_two_eyes():
    "Red for one eye, cyan for the other. A river hand stands in front of the sheet, a disc behind it. Try red and cyan glasses."
    W, H = 300, 218; s = rows("step", W, H, 6, 4.6); r = Wire(hand("river_bend", 5, 4, (24, 24, 250, 170))); g = Shape(Point(92, 118).buffer(70))
    z = lambda q: 1.5 * r.band(q, 15) - 1.1 * g.inside(q, 2) * (1 - r.band(q, 15))
    return pen(s, "#FF4B3E", .5, lambda q: np.c_[z(q), 0 * z(q)]) + pen(s, "#2BC4C9", .5, lambda q: np.c_[-z(q), 0 * z(q)]), (W, H)
if __name__ == "__main__": main(globals())
