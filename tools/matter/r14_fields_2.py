"""Q2: one line, three pens in relay. The hidden drawing is an error in the handover: too early, dark; too late, paper."""
from r14_fields_lib import *
def a02():
    "Three pens take turns on the same bent rows and hand each line over exactly, end to end. A hidden body makes each pen early or late: where they overlap it goes dark, where nobody comes the paper stays."
    size = (420, 594); W, H = size; w = weather(12, W, H, 60); w2 = weather(7, W, H, 40)
    F = Field(.35, 1.25, lambda q: np.c_[0 * q[:, 0], 26 * w.at(q)], size, edge=frame(24, size))
    Z = chimera(23, W, H, 3, 1.05); f = melt(Z, W, H, 9, 3, 22, lambda z: .15 + .8 * ease((z[:, 1] - 260) / 260)); b = F.at(f); v = F.at(w2.at); u = F.at(w.at)
    base = F.s / 74 + 1.1 * v + F.j * .004; S = []
    for i, (c, k, e) in enumerate((("#E8B21C", .55, .03), ("#D8412F", -.5, .0), ("#2B63B0", .2, -.02))): S += F.lay(c, .5, None, F.clock(base - i / 3 + k * b, 1 / 3 + e + .22 * b * (1 if i != 1 else .4)))
    return S, size
if __name__ == "__main__":
    S, z = a02(); show("q2", S, z, [(120, 90, 110, 80), (200, 400, 110, 80)])
