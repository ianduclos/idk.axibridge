"""Q10: the pattern enlarged until one pen stroke is a thing.  Q11: nothing is drawn except the places where two fields would meet."""
from r14_fields_lib import *
def a10():
    "Three felt pens of 3 mm, ninety rows. The field is so coarse that every beat is a bar you can count, and the hidden body is only a few bars big: from near, bars; from the other side of the room, a body."
    W, H = L.A2; w = weather(6, W, H, 80); v = weather(15, W, H, 70); Z = chimera(23, W, H, 2, 1.); a_ = melt(Z, W, H, 26, 9, 34, lambda z: z[:, 0] / 700)
    F = Field(-.6, 4.7, lambda q: np.c_[20 * w.at(q), 24 * v.at(q)], edge=frame(20)); a, b, c = F.at(a_), F.at(w.at), F.at(v.at); y = F.s / 46 + .5 * (F.j % 2) * 0 + 1.6 * c; S = []
    for col, k, m, d in (("#FFD23F", 0, 0, .56), ("#F0709A", 1.0, .8 * b, .46), ("#4FA8C5", -.8, .6 * c + .3, .44)): S += F.lay(col, 3., None, F.clock(y + k * a + m, d), least=1.5)
    return S, L.A2
def a11():
    "Two bent fields of lines are never shown. The pen comes down only where a line of the one runs over a line of the other, and draws just that stretch. What is left of both fields is their moire, made of ink on bare paper."
    size = (420, 594); W, H = size; w, v = weather(18, W, H, 60), weather(26, W, H, 45); Z = chimera(44, W, H, 2, 1.1); m = haze(Z, W, H, 40, 16); S = []
    F = Field(1.2, 1.9, lambda q: np.c_[26 * w.at(q), 18 * w.at(q)], size, edge=frame((30, 30, 30, 30), size)); a = F.at(m.at); b = F.at(v.at)
    for col, off, k, gap in (("#D8412F", 0., 1., .30), ("#1F3A7A", .0, -.62, .26)):
        x = k * 3.4 * a + 2.6 * k * b + F.p[..., 1] / 90 * k + F.p[..., 0] / 260; t = x - np.round(x); S += F.lay(col, .7, x * 0 + 1.9 * t * .8, gap / 2 * 1.2 - np.abs(t), least=.4)
    return S, size
if __name__ == "__main__":
    f = sys.argv[1]; S, z = globals()[f](); show(f, S, z, [(200, 200, 110, 80)])
