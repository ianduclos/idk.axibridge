"""r13 photo, 4: the bubble chamber's own decoder (Hough, 1959): every bubble in the photograph becomes a whole curve, and every track becomes the place where curves meet."""
from r13_photo_lib import *
def bubbles(name, box, n, light=True, blur=1.5, apart=6, long=1600):
    "The n strongest dots in a photograph: positions -1..1 (longer side), strength."
    a = photo(name, box, long); a = a if light else 1 - a; d = nd.gaussian_filter(a, blur) - nd.gaussian_filter(a, blur * 5); pk = (d == nd.maximum_filter(d, 2 * apart + 1)); pk[:8] = pk[-8:] = 0; pk[:, :8] = pk[:, -8:] = 0; y, x = np.nonzero(pk); v = d[y, x]; k = np.argsort(-v)[:n]
    m = max(a.shape) / 2; return np.c_[(x[k] - a.shape[1] / 2) / m, (y[k] - a.shape[0] / 2) / m], v[k]
def dual(p, W, H, m=0., n=1400, amp=None):
    "Point (x, y) -> curve r = x cos t + y sin t, t from 0 to 180 degrees across the sheet."
    t = np.linspace(0, np.pi, n); r = np.outer(p[:, 0], np.cos(t)) + np.outer(p[:, 1], np.sin(t)); k = (amp or H * .48) / np.abs(r).max(); return [np.c_[m + (W - 2 * m) * t / np.pi, H / 2 + k * q] for q in r]
def company(q, H, r=1.):
    "For every curve and every place along it: how many other curves pass within r mm (up or down)."
    Y = np.stack([p[:, 1] for p in q]); o = np.empty(Y.shape, int)
    for j in range(Y.shape[1]): s = np.sort(Y[:, j]); o[:, j] = np.searchsorted(s, Y[:, j] + r) - np.searchsorted(s, Y[:, j] - r) - 1
    return o
def pieces(q, on, w, c, least=3):
    o = []
    for p, m in zip(q, on):
        e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); o += [dict(p=p[a:b], w=w, c=c) for a, b in zip(e[::2], e[1::2]) if b - a >= least]
    return o
def n08_every_bubble_is_a_road():
    "Six hundred bubbles from a chamber photograph, each turned into the curve of all straight lines that could have passed through it. Black where enough of them agree that something did pass."
    p, v = bubbles("bc-14", (.02, .02, .98, .98), 600); W, H = 800., 520.; q = dual(p, W, H); c = company(q, H, .8); hot = nd.uniform_filter1d((c > np.percentile(c, 96)).astype(float), 25, axis=1) > .5; thin = (c <= 7) | (A([8 if i == 0 else (i & -i).bit_length() - 1 for i in range(len(q))])[:, None] >= np.ceil(np.log2(np.maximum(1, c / 6.))))
    return pieces(q, thin & ~hot, .25, BLUE) + pieces(q, hot & thin, .5, INK), (W, H)
def window(p, W, H, t0, t1, r0, r1, n=2400):
    "A part of the plane of roads, enlarged to the sheet. r in units of the photograph's half length."
    t = np.linspace(t0, t1, n); r = np.outer(p[:, 0], np.cos(t)) + np.outer(p[:, 1], np.sin(t)); return [np.c_[W * (t - t0) / (t1 - t0), H * (q - r0) / (r1 - r0)] for q in r]
def agree(q, H, r, ranks, n_layers=1.5):
    "Draw each curve only where it has company. ranks: (width, centile from, to, colour, how long a stretch must last)."
    c = company(q, H, r); o = []; rank = A([8 if i == 0 else (i & -i).bit_length() - 1 for i in range(len(q))])[:, None]; inside = np.stack([(p[:, 1] > 4) & (p[:, 1] < H - 4) for p in q]); v = c[inside]
    for w, lo, hi, cc, long in ranks:
        a, b = np.percentile(v, lo), np.percentile(v, hi); m = (nd.uniform_filter1d(((c > a) & (c <= b)).astype(float), long, axis=1) > .5) & inside; m &= rank >= np.ceil(np.log2(np.maximum(1, c * w / (2 * r) / n_layers))); o += pieces(q, m, w, cc, 6)
    return o
def n09_only_where_they_agree():
    "A photograph of particles in which a bubble may only speak where others say the same. What is left when every lonely thing is taken out, seen from inside."
    p, v = bubbles("bc-07", (.02, .2, .98, .9), 900); W, H = 800., 560.; q = window(p, W, H, 1.02, 2.2, -.2, .22); return agree(q, H, 4., ((.3, 66, 88, RED, 41), (.6, 88, 100, INK, 41))), (W, H)
if __name__ == "__main__":
    run(globals())
    if "check" in sys.argv:
        r = np.random.default_rng(0); t0, r0 = 1.1, .3; s = r.uniform(-.7, .7, 40); p = np.c_[r0 * np.cos(t0) - s * np.sin(t0), r0 * np.sin(t0) + s * np.cos(t0)]; q = np.stack(dual(np.vstack([p, r.uniform(-.7, .7, (200, 2))]), 800, 500)); c = company(q, 500, 1.); i, j = np.unravel_index(c.argmax(), c.shape); print("a line at 1.1 rad hidden among 200 stray dots is found at", round(q[i, j, 0] / 800 * np.pi, 3), "company", c.max())
