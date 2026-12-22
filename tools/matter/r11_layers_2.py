"""Q2. Three mazes, each a coin toss in every cell. Two of three always agree; who dissents is the drawing."""
from r11_layers_lib import *
def maze(S, c, n=7):
    "Quarter-arc tiles, S[j, i] in 0/1, cell c mm, joined into long lines."
    J, I = S.shape; link = {}
    def arc(a, b, ce, t0, t1): link.setdefault(a, []).append((b, ce, t0, t1)); link.setdefault(b, []).append((a, ce, t1, t0))
    q = np.pi / 2
    for j in range(J):
        for i in range(I):
            t, b, l, r = ("h", i, j), ("h", i, j + 1), ("v", i, j), ("v", i + 1, j)
            if S[j, i]: arc(t, l, (i, j), 0, q); arc(b, r, (i + 1, j + 1), 2 * q, 3 * q)
            else: arc(t, r, (i + 1, j), 2 * q, q); arc(b, l, (i, j + 1), 0, -q)
    used = set(); out = []; starts = [k for k, v in link.items() if len(v) == 1] + list(link)
    for s in starts:
        a = s; pts = []
        while True:
            nx = [e for e in link[a] if (min(a, e[0]), max(a, e[0]), e[1]) not in used]
            if not nx: break
            b, ce, t0, t1 = nx[0]; used.add((min(a, b), max(a, b), ce)); t = np.linspace(t0, t1, n); pts.append((A(ce) + .5 * np.c_[np.cos(t), np.sin(t)]) * c); a = b
        if pts: out.append(np.vstack(pts))
    return out
def dissent(J, I, seed, who):
    "Three random sheets. who[j, i]: 0 all agree, 1..3 that sheet says the opposite."
    a = np.random.default_rng(seed).integers(0, 2, (J, I)); return [a ^ (who == k + 1) for k in range(3)]
if __name__ == "__main__":
    W, H = 700, 860; c = 5.; I, J = int((W + 60) / c), int((H + 60) / c); x, y = np.meshgrid((np.arange(I) + .5) * c - 30, (np.arange(J) + .5) * c - 30); q = np.c_[x.ravel(), y.ravel()]
    body = Wire(hand("dance_thrusting", 9, 2.2, (70, 90, 560, 660))); big = Wire(old("solids/f-06", (120, 200, 480, 480))); L = noise(W, H, 85, 12)
    who = np.zeros(len(q), int); who[L.at(q) > .75] = 3; who[big.near(q)[0] < 7] = 1; who[body.near(q)[0] < 15] = 2
    S = dissent(J, I, 6, who.reshape(J, I)); w = [noise(W, H, 120, k) for k in (1, 2)]
    out = []
    for s, col in zip(S, (YELLOW, RED, BLUE)):
        m = [p - 30 for p in maze(s, c)]; out += pen(m, col, .7, lambda q: 9 * np.c_[w[0].at(q), w[1].at(q)])
    put("q02-one-dissents", trim(out, W, H, 12), (W, H), "Three mazes made by tossing a coin in every cell. In each cell at least two agree, and the drawing is only who does not.", (250, 300, 150, 150))
