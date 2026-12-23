"""Q8: the stripes of the beat taken away, so that only the differences between the pens are left.  Q9: a beat that runs faster and faster until the rows lose count and invent shapes."""
from r14_fields_lib import *
def a08():
    "The same three pens on the same rows, but every row starts at a moment of its own, shared by its three pens. The dashes no longer line up into stripes: close up it is noise, and only the disagreement between the pens is left, as slow clouds of colour, dark and paper."
    size = (420, 594); W, H = size; Z = chimera(61, W, H, 3, 1.); m = melt(Z, W, H, 16, 5, 26, lambda q: q[:, 1] / 500 - .15); w = [weather(k, W, H, 70) for k in (4, 29, 13)]
    F = Field(.13, 1.3, lambda q: np.c_[0 * q[:, 0], 16 * w[2].at(q)], size, edge=frame((36, 40, 36, 52), size)); r = np.random.default_rng(5).random(F.j.max() - F.j.min() + 1)[F.j - F.j.min()]; a, b, c = F.at(m), F.at(w[0].at), F.at(w[1].at); y = F.s / 8.5 + r; S = []
    for col, k, x, d in (("#F2C230", 0, 0, .5), ("#D9487D", 1.15, 1.1 * b, .5), ("#1B7F9C", -.75, -1. * c, .5)): S += F.lay(col, .5, None, F.clock(y + k * a + x, d))
    return S, size
def a09(first=False):
    "Straight rows, two pens. Every row beats faster the further it gets from one point. Only one set of rings is in the rule; the ones above and below appear by themselves, where neighbouring rows lose count of each other. A hidden hand jogs the count, and all the echoes are jogged with it. (First try: rings a third of this size, 93000 dots, 12 hours.)"
    W, H = L.A2; F = Field(0, 1.9, edge=frame((26, 26, 26, 26))); q = F.p; Z = hand("marden", 7, 1.6, (90, 50, 430, 320)); g = F.at(haze(Z, W, H, 17, 4).at); S = []
    for col, c, R, o, k in (("#D8412F", (212, 150), 355, -.32, .5), ("#1F3A7A", (385, 262), 330, .32, -.5)):
        d = q - A(c); ph = (d[..., 0] ** 2 * .27 + d[..., 1] ** 2) / R + k * g; S += F.lay(col, .7, o, F.clock(ph, .5), least=.3)
    return S, L.A2
if __name__ == "__main__":
    f = sys.argv[1]; S, z = globals()[f](); show(f, S, z, [(200, 200, 110, 80)])
