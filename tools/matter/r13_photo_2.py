"""r13 photo, 2: shared secrets. A photograph split between pens so that each pen alone knows nothing."""
from r13_photo_lib import *
def bits(m, rng):
    "m[row, cell] 0..1 -> 0/1, the error carried along the row and on to the next, so tone is kept and no pattern grows."
    e = np.zeros((m.shape[0] + 1, m.shape[1] + 2)); o = np.zeros(m.shape, int)
    for j in range(m.shape[0]):
        for i in range(m.shape[1]):
            v = m[j, i] + e[j, i + 1]; o[j, i] = v > .5 + rng.uniform(-.15, .15); d = v - o[j, i]; e[j, i + 2] += d * .5; e[j + 1, i + 1] += d * .3; e[j + 1, i] += d * .2
    return o
def key(rows, cells, rng, stay=.62):
    "Pure chance: each row is a line that keeps to one side for a while and then changes."
    o = rng.integers(0, 2, (rows, cells)); f = rng.random((rows, cells)) < stay
    for i in range(1, cells): o[:, i] = np.where(f[:, i], o[:, i - 1], o[:, i])
    return o
def share(b, cell, pitch, gap, at=(0, 0), bend=None):
    "Each row one unbroken line: 0 runs on the upper side, 1 on the lower."
    o = []
    for j, r in enumerate(b):
        x = np.arange(len(r)) * cell; y = r * gap; q = np.empty((2 * len(r), 2)); q[::2] = np.c_[x, y]; q[1::2] = np.c_[x + cell, y]; q += [at[0], at[1] + j * pitch]; q = q[np.r_[True, np.abs(np.diff(q, axis=0)).sum(1) > 1e-9]]; o.append(bend(res(q, .4)) if bend else q)
    return o
def fair(a): "Same number of every tone."; r = a.ravel().argsort().argsort().reshape(a.shape); return r / r.max()
def cells(a, rows, n, lo=.0, hi=1., g=1.): return lo + (hi - lo) * fair(lay(a, n, rows, 1.)) ** g
def n04_two_strangers():
    "Two pens, each of them pure chance. A photograph exists only where they agree."
    r = np.random.default_rng(4); W, H, p, c = 520., 660., 2., 2.; a = photo("bc-16", (.0, .1, 1, .95)); R, N = int((H - 20) / p), int((W - 20) / c); m = 1 - cells(a, R, N); k = key(R, N, r, .4); b = bits(m, r)
    return ink(share(k, c, p, 1., (10, 10)), .8, RED) + ink(share(k ^ b, c, p, 1., (10, 10)), .8, BLUE), (W, H)
def n05_the_third_was_nobodys():
    "Three pens. The first two agree about one photograph, the last two about another, and so the first and third agree about a picture nobody gave them."
    r = np.random.default_rng(5); W, H, p, c = 520., 660., 2.4, 2.4; R, N = int((H - 20) / p), int((W - 20) / c); b1 = bits(cells(photo("bc-16", (0, .1, 1, .95)), R, N), r); b2 = bits(cells(photo("lichtenberg-02"), R, N), r); k = key(R, N, r, .5)
    return ink(share(k, c, p, 1.2, (10, 10)), .9, CYAN) + ink(share(k ^ b1, c, p, 1.2, (10, 10)), .9, MAGENTA) + ink(share(k ^ b1 ^ b2, c, p, 1.2, (10, 10)), .9, YELLOW), (W, H)
if __name__ == "__main__":
    run(globals())
    if "check" in sys.argv:
        r = np.random.default_rng(4); a = photo("bc-16", (0, .1, 1, .95)); R, N = 320, 250; m = 1 - cells(a, R, N); k = key(R, N, r, .4); b = bits(m, r); s = lambda z: nd.gaussian_filter(z.astype(float), 4).ravel(); f = lambda z: round(float(np.corrcoef(s(z), s(m))[0, 1]), 3)
        j = lambda z: np.abs(np.diff(z, axis=1, prepend=0)); print("picture against pen 1's side, turns:", f(k), f(j(k)), " pen 2:", f(k ^ b), f(j(k ^ b)), " against their agreement:", f(k ^ (k ^ b)))
