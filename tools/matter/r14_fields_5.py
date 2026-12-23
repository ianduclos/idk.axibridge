"""Q6: a moire of rhythm only: three pens on the very same rows, each beating a little off the others.  Q7: every patch is one more field."""
from r14_fields_lib import *
def a06():
    "Yellow, rose and teal are drawn on exactly the same rows, half on, half off. No line is bent. Where the three beats fall together there are dark dashes and paper; where they fall apart the row fills with colour. The wide bands are the differences between the beats, and the hidden knot bends them."
    W, H = L.A2; Z = hand("river_oxbow", 17, 1.8, (90, 70, 410, 280)); z = tubes(Z, W, H, lambda u: 42 + 10 * np.sin(u * 19), lambda u: 30 * np.sin(u * 9)); h = Grid(z / 72, W, H, 3); w = weather(4, W, H, 70); v = weather(29, W, H, 60)
    F = Field(np.pi / 2 - .09, 1.35, edge=frame((34, 30, 34, 30))); a, b, c = F.at(h.at), F.at(w.at), F.at(v.at); y = F.s / 10.5 + .5 * b + .012 * F.j; S = []
    for col, k, m, d in (("#F2C230", 0, 0, .5), ("#D9487D", 3.1, .9, .5), ("#1B8C8C", -2.0, 1.2, .5)): S += F.lay(col, .5, None, F.clock(y + k * a + m * (c if k > 0 else b) + F.p[..., 0] * k / 900, d))
    return S, L.A2
def a07():
    "One orange pen and one blue. A hidden hill is cut into steps; on every step the whole ground is laid once more, turned by a degree or two, and it stops hard at the step's edge. So every patch has its own moire, and the top is only where most fields lie on each other."
    size = (420, 594); W, H = size; Z = chimera(52, W, H, 3, .9); m, v = haze(Z, W, H, 34, 13), weather(33, W, H, 42); f = lambda q: 1.1 * m.at(q) + .33 * v.at(q); S = []
    for i in range(6):
        F = Field(.9 + .026 * i * (1 if i % 2 else -1), 1.9 - .03 * i, None, size, edge=frame((40, 44, 40, 60), size)); S += F.lay("#F08A24", .7, None, F.at(f) - (.0 + .19 * i) if i else None, least=2)
    for i in range(3):
        F = Field(.9 + .05 - .03 * i, 1.94, None, size, edge=frame((40, 44, 40, 60), size)); S += F.lay("#2B63B0", .5, None, -F.at(f) - (.1 * i - .12), least=2)
    return S, size
if __name__ == "__main__":
    f = sys.argv[1]; S, z = globals()[f](); show(f, S, z, [(200, 200, 110, 80)])
