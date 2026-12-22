"""First probes: wrong paper with straight lines, a ribbon, one curve; the self-reading line."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save
from wild_core import *
S = (300, 218)

def cuts(r, n, S, lo=25, hi=110, mir=.4, ratio=1.8):
    P = Paper()
    for _ in range(n):
        a = seg(r.uniform(.12, .88) * S[0], r.uniform(.12, .88) * S[1], r.uniform(lo, hi), r.uniform(0, np.pi))
        l = np.hypot(*(a[1] - a[0])) * np.exp(r.uniform(-1, 1) * np.log(ratio))
        b = seg(r.uniform(.12, .88) * S[0], r.uniform(.12, .88) * S[1], l, r.uniform(0, 2 * np.pi))
        P.glue(a, sim(a, b, r.random() < mir))
    return P

# 1 straight lines, few cuts
r = np.random.default_rng(1); P = cuts(r, 3, S); o = []
for i in range(14): o += run(P, (2, 20 + i * 13), straight(1500, .05), S, w=.4)
save("wild", "a01-straight", o, S, 1)
# 2 one line, very long, edges glued to each other as well
r = np.random.default_rng(2); P = cuts(r, 5, S, ratio=1.3)
c = np.array([[8, 8], [292, 8], [292, 210], [8, 210], [8, 8.]])
P.glue(c[[0, 1]], sim(c[[0, 1]], c[[3, 2]])); P.glue(c[[0, 3]], sim(c[[0, 3]], c[[1, 2]], True))
save("wild", "a02-one-straight-line", run(P, (150, 100), straight(9000, .4), S, w=.4, maxjump=300), S, 2)
# 3 ribbon with a slow curve
r = np.random.default_rng(3); P = cuts(r, 4, S); o = []
s = np.arange(1600); k = .012 * np.sin(s / 90) + .006
for i in range(11): o += run(P, (20 + i * 1.5, 200 - i * 2.2), turtle(k, 1., -1.), S, w=.45)
save("wild", "a03-ribbon", o, S, 3)
# 4 one heavy gesture, shrinking each time
r = np.random.default_rng(4); P = cuts(r, 5, S, ratio=3)
s = np.arange(6000) * .5; k = .05 * np.sin(s / 23) + .03 * np.sin(s / 7.1) + .012
save("wild", "a04-one-gesture", run(P, (60, 100), turtle(k, .5, 0), S, w=1.4, maxjump=200), S, 4)

# 5-7 the line that reads itself
def tape(seed, n=9000, S=S, ds=.8, theme=0):
    r = np.random.default_rng(seed)
    # theme: a few unlike behaviours, as turning per step
    th = []
    for _ in range(5):
        L = r.integers(40, 160); q = r.integers(0, 5)
        if q == 0: th += [0.] * L
        elif q == 1: th += list(np.full(L, r.choice([-1, 1]) * r.uniform(.03, .12)))
        elif q == 2: th += list((np.arange(L) % 13 == 0) * r.choice([-1, 1], L) * 1.4)
        elif q == 3: th += list(np.linspace(0, r.choice([-1, 1]) * .25, L))
        else: th += list(np.where(np.arange(L) % 22 == 0, np.pi / 2 * np.where((np.arange(L) // 22) % 2, 1, -1), 0))
    k = np.zeros(n + 1); k[:len(th)] = th
    p = np.zeros((n + 1, 2)); p[0] = np.array(S) / 2; h = r.uniform(0, 6.28)
    head, dr, sg = 0, 1, 1; seg_ = np.zeros((n, 5)); quiet = 0
    log = []
    for i in range(n):
        if i >= len(th):
            k[i] = sg * k[head]; head += dr
            if head <= 0 or head >= i: dr = -dr; head = int(np.clip(head, 1, i - 1))
        h += k[i]
        q = p[i] + ds * np.array([np.cos(h), np.sin(h)])
        if not (6 < q[0] < S[0] - 6 and 6 < q[1] < S[1] - 6):
            c = np.array(S) / 2 - p[i]; t = np.arctan2(c[1], c[0]); dh = (t - h + np.pi) % (2 * np.pi) - np.pi
            k[i] += np.sign(dh) * .5; h += np.sign(dh) * .5
            q = p[i] + ds * np.array([np.cos(h), np.sin(h)]); q = np.clip(q, 3, np.array(S) - 3)
        if i > len(th) and i - quiet > 12:
            t, j = hit(seg_[:i - 5], *p[i], *q)
            if j >= 0:
                a = seg_[j, 2:4] - seg_[j, :2]; b = q - p[i]
                x = a[0] * b[1] - a[1] * b[0]; dr = 1 if a @ b > 0 else -1; sg = 1 if x > 0 else -1
                head = j; quiet = i; log.append((i, int(j)))
        p[i + 1] = q; seg_[i] = [*p[i], *q, 0]
    return p, log, len(th)
for s in (5, 6, 7):
    p, log, _ = tape(s, 5000 if s < 7 else 9000)
    save("wild", f"a{s:02d}-reads-itself", [p], S, s, {"jumps": len(log)}, pen=.5)
