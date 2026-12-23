"""Q12: a clock that does not recover.  Q13: breaks handed down from row to row.  Q14: a sheet that is nearly solid."""
from r14_fields_lib import *
def a12():
    "Every row starts on time at the left. Inside the hidden body the pen's clock runs slow, and it never makes up the loss: so the body is small, and what one sees is the delay it leaves behind it, all the way to the right edge."
    W, H = L.A2; w = weather(34, W, H, 70); F = Field(.0, 1.5, lambda q: np.c_[0 * q[:, 0], 10 * w.at(q)], edge=frame((26, 30, 26, 30))); Z = chimera(17, W, H, 2, .62); Z = fit(Z, (60, 70, 210, 280)); g = np.clip(F.at(haze(Z, W, H, 15, 2.5).at) * 1.5, 0, 1); S = []; x = F.p[..., 0]
    for col, P, k, d, o in (("#EFA21A", 27, .95, .72, 0), ("#C2334D", 27, .62, .5, .0), ("#123B4A", 27, .35, .22, .0)):
        S += F.lay(col, .5, o, F.clock(np.cumsum((1 - k * g) * F.step, axis=1) / P, d), least=.3)
    return S, L.A2
def rivers(F, r, every, drift, wild, near, far, start):
    "Breaks that travel down the rows. Each row inherits the breaks above it, a little displaced; two that meet become one, a stretch without any opens a new one."
    M = len(F.p); out = []; b = np.sort(start); lo, hi = F.s[0, 0], F.s[0, -1]
    for j in range(M):
        out.append(b.copy()); b = b + drift(j, b) + wild(j, b) * r.normal(0, 1, len(b)); b = np.sort(b[(b > lo) & (b < hi)])
        if len(b) > 1: k = np.r_[True, np.diff(b) > near]; b = b[k]
        e = np.r_[lo, b, hi]; gap = np.diff(e); i = np.flatnonzero((gap > far) & (r.random(len(gap)) < .25)); b = np.sort(np.r_[b, e[i] + gap[i] * r.uniform(.35, .65, len(i))])
    return out
def a13():
    "One brown and one green-blue pen. No clock at all: each row takes over the breaks of the row above, slightly moved. Where two breaks meet they become one, where a line gets too long it cracks. The breaks run through the sheet like water; the hidden drawing is a slope they feel."
    size = (420, 594); W, H = size; Z = hand("hokusai", 14, 2., (50, 90, 330, 400)); G = haze(Z, W, H, 40, 14); w = weather(9, W, H, 60); S = []
    for col, seed, k, far, o, cut in (("#B5562B", 1, 1., 62, 0., 1.5), ("#1C5A6B", 2, -.8, 46, .62, 1.3)):
        F = Field(0, 1.25, lambda q: np.c_[0 * q[:, 0], 14 * w.at(q)], size, edge=frame((30, 36, 30, 36), size)); r = np.random.default_rng(seed); sx = lambda j, b: np.c_[np.interp(b, F.s[j], F.p[j, :, 0]), np.interp(b, F.s[j], F.p[j, :, 1])]
        R = rivers(F, r, 1, lambda j, b: np.clip(120 * k * G.slope(sx(j, b))[:, 0], -2.4, 2.4) if len(b) else b, lambda j, b: .28, 3.2, far, r.uniform(F.s[0, 0], F.s[0, -1], 14))
        g = np.stack([np.min(np.abs(F.s[j][:, None] - np.r_[b, 1e4][None]), axis=1) - cut / 2 - .25 for j, b in enumerate(R)]); S += F.lay(col, .5, o, g, least=1)
    return S, size
def a14():
    "A 2 mm yellow pen, its rows set so close that they just touch. A hidden drawing pushes them by less than half a millimetre: where they are pressed together a dark seam appears, where they are pulled apart a hair of paper shows. A 1.5 mm rose pen does the same over part of it, at another angle."
    size = (420, 594); W, H = size; Z = chimera(71, W, H, 3, 1.); m = melt(Z, W, H, 14, 5, 24, lambda q: q[:, 1] / 594); w = weather(11, W, H, 55); v = weather(38, W, H, 60); S = []
    F = Field(1.45, 2.14, None, size, edge=frame((36, 40, 36, 40), size)); S += F.lay("#FFD02E", 2., 7. * F.at(m) + 6 * F.at(w.at))
    G = Field(1.36, 1.62, None, size, edge=frame((36, 40, 36, 40), size)); S += G.lay("#F0637C", 1.5, -6. * G.at(m) + 7 * G.at(v.at), G.at(lambda q: v.at(q) + .9 * m(q) - .25), least=3)
    return S, size
if __name__ == "__main__":
    f = sys.argv[1]; S, z = globals()[f](); show(f, S, z, [(200, 200, 110, 80)])
