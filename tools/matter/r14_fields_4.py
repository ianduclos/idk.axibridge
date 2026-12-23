"""Q4: one pen, one scale of tone made of breaks: nothing, dots, dashes, the whole line, dark joints, the line laid twice.  Q5: equal ink everywhere, only the order of the breaks changes."""
from r14_fields_lib import *
def a04():
    "One dark blue pen of 0.5 mm. The only thing that changes is how long each beat lasts: from a dot, through dashes, to beats so long that they overlap the next ones and go dark. The hidden body is the long end, the empty paper the short end."
    size = (420, 594); W, H = size; w = weather(31, W, H, 60); v = weather(8, W, H, 45)
    F = Field(-1.15, 1.45, lambda q: np.c_[20 * w.at(q), 12 * v.at(q)], size, edge=frame(12, size))
    Z = chimera(41, W, H, 4, .95); a = haze(Z, W, H, 15, 5); b = haze(Z, W, H, 40, 26); c = A([W * .5, H * .5])
    q = lambda z: 2.3 * a.at(z) ** 1.3 + 1.5 * b.at(z) + .35 * v.at(z) - 1.6 * np.clip(np.hypot(*((z - c) / [W * .5, H * .5]).T) - .35, 0, 2) ** 1.4 - .1
    d = np.clip(F.at(q) - 2.2 * np.clip(1 - F.edge(F.p) / 55, 0, 1) ** 1.5, 0, 2.6); return F.lay("#1F3A7A", .5, None, F.clock(F.s / 6.5 + 1.3 * F.at(w.at) + .5 * (F.j % 2), np.where(d < .06, 0, d), 4)), size
def a05():
    "One black pen. Every beat is the same length everywhere, so every part of the sheet holds the same ink. Outside, neighbouring rows keep time with each other; inside the hidden drawing each row keeps its own time."
    W, H = L.A2; F = Field(.04, 1.5, lambda q: np.c_[0 * q[:, 0], 9 * w.at(q)], edge=frame((30, 30, 30, 30))) if (w := weather(16, W, H, 60)) else None
    Z = hand("river_oxbow", 9, 2.2, (70, 60, 450, 300)); g = F.at(haze(Z, W, H, 34, 3).at); r = np.random.default_rng(2).normal(0, 1, F.j.max() - F.j.min() + 1)[F.j - F.j.min()]
    return F.lay("#100F0F", .5, None, F.clock(F.s / 11 + .5 * F.at(w.at) + .013 * F.j + ease(g * 1.6 - .2) * r * .5, .5)), L.A2
if __name__ == "__main__":
    f = sys.argv[1]; S, z = globals()[f](); show(f, S, z, [(150, 200, 110, 80)])
