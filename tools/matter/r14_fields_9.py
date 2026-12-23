"""Q15: the melting rope again, for real pens, each pen breaking by its own habit.  Q16: taps only.  Q17: sheets without edges.  Q18: a line that frays."""
from r14_fields_lib import *
def a15():
    "The moire of the melting rope, but each pen has its own habit. Yellow never lifts. Red works in long shifts: it stops dead at the border of a slow weather and starts dead at the next. Blue breaks into beats exactly where it lies on top of red, so the moire's dark bands are eaten into dashes and its open bands stay whole."
    W, H = L.A2; p = 1.6; Z = old("rope/c-page", (-10, -30, 610, 480)); w = weather(3, W, H, 45); f = melt(Z, W, H, 9, 3, 28, lambda z: (430 - z[:, 0]) / 380 + .35 * w.at(z)); s = weather(24, W, H, 38)
    F = Field(-.1, p, lambda q: np.c_[0 * q[:, 0], 9 * w.at(q)]); M, w0, s0 = F.at(f), F.at(w.at), F.at(s.at); y, r, b = 5.5 * p * M, -3.5 * p * M + 1.6 * p * w0, 0 * M
    t = (r - b) / p; near = np.abs(t - np.round(t)) * 2                                   # 0 where red lies on blue, 1 half way between
    d = .42 + 1.1 * ease((near - .22) / .5); d = np.where(d > 1.02, 1.02, d); S = F.lay("#E9B824", .7, y); S += F.lay("#D8412F", .5, r, np.minimum(.42 - s0, s0 + .75) * 9, least=3)
    k = F.s / 6.5; g = np.where(d >= 1, 1, d) / 2 - np.abs(k - np.round(k)) + np.where(d >= 1, .1, 0); return S + F.lay("#2358A6", .5, b, g, least=.2), L.A2
def a16():
    "Nothing but taps. Two pens of 1.5 mm touch the paper in the same grid of points, one of them a hair wider and turned; a hidden body moves both apart. Roses form by themselves, and where the drawing passes they are dragged along."
    size = (420, 594); W, H = size; Z = chimera(35, W, H, 3, 1.); m = melt(Z, W, H, 15, 6, 30, lambda q: 1 - q[:, 1] / 520); w = weather(2, W, H, 60); e = frame((34, 40, 34, 40), size); S = []
    for c, an, p, k in (("#F0A020", .30, 3.0, 1.), ("#274B9F", .335, 3.03, -1.)):
        i, j = np.meshgrid(np.arange(-170, 171), np.arange(-200, 201)); q = np.c_[(i + .5 * (j % 2)).ravel() * p, j.ravel() * p * .866]; R = A([[np.cos(an), np.sin(an)], [-np.sin(an), np.cos(an)]]); q = q @ R + A(size) / 2
        q = q[e(q) > -20]; q = q + k * np.c_[4.2 * m(q), 2.6 * m(q)] + k * 3.2 * np.c_[w.at(q), w.at(q)]; q = q[e(q) > .8]; S += [dict(p=np.array([x, x + [.12, 0]]), w=1.5, c=c) for x in q]
    return S, size
def a17():
    "Three sheets of rows that cross. None has an edge: each pen's beats get shorter until they are dots, and then nothing. Every sheet has its own beat, and one hidden line pushes all three."
    W, H = L.A2; Z = haze(hand("marden", 15, 1.8, (110, 70, 370, 280)), W, H, 14, 8); S = []
    push = lambda R, k: lambda q: k * 19 * Z.slope(q)                  # smooth: a push down the slope of a blurred line, never a jump
    for i, (c, an, P, at, R, seed) in enumerate((("#E0633A", .22, 7., (205, 200), 178, 2), ("#2C8C84", -.5, 11., (385, 262), 160, 14), ("#5B3A8C", 1.25, 5., (345, 165), 138, 31))):
        w = weather(seed, W, H, 50); u = weather(seed + 5, W, H, 40); F = Field(an, 1.75, lambda q: np.c_[12 * w.at(q), 14 * w.at(q)] + push(26, [9., -8., 11.][i])(q), edge=frame(14)); r = np.hypot(*(F.p - A(at)).transpose(2, 0, 1)) / R
        d = 1.55 - 1.5 * r ** 1.6 + .5 * F.at(u.at); d = np.clip(d, 0, 1.7); S += F.lay(c, .5, None, F.clock(F.s / P + .5 * (F.j % 2) + F.at(u.at), np.where(d < .06, 0, d)))
    return S, L.A2
def a18():
    "One grey-violet pen lays every row four times. At the ends the four lie on one line and make it dark; towards the hidden body they come apart, each a little further than the last, and the dark line frays into a grey cloth. The ink is the same everywhere."
    size = (420, 594); W, H = size; w = weather(41, W, H, 55); v = weather(19, W, H, 45); Z = hand("mime_mantis", 21, 1.8, (60, 110, 300, 380)); m = haze(Z, W, H, 44, 17)
    F = Field(.62, 3.9, lambda q: np.c_[10 * v.at(q), 26 * w.at(q)], size, edge=frame((34, 34, 34, 34), size)); a = F.at(m.at); c = F.at(v.at); S = []; o = np.clip(1.5 * a - .16 + .15 * c, 0, 1.4)
    for i in range(4): S += F.lay("#9A7FA8", .5, (i - 1.5) * o * (.98 + .35 * np.sin(F.s / 37 + i * 2.1 + F.j * .02)) * (1 + .6 * o))
    return S, size
if __name__ == "__main__":
    for f in sys.argv[1:]: S, z = globals()[f](); show(f, S, z, [(200, 200, 110, 80)])
