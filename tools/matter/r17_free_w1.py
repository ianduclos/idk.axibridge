"""Rows clamped at one end that stick to their neighbours, small bundles first, then bundles of bundles (elastic hairs pulled out of water)."""
from r17_free_soft import *
from PIL import Image
T = "r17-free"; SC = "/private/tmp/claude-501/s/843255232581/scratchpad/"
def tree(n, rng, tops):
    "Merge neighbours at random until bundles are about `tops` lines (list of sizes). Returns nested tuples (lo, hi, kids)."
    out = []; lo = 0
    def split(lo, hi):
        m = hi - lo
        if m == 1: return (lo, hi, [])
        k = 2 if m < 5 or rng.random() < .75 else 3; c = np.sort(rng.choice(np.arange(1, m), k - 1, replace=False)) if m < 4 else np.sort(np.clip((np.arange(1, k) / k + rng.normal(0, .11, k - 1)) * m, 1, m - 1).astype(int)); e = np.unique(np.r_[0, c, m]) + lo
        return (lo, hi, [split(a, b) for a, b in zip(e[:-1], e[1:])])
    for t in tops: out.append(split(lo, min(n, lo + t))); lo += t
    return out
def wet(tops, pitch, tight, reach, rng, x, jitter=.18, power=.62):
    "Heights y_i(x), one row per line; x from 0. reach: where the biggest bundle closes."
    n = sum(tops); rest = (np.arange(n) - (n - 1) / 2) * pitch; Y = np.zeros((n, len(x))); big = max(tops)
    def go(node, base, xm_parent):
        lo, hi, kids = node; m = hi - lo
        if not kids: Y[lo] = base; return
        xm = min(reach * (m / big) ** power * np.exp(rng.normal(0, jitter)) + 6, xm_parent * .93); c = rest[lo:hi].mean(); t = np.clip((xm - x) / xm, 0, 1); b = t * t * (3 - 2 * t)
        for k in kids: a, z = k[0], k[1]; r = rest[a:z].mean() - c; d = ((a + z) / 2 - (lo + hi) / 2) * tight; go(k, base + d + (r - d) * b, xm)
    for tnode in tree(n, rng, tops): go(tnode, np.full(len(x), rest[tnode[0]:tnode[1]].mean()), 1e9)
    return Y
if __name__ == "__main__":
    rng = np.random.default_rng(8); x = np.arange(0, 540, 1.); tops = [46, 17, 70, 9, 38]; Y = wet(tops, 1.75, .36, 330, rng, x); S = []
    e = np.r_[0, np.cumsum(tops)]
    for a, b in zip(e[:-1], e[1:]):
        for i in range(a, b):
            u = abs((i - (a + b - 1) / 2) / ((b - a) / 2)); L_ = rng.uniform(.96, 1) * (300 + 220 * ((b - a) / 70) ** .5 * (1 - u ** 1.6 * .5)) ; m = x < L_; S.append(line(np.c_[x[m] + 26, Y[i][m] + 210], .4, "#17150F"))
    print(show("w1", crop(S, (12, 12, 570, 396)), T, boxes=[(60, 160, 90, 80), (330, 180, 90, 80)]))
