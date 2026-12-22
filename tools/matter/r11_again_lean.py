"""q05. Each copy lies a little to one side of its model, always the same side. The error has a direction, so it grows."""
from r11_again_lib import *
class Seen:
    "The page as he reads it: points with direction, held in a coarse grid so that new lines can be read at once."
    def __init__(s, W, H, q, z=8): s.z, s.nx = z, int(W / z) + 3; s.b = {}; s.P = np.zeros((3000000, 2)); s.T = np.zeros((3000000, 2)); s.L = np.zeros(3000000, int); s.n = 0; s.m = 0; [s.add(x) for x in q]
    def add(s, x, line=None):
        if len(x) < 3: return
        t = np.gradient(x, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; a, b = s.n, s.n + len(x); s.P[a:b], s.T[a:b], s.L[a:b] = x, t, s.m if line is None else line; s.n = b
        if line is None: s.m += 1
        for i, k in enumerate(map(tuple, (x // s.z).astype(int).tolist())): s.b.setdefault(k, []).append(a + i)
    def near(s, h, r):
        x, y = (h // s.z).astype(int); c = [i for a in (-1, 0, 1) for b in (-1, 0, 1) for i in s.b.get((x + a, y + b), ())]; c = A(c, int)
        return c[((s.P[c] - h) ** 2).sum(1) < r * r] if len(c) else c
def lean(q, W, H, metres, seed, side_=1., gap=1.6, see=7.5, chunk=(5, 11), tremble=.05, fresh=True, full=5., G=None, m=10, starts=None):
    """Follow a line already on the page, `gap` mm to one side of it. Where there is no room, or no line, start again at the edge of what exists.
    full: how close (in gaps) the paper must be empty on that side for a place to be worth starting from."""
    r = np.random.default_rng(seed); G = G or Seen(W, H, q); out = []; total = 0; crowd = lambda h, R: len(G.near(h, R))
    def begin():
        for _ in range(400):
            i = int(r.integers(0, G.n) if not fresh or r.random() < .3 else r.integers(int(G.n * .8), G.n)); d = r.choice([1, -1]); t = G.T[i] * d; n = A([t[1], -t[0]]) * side_; h = G.P[i] + n * gap
            if m < h[0] < W - m and m < h[1] < H - m and crowd(h + n * gap * .45, gap * .92) == 0: return h, t
        return None
    while total < metres * 1000:
        b = begin()
        if b is None: break
        h, t = b; cur = [h]; stall = 0
        while len(cur) < 6000:
            c = G.near(h, see)
            if not len(c): break
            v = h - G.P[c]; dot = G.T[c] @ t; dist = np.hypot(*v.T); s_ = (v @ A([t[1], -t[0]])) * side_   # how far he is to his own side of each line
            cost = np.abs(s_ - gap) * 1. + np.abs(v @ t) * .6 + (1 - np.abs(dot)) * 3 + (s_ < 0) * 4; k = c[np.argmin(cost)]; d = 1 if G.T[k] @ t > 0 else -1; L = int(r.uniform(*chunk)); j = k + d * np.arange(1, L + 1); j = j[(j >= 0) & (j < G.n)]; j = j[G.L[j] == G.L[k]]
            if len(j) < 3: j = None; aim = h + t[None] * np.arange(1, 5)[:, None]; tt = np.repeat(t[None], 4, 0)
            else: tt = G.T[j] * d; aim = G.P[j] + np.c_[tt[:, 1], -tt[:, 0]] * side_ * gap
            stop = False; kick = r.normal(0, tremble, 2)
            for a, u in zip(aim, tt):
                w = a - h; w = u + w * .35 + kick; w /= max(1e-6, np.hypot(*w)); t = t * .45 + w * .55; t /= np.hypot(*t); h = h + t
                if not (m < h[0] < W - m and m < h[1] < H - m) or crowd(h + t * gap * .4, gap * .55) > 0: stop = True; break
                cur.append(h)
            if stop: break
            if len(cur) > 40 and np.hypot(*(cur[-1] - cur[0])) < gap: break
        x = A(cur)
        if len(x) > 8: out.append(x); G.add(x); total += len(x)
    return out, G
if __name__ == "__main__":
    W, H = 700, 500; q = [res(p, 1.) for p in hand("river_oxbow", 5, 9, (150, 60, 380, 380), "smooth")]; t = time.time(); C = [BLUE, CYAN, YELLOW, RED]; S = [st(p) for p in q]; G = None
    for k, c in enumerate(C): x, G = lean(q, W, H, 18, k, 1., G=G); S += [st(p, c, .4, k + 1) for p in x]; print(c, len(x), sum(map(len, x)), round(time.time() - t))
    look("q05-lean", S, (W, H))
