"""Probes of idea 5: same steps, another order."""
from loose_lib import *
r = np.random.default_rng(1)
def boxy(r, n=26, L=(6, 40)):                       # a stiff rectilinear errand
    p = [np.zeros(2)]; a = 0
    for i in range(n): p.append(p[-1] + r.uniform(*L) * np.array([[1, 0], [0, 1], [-1, 0], [0, -1]][a])); a = (a + r.choice([1, 1, 3])) % 4
    return np.array(p)
# 1 sorting in progress: one drawing, windows growing, left to right
g, sz = logged("tool", "r1-seed01"); src = max(g, key=len); src = rs(fit([src], (0, 0, 62, 62))[0], .15); print(len(src))
o = []
for i, w in enumerate([1, 12, 40, 110, 260, 520, 900, 1500, 2400, 4000, 7000, len(src)]):
    q = sort_steps(src, w); q = q - src[0] + [15, 12] ; q = q - q.mean(0) + [40 + (i % 4) * 74, 40 + (i // 4) * 69]
    o.append(q)
zz("a01-order-growing", [{"p": q, "w": .25} for q in o], seed=0)
# 2 a boxy line, all states on the same two endpoints
b = rs(fit([boxy(np.random.default_rng(4))], (60, 40, 240, 178))[0], .25)
zz("a02-boxy-states", [{"p": sort_steps(b, w), "w": .3} for w in np.unique(np.geomspace(1, len(b), 34).astype(int))], seed=4)
# 3 one boxy line, window grows along the line itself
def grow(n, a, bb): 
    w = []; t = 0
    while t < n: x = max(1, int(a * (bb / a) ** (t / n))); w.append(x); t += x
    return w
b = rs(fit([boxy(np.random.default_rng(7), 90, (4, 26))], (30, 25, 270, 193))[0], .2)
zz("a03-window-grows-along", [sort_steps(b, grow(len(b), 4, 900))], seed=7, pen=.35)
# 4 a hand's page, one window
g, sz = logged("tool", "p3-ledger_aim"); s = rs(g[0], .15); print(len(s))
for w in (60, 400):
    zz(f"a04-ledger-w{w}", [sort_steps(s, w)], size=sz, pen=.3, params={"w": w})
# 5 rope page
g, sz = logged("rope", "f-past-2"); zz("a05-rope-w", [sort_steps(rs(x, .2), 160) for x in g], size=sz, pen=.4)
g, sz = logged("tool", "p2-ridge_errand"); s = rs(g[0], .15); zz("a06-errand-w300", [sort_steps(s, 300, (1, -1))], size=sz, pen=.3)
