"""Q19: rows that double. One line in every gap, then one in every new gap, until no gap is left."""
from r14_fields_lib import *
def a19():
    "Two pens of 0.7 mm. Far from the hidden bodies a row stands every 24 mm; coming nearer, one more begins in the middle of every gap, then in the middle of every new gap, five times, until the ink closes. Each doubling is a border. Where the two solid ends meet they are a few degrees apart."
    W, H = L.A2; S = []
    for c, an, seed, off, k in (("#E4502E", .16, 77, (-65, 10), 1.), ("#17504A", .235, 58, (75, -5), 1.)):
        Z = [q + A(off) for q in chimera(seed, W, H, 3, .8)]; m, b, v = haze(Z, W, H, 26, 7), haze(Z, W, H, 60, 34), weather(seed, W, H, 45); w = weather(20, W, H, 70)
        F = Field(an, .75, lambda q: np.c_[0 * q[:, 0], 30 * w.at(q)], edge=frame((28, 26, 28, 26))); j = F.j % 32; o = np.where(j == 0, 0, 5 - np.log2(np.maximum(1, j & -j)).astype(int))      # how many doublings before this row exists
        lev = 3.6 * F.at(m.at) + 3.2 * F.at(b.at) + .7 * F.at(v.at) - .9; S += F.lay(c, .7, None, np.where(o == 0, 1., lev - o + .0), least=2)
    return S, L.A2
if __name__ == "__main__": S, z = a19(); show("a19", S, z, [(200, 200, 110, 80)])
