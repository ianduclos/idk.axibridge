"""The process, unpicked: twelve consecutive seeds, nothing scored, nothing rejected."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save
from wild_core import *
from wild_b import rim, hand, lay
from wild_c import clean, prog, grid, BLUE, RED, OCH, GRN
from wild_d import place, rules
from wild_e import ribbon, door, strands
from wild_f import BK
from wild_h import rough

def sheet(seed):
    r = np.random.default_rng(seed)
    S = [(300, 218), (218, 300), (260, 260), (380, 200), (300, 420)][r.choice(5, p=[.25, .2, .2, .15, .2])]; W, H = S; m = min(S)
    back = r.choice([BK, BLUE, GRN]); P = Paper(); o = []; heavy = r.uniform(1.8, 3.6); form = r.random() < .5
    for i in range(r.choice([2, 3])):
        A = door(r, m * r.uniform(.45, .95))
        if r.random() < .4: a = r.uniform(0, .5); A = rough(r, A, a, a + r.uniform(.3, .5), .8)
        A = A - (A.min(0) + A.max(0)) / 2; mg = 12 + np.ptp(A, 0) / 2
        A = A + [r.uniform(min(mg[0], W / 2), max(W - mg[0], W / 2)), r.uniform(min(mg[1], H / 2), max(H - mg[1], H / 2))]
        sc = np.exp(r.uniform(np.log(.3), np.log(.95))); mir = r.random() < .5
        M = place(A, (0, 0), sc, r.uniform(0, 6.28), mir); q = ap(M, A); mg = 12 + np.ptp(q, 0) / 2
        M[:, 2] -= (q.min(0) + q.max(0)) / 2
        M[:, 2] += [r.uniform(min(mg[0], W / 2), max(W - mg[0], W / 2)), r.uniform(min(mg[1], H / 2), max(H - mg[1], H / 2))]
        B = P.glue(A, M); w = heavy * r.choice([1, 1, .5]); hid = r.choice(3, p=[.4, .3, .3] if not form else [.2, .3, .5])
        if hid != 2: o.append({"p": A, "w": w})
        if hid != 1 and hid != 2: o.append({"p": B, "w": max(w * sc, .4), **({"c": back} if mir else {})})
    j = lambda: r.uniform(7, 15)
    rim(P, [[j(), j()], [W - j(), j()], [W - j(), H - j()], [j(), H - j()]])
    if form:
        x0, x1 = np.sort(r.choice([.09, .3, .55, .93], 2, replace=False)); y0, y1 = np.sort(r.choice([.09, .35, .6, .92], 2, replace=False))
        xs = rules(r, r.integers(4, 8), 9); o += grid(P, S, (x0 * W, y0 * H, x1 * W, y1 * H), xs, rules(r, r.integers(10, 34), 9), r.normal(0, .02), .4, "#100F0F", back=back, maxjump=6)
    e = r.integers(4); t = r.uniform(.2, .8)
    st, h = [((17, H * t), 0), ((W * t, 17), 1.57), ((W - 17, H * t), 3.14), ((W * t, H - 17), 4.71)][e]
    off = strands(r); mood = [["sweep", "sway", "straight"], ["sweep", "straight", "corner"], ["sway", "tremor", "straight"]][r.choice(3, p=[.6, .2, .2])]
    ws = [r.uniform(.45, .8)] * len(off)
    if r.random() < .6: off.append(r.choice([-1, 1]) * r.uniform(22, 60)); ws.append(r.choice([.6, 1.6]))
    o += ribbon(P, st, h + r.normal(0, .3), prog(r, r.uniform(800, 2400), moods=mood), off, ws, S, back=back, maxjump=int(r.integers(14, 45)))
    if r.random() < .35:       # one line on the real paper
        a = r.random() < .5; u = np.linspace(.04, .96, 5); v = r.uniform(.2, .8) + r.normal(0, .05, 5)
        o += lay(Paper(), hand([(x * W, y * H) if a else (y * W, x * H) for x, y in zip(u, v)]), 1.1, S)
    return clean(o), S

if __name__ == "__main__":
    for s in range(101, 113):
        o, S = sheet(s); save("wild", f"r{s}-run", o, S, s)
