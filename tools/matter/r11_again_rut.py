"""q04. The copyist reads the page he is writing on. What he wrote is as good a model as the drawing. He gets bored."""
from r11_again_lib import *
class Page:
    "Everything drawn so far, as points with a direction, and how often each place has been read."
    def __init__(s, q): s.p = np.vstack(q); s.t = np.vstack([np.gradient(x, axis=0) for x in q]); s.t /= np.maximum(1e-9, np.hypot(*s.t.T))[:, None]; s.id = np.concatenate([np.full(len(x), i) for i, x in enumerate(q)]); s.n = len(q); s.k = cKDTree(s.p); s.new = []
    def add(s, x): 
        s.new.append(x)
        if sum(map(len, s.new)) > 1500: s.flush()
    def flush(s):
        for x in s.new:
            t = np.gradient(x, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; s.p = np.vstack([s.p, x]); s.t = np.vstack([s.t, t]); s.id = np.r_[s.id, np.full(len(x), s.n)]; s.n += 1
        s.new = []; s.k = cKDTree(s.p)
def wander(q, W, H, metres, seed, pens, see=9., bored=6, chunk=(9, 24), tremble=.12, far=True, w=.4):
    """Draw `metres` of line by copying what is under the eye. bored: how often a place can be read before he looks away.
    Looking away: he finds the least read line on the page that runs the same way as his hand, and carries straight on to it."""
    r = np.random.default_rng(seed); G = Page(q); seen = np.zeros((int(H / 5) + 1, int(W / 5) + 1)); cell = lambda p: (np.clip((p[..., 1] / 5).astype(int), 0, seen.shape[0] - 1), np.clip((p[..., 0] / 5).astype(int), 0, seen.shape[1] - 1))
    i = int(r.integers(len(G.p))); h = G.p[i].copy(); d = 1; cur = [h[None]]; out = []; total = 0; goal = metres * 1000; leaps = 0
    while total < goal:
        j = i + d * np.arange(int(r.uniform(*chunk)) + 1); j = j[(j >= 0) & (j < len(G.p))]; j = j[G.id[j] == G.id[i]]
        if len(j) > 3:
            x = G.p[j] - G.p[j[0]]; u = np.linspace(0, 1, len(x))[:, None]; x = x + (G.p[j[0]] - h) * .55 * u + r.normal(0, tremble * np.sqrt(len(x)), 2) * u ** 2; x = h + np.c_[nd.gaussian_filter1d(x[:, 0], 1.2), nd.gaussian_filter1d(x[:, 1], 1.2)]; x += h - x[0]; cur.append(x[1:]); td = x[-1] - x[-min(5, len(x))]; h = x[-1]; total += len(x); np.add.at(seen, cell(x[::4]), .25)
        else: td = G.t[i] * d
        td = td / max(1e-6, np.hypot(*td)); c = A(G.k.query_ball_point(h, see), int)
        tired = seen[cell(h)] > bored
        if tired or len(c) < 3:   # looks away
            c = r.integers(0, len(G.p), 900); v = G.p[c] - h; L = np.hypot(*v.T); ok = (L > 25) & (L < 260); c, v, L = c[ok], v[ok], L[ok]; cost = seen[cell(G.p[c])] * .5 + (1 - (v @ td) / L) * 3 + L / 200 + (1 - np.abs(G.t[c] @ td)) * 2; i = int(c[np.argmin(cost)]); d = 1 if G.t[i] @ td > 0 else -1; b = bez(h, td, G.p[i], G.t[i] * d, .3); cur.append(b[1:]); total += len(b); h = G.p[i].copy(); leaps += 1
        else:
            dot = G.t[c] @ td; cost = np.hypot(*(G.p[c] - h).T) / see + (1 - np.abs(dot)) * 4 - r.gumbel(size=len(c)) * .3; i = int(c[np.argmin(cost)]); d = 1 if G.t[i] @ td > 0 else -1
        if sum(map(len, cur)) > 900 or total >= goal: x = np.vstack(cur); out.append(st(x, pens[min(len(pens) - 1, int(total / goal * len(pens)))], w, total)); G.add(x); cur = [h[None]]
    print("leaps", leaps, "lines", len(out)); return out
def model(W, H): return [res(p, 1.) for p in hand("river_oxbow", 5, 9, (W * .1, H * .08, W * .8, H * .84)) + hand("matisse", 12, 5, (W * .35, H * .1, W * .6, H * .8))]
if __name__ == "__main__":
    W, H = 800, 580; q = model(W, H); a = sys.argv[1]; b = dict(rut=1e9, bored=7)[a]; S = [st(p) for p in q] + wander(q, W, H, 70, 3, [BLUE, CYAN, YELLOW, RED], bored=b); look(f"q04-{a}", S, (W, H)); print(ink_time(S))
