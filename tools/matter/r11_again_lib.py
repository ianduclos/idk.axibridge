"""Round 11, 'again': drawings that act on themselves. Shared helpers.
A page is a list of strokes dict(p, c, w, t): t is the time (mend, copy, season) when the stroke was drawn."""
from between_g import *
ME = "r11-again"; WORK = OUT / ME / "work"
def st(p, c=INK, w=.4, t=0): return dict(p=A(p, float), c=c, w=w, t=t)
def cut(S, hit, least=2):
    "Split strokes into what lies outside hit(xy) and what lies inside. Returns outside, inside."
    if not S: return [], []
    n = [len(s["p"]) for s in S]; m = hit(np.vstack([s["p"] for s in S])); o, i = [], []; e = 0
    for s, k in zip(S, n):
        x = m[e:e + k]; e += k
        if not x.any(): o.append(s); continue
        j = np.r_[0, np.flatnonzero(np.diff(x.astype(int))) + 1, k]
        for a, b in zip(j[:-1], j[1:]):
            if b - a >= least: (i if x[a] else o).append({**s, "p": s["p"][a:b]})
    return o, i
def disc(c, r): return lambda q: ((q - c) ** 2).sum(1) < r * r
def ink(S, W, H, step=2., blur=0.):
    "How much line there is, in mm per square mm, as an array."
    q = np.vstack([s["p"] for s in S]); l = np.concatenate([np.r_[0, np.hypot(*np.diff(s["p"], axis=0).T)] for s in S])
    h = np.histogram2d(q[:, 1], q[:, 0], bins=(int(H / step), int(W / step)), range=((0, H), (0, W)), weights=l)[0] / step ** 2
    return nd.gaussian_filter(h, blur / step) if blur else h
def move(S, f):
    n = np.cumsum([len(s["p"]) for s in S])[:-1]; q = np.vstack([s["p"] for s in S]); return [{**s, "p": p} for s, p in zip(S, np.split(q + f(q), n))]
def look(name, S, size, px=1500): draw(S, size, px, 1).save(WORK / f"{name}.jpg", quality=88)
def crop(name, S, box, px=1400):
    x, y, w, h = box; q, _ = cut(S, lambda q: (q[:, 0] < x) | (q[:, 0] > x + w) | (q[:, 1] < y) | (q[:, 1] > y + h)); _, q = cut(S, lambda q: (q[:, 0] >= x) & (q[:, 0] <= x + w) & (q[:, 1] >= y) & (q[:, 1] <= y + h))
    draw([{**s, "p": s["p"] - [x, y]} for s in q], (w, h), px, 1).save(WORK / f"{name}.jpg", quality=90)
def keepit(name, S, size, why, **k):
    S = [s for s in S if len(s["p"]) > 1]; print(name, len(S), ink_time(S), flush=True); save(name, S, size, params=dict(why=why, **k), thread=ME)
def bez(a, ta, b, tb, k=.4, d=1.):
    "A curve leaving a along ta and arriving at b along tb."
    L = np.hypot(*(b - a)) * k; u = np.linspace(0, 1, max(3, int(np.hypot(*(b - a)) * 1.2 / d) + 2))[:, None]; c1, c2 = a + ta * L, b - tb * L
    return (1 - u) ** 3 * a + 3 * u * (1 - u) ** 2 * c1 + 3 * u * u * (1 - u) * c2 + u ** 3 * b
