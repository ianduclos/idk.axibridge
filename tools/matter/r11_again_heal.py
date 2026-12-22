"""q06. Wounds that close by growth: every loose end carries on, slightly wrong, until it meets something. Then the page is hurt again."""
from r11_again_lib import *
from r11_again_lean import Seen
def grow(S, W, H, seed, col, t, w=.4, gap=1.9, turn_=.035, reach=160, m=10, drawn=.0, home=None):
    "Let every loose end inside the paper carry on, all at the same speed, each with its own small steady turn, until it touches a line."
    r = np.random.default_rng(seed); G = Seen(W, H, [s["p"] for s in S], 6); tips = []
    for i, s in enumerate(S):
        p = s["p"]
        if len(p) < 5: continue
        for h, v in ((p[0], p[0] - p[4]), (p[-1], p[-1] - p[-5])):
            if m + 3 < h[0] < W - m - 3 and m + 3 < h[1] < H - m - 3: tips.append(dict(h=h.copy(), t=v / max(1e-6, np.hypot(*v)), id=i, k=r.normal(0, turn_), x=[h.copy()], on=True, n=0))
    new = G.m; own = {}
    for a, T in enumerate(tips): T["line"] = new + a
    G.m = new + len(tips)
    for step in range(reach):
        alive_ = [T for T in tips if T["on"]]
        if not alive_: break
        for T in alive_:
            h, t = T["h"], T["t"]; c = G.near(h + t * gap * .8, gap)
            if len(c): c = c[(G.L[c] != T["line"]) & ((G.L[c] != T["id"]) | (T["n"] > 12))]
            if len(c) and T["n"] > 2:
                T["on"] = False; continue
            c = G.near(h, 7.); a = T["k"]
            if len(c) and drawn:   # he looks at his neighbours and bends a little to run with them
                u = G.T[c]; s_ = np.sign(u @ t); mean = (u * s_[:, None]).mean(0); a += drawn * (t[0] * mean[1] - t[1] * mean[0])
            t = t @ A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); h = h + t; T.update(h=h, t=t, n=T["n"] + 1); T["x"].append(h); 
            if T["n"] % 3 == 0: G.add(A(T["x"][-4:]), T["line"])
            if not (m < h[0] < W - m and m < h[1] < H - m): T["on"] = False
    return S + [st(A(T["x"]), col, w, t) for T in tips if len(T["x"]) > 3], len(tips)
def blot(seed, W, H, part, size):
    "Wounds: a few irregular territories."
    return (lambda f: (lambda q: f(q) > .5))(land(seed, W, H, part, size, .01))
if __name__ == "__main__":
    W, H = 760, 540; P = [st(p) for p in lines(W, H, 3.2, -.35, m=10, d=1.)]; P = trim(P, W, H, 10); C = [BLUE, YELLOW, RED, CYAN]
    for tag, tn, dr in (("straight", .012, .0), ("turning", .035, .12)):
        t0 = time.time(); S = P
        for k in range(4): S, gone = cut(S, blot(200 + k * 7, W, H, .26, [34, 28, 24, 20][k]), 4); S, n = grow(S, W, H, k, C[k], k + 1, turn_=tn, drawn=dr); print(tag, k, n, round(time.time() - t0, 1), flush=True)
        look(f"q06-{tag}", S, (W, H))
