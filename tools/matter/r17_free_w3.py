from r17_free_w1 import *
from scipy.interpolate import PchipInterpolator as PC
def wet2(tops, pitch, reach, rng, x, calm=70, tight=.36, dry=None, jitter=.2, power=.5):
    "As wet(), but ruled for `calm` mm first, and dry(b, x) -> how far the rows part again."
    n = sum(tops); rest = (np.arange(n) - (n - 1) / 2) * pitch; Y = np.zeros((n, len(x))); big = max(tops); X = np.maximum(x - calm, 0)
    def go(node, base, xp, tt):
        lo, hi, kids = node; m = hi - lo
        if not kids: Y[lo] = base; return
        xm = min(reach * (m / big) ** power * np.exp(rng.normal(0, jitter)) + 10, xp * .92); c = rest[lo:hi].mean(); t = np.clip((xm - X) / xm, 0, 1); b = t * t * (3 - 2 * t)
        for k in kids: a, z = k[0], k[1]; r = rest[a:z].mean() - c; d = ((a + z) / 2 - (lo + hi) / 2) * tt; go(k, base + d * (1 - b) + r * b, xm, tt)
    lo = 0
    for b, q in enumerate(tops):
        nd = tree(q, rng, [q])[0]; sh = lambda z: (z[0] + lo, z[1] + lo, [sh(k) for k in z[2]]); nd = sh(nd); f = dry(b, x) if dry else np.zeros(len(x)); go(nd, np.full(len(x), rest[lo:lo + q].mean()), 1e9, tight + .16 * f)
        if dry: N = gaussian_filter1d(gaussian_filter1d(rng.normal(size=(q, len(x))), 45, axis=1), 1.1, axis=0); Y[lo:lo + q] += N / N.std() * .42 * f
        lo += q
    return Y
def hang2(tops, pitch, reach, bends, lens, rng, pen, c, top, tip=150., N=1000, dry=None, **kw):
    x = np.arange(0, N, 1.); Y = wet2(tops, pitch, reach, rng, x, dry=dry, **kw); e = np.r_[0, np.cumsum(tops)]; S = []
    for b, (a, z) in enumerate(zip(e[:-1], e[1:])):
        th = np.radians(gaussian_filter1d(PC(*A(bends[b], float).T)(np.clip(x, 0, bends[b][-1][0])), 14)); mid = (Y[a][0] + Y[z - 1][0]) / 2; cx = top[0] + mid + np.cumsum(np.sin(th)); cy = top[1] + np.cumsum(np.cos(th)); m = (z - a - 1) / 2
        for i in range(a, z):
            o = Y[i] - mid; p = np.c_[cx + o * np.cos(th), cy - o * np.sin(th)]; u = abs(i - a - m) / max(m, 1); L_ = lens[b] - (0 if z - a < 3 else tip * min(1, (z - a) / 60) ** .5 * (u ** 1.5 * .85 + rng.beta(1, 4) * .4)); S.append(dict(p=p[:int(L_)], w=pen, c=c))
    return S
if __name__ == "__main__":
    rng = np.random.default_rng(11)
    tops = [1, 134, 36, 5, 44]
    bends = [[(0, 0), (90, 0), (160, -9), (230, 4), (330, 52), (400, 70), (470, 30), (540, -30), (600, -95), (660, -170), (720, -250), (780, -300), (900, -330)],
             [(0, 0), (150, 1), (320, 30), (440, 14), (530, -38), (650, -118), (740, -172)], [(0, 0), (170, -4), (320, -26), (450, -8), (560, 30)], [(0, 0), (200, 4), (330, -22), (480, -66)], [(0, 0), (150, -3), (300, -30), (440, -46), (580, -10)]]
    dry = lambda b, x: ease((x - [0, 520, 380, 340, 400][b]) / [1, 230, 160, 120, 160][b]) * (b > 0)
    S = hang2(tops, 1.6, 330, bends, [860, 735, 505, 430, 530], rng, .4, "#17150F", (212, 20), dry=dry)
    P = np.vstack([s["p"] for s in S]); print(P.min(0), P.max(0))
    print(show("w3", crop(S, (12, 12, 396, 570)), T, size=(420, 594), boxes=[(60, 60, 90, 80), (100, 490, 90, 80)]))
