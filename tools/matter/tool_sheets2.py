import sys; sys.path.insert(0, "tools/matter")
from tool_sheets import *
def tidy(s): return [{**d, "p": clean(d["p"])} for d in s]

def inherit():
    # each row is asked to repeat the row above. what it repeats is the hand's effort, not the result
    r = rg(8); row = rows(r, 20, 198, [0], 9, short=0); row = res(row, .4); s = []; w = row
    f = lambda h: arm(h, (118, 150), 96, 84, d1=-4, d2=3, play1=.03, play2=.07)
    for j in range(17):
        I = w + [0, 26 + 15 * j]; a = I.copy()
        for _ in range(2): a = a + .45 * (I - f(a))
        s.append(dict(p=a, w=.3 if j != 11 else 1.1)); w = a - [0, 26 + 15 * j]
    return tidy(fit(s, 218, 300, 12)), (218, 300), dict(seed=8)

def page_string():
    # the page by the arm; the same page's edge, doubled, by a nib towed on a long string
    r = rg(23); s, _ = make([(rows(r, 24, 196, np.arange(34, 270, 13.)), 5, .28)], (100, 120), 80, 70, -2, 1.5, .02, .05, 218, 300)
    s = [dict(p=learn(res(rows(r, 24, 196, np.arange(40, 270, 13.)), .45), lambda h: arm(h, (100, 120), 80, 70, d1=-2, d2=1.5, play1=.02, play2=.05), 4, .8)[0][-1], w=.28)]
    I = res(J([[24, 34], [196, 34], [196, 270], [24, 270], [24, 150], [196, 150], [196, 34], [110, 34], [110, 270]]), .5)
    s.append(dict(p=learn(I, lambda h: slack(h, 40.), 6, .75)[0][-1], w=1.3))
    return tidy(fit(s, 218, 300, 12)), (218, 300), dict(seed=23)

def book():
    r = rg(12); f = lambda h, b: arm(h, b, 66, 58, d1=-3, d2=2, play1=.02, play2=.05); s = []
    L = rows(r, 15, 135, np.arange(25, 205, 14.), 7.5, short=.15); R = rows(r, 165, 285, np.arange(25, 205, 14.), 7.5, short=.15)
    for I, b, n, w in [(L, (88, 84), 4, .28), (R, (203, 150), 4, .28), (J([[15, 12], [285, 12], [285, 212]]), (88, 84), 1, 1.3), (J([[285, 216], [15, 216], [15, 12]]), (203, 150), 1, 1.3)]:
        s.append(dict(p=learn(res(I, .45), lambda h: f(h, b), n, .8)[0][-1], w=w))
    return tidy(fit(s, 300, 218, 12)), (300, 218), dict(seed=12)

def wide_three():
    r = rg(31); T = rows(r, 25, 395, [30, 48, 66], 9, short=0); s = []
    I = J([[20, 80], [400, 80], [400, 130], [20, 130], [400, 80]])
    for j, (b, w, n, c) in enumerate([((95, 95), 1.3, 2, INK), ((320, 60), .5, 3, INK)]):
        f = lambda h: arm(h, b, 92, 80, d1=[-5, 4][j], d2=[4, -5][j], play1=.04, play2=.09)
        s.append(dict(p=learn(res(I, .5), f, n, .6)[0][-1], w=w, c=c))
    s.append(dict(p=learn(res(T, .4), lambda h: arm(h, (190, 70), 112, 95, d1=-4, d2=3, play1=.02, play2=.05), 3, .6)[0][-1], w=.28))
    return tidy(fit(s, 420, 170, 10)), (420, 170), dict(seed=31)

def sheet_of(seed):
    """One arm somewhere on a sheet it can't wholly reach. Two to four unlike demands, unequal patience, unequal pens."""
    r = rg(seed); W, H = [(300, 218), (218, 300), (260, 260), (380, 170)][r.integers(4)]
    b = (W * r.uniform(.25, .75), H * r.uniform(.25, .75)); R = np.hypot(W, H) * r.uniform(.42, .56); k = r.uniform(.5, .57); l1, l2 = R * k, R * (1 - k)
    d1, d2 = r.choice([-1, 1]) * R * r.uniform(.015, .04), r.choice([-1, 1]) * R * r.uniform(.01, .035)
    kinds = list(r.permutation(["rows", "rules", "spokes", "spiral", "errand", "comb"])[:r.integers(2, 4)]); D = []
    heavy_i = r.integers(len(kinds))
    for i, kd in enumerate(kinds):
        x0 = r.uniform(0, W * .45); y0 = r.uniform(0, H * .45); x1 = x0 + W * r.uniform(.4, .55); y1 = y0 + H * r.uniform(.4, .55)
        if i == 0: x0, y0, x1, y1 = [(0, 0, W, H), (0, 0, W * .6, H), (W * .4, 0, W, H)][r.integers(3)]
        if kd == "rows": h = r.choice([5, 7, 11]); I = rows(r, x0 + 9, x1 - 9, np.arange(y0 + 12, y1 - 5, h * r.uniform(1.7, 2.4)), h)
        elif kd == "rules": I = np.array([p for j, y in enumerate(np.arange(y0 + 8, y1 - 8, r.choice([9, 14, 22]))) for p in ([(x0 + 8, y), (x1 - 8, y)] if j % 2 else [(x1 - 8, y), (x0 + 8, y)])], float)
        elif kd == "spokes":
            c = (r.choice([x0 + 9, x1 - 9]), r.choice([y0 + 9, y1 - 9])); m = r.integers(6, 15); q = np.linspace(0, 1, m); far = (x0 + x1 - c[0], y0 + y1 - c[1])
            I = spokes(c, [(c[0] + (far[0] - c[0]) * min(1, 2 * t), c[1] + (far[1] - c[1]) * min(1, 2 - 2 * t)) for t in q])
        elif kd == "spiral":
            P = []; n = r.integers(4, 10); w, h = (x1 - x0) / 2 - 8, (y1 - y0) / 2 - 8; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            for j in range(n): t = 1 - j / n; u = 1 - (j + 1) / n; P += [(cx - w * t, cy - h * t), (cx + w * t, cy - h * t), (cx + w * t, cy + h * t), (cx - w * u, cy + h * t)]
            I = np.array(P)
        elif kd == "errand": I = errand(r, W, H, 5, 10)
        else:
            P = []; x = x0 + 9; t = r.choice([5, 9, 16]); hh = (y1 - y0) * r.uniform(.4, .9); yb = y0 + 9
            while x < x1 - 2 * t: P += [(x, yb), (x, yb + hh), (x + t, yb + hh), (x + t, yb)]; x += 2 * t
            I = np.array(P + [(x1, yb), (x1, yb + hh + 8), (x0, yb + hh + 8), (x0, yb)])
        fine = kd == "rows"
        D.append((I, int(r.integers(2, 7)), .28 if fine else ([.9, 1.4][r.integers(2)] if i == heavy_i else .3)))
    s, z = make(D, b, l1, l2, d1, d2, r.uniform(.02, .05), r.uniform(.05, .12), W, H, elbow=int(r.choice([-1, 1])), m=11)
    return tidy(s), z, dict(seed=seed, kinds=kinds, shoulder=b)
if __name__ == "__main__":
    for f in (inherit, page_string, book, wide_three): G(f, "s2-")
    for i in range(1, 7):
        g = lambda i=i: sheet_of(i); g.__name__ = f"seed{i:02d}"; G(g, "r1-")
