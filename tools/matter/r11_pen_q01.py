"""One line in rows; the colour changes every so many mm of travel. A wiggle anywhere shifts everything after it."""
from r11_pen_lib import *
def field(W, H, pitch, wig, m=14, amp=.55, wave=2.9, d=.3):
    "One line to and fro over the sheet; wig(xy) 0..1 makes it wiggle, so it uses up more thread there."
    out = []; ys = np.arange(m, H - m, pitch)
    for j, y in enumerate(ys):
        x = np.arange(m, W - m, d); q = np.c_[x, np.full(len(x), y)]; q[:, 1] += amp * wig(q) * np.sin(2 * np.pi * x / wave + (j % 2) * np.pi)
        out.append(q[::-1] if j % 2 else q)
    return np.vstack(out)
if __name__ == "__main__":
    W, H = 820, 580
    a = Shape(shapely.LineString([(150, 60), (250, 210), (210, 330), (420, 400)]).buffer(46)); b = Shape(shapely.Point(620, 190).buffer(85))
    wig = lambda q: np.maximum(ease(a.d(q) / 8), ease(b.d(q) / 8))
    p = field(W, H, 1.5, wig); row = W - 28
    put("q01-yarn", yarn(p, [(RED, 390), (YELLOW, 260), (BLUE, 390), (INK, 60), (GREEN, 494)], .55), (W, H), "one line 300 m long; its colour depends only on how far the pen has travelled, and two hidden shapes only make it wiggle, which uses up more thread")
