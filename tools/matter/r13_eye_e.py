from r13_eye_tint import *
from r13_eye_d import film, inside, st
from r13_eye_crowd import crowded
def e01():
    "Water seen crowded; its lines carry a hair of orange or of blue-green on one side, and which one is decided by shapes that no line follows."
    S = (720., 480.); a = inside(crowded(film("h2o-0318s", S), (250., 230.), clear=45., seed=1), S); m = nd.gaussian_filter(np.random.default_rng(4).normal(size=(48, 72)), 7); m = Grid(m / m.std(), *S)
    def col(q): v = m.at(q); return np.where(v > .45, 0, np.where(v < -.55, 1, -1))
    f = fringe(a, col); return st(a, .7, "#3B2A5E") + st(f.get(0, []), .7, ORANGE) + st(f.get(1, []), .7, CYAN), S
def e02():
    "One dark line that closes into rooms. The orange thread runs on one side of it, and changes sides wherever the line crosses itself."
    S = (520., 420.); p = res(hand("trail_slime", 5, 6., (30, 40, 460, 340))[0], .5); x = np.arange(len(p)) * .5; r = np.random.default_rng(1); wob = nd.gaussian_filter1d(r.normal(size=len(p)), 5); p = offset(p, 1.6 * wob / wob.std()); d = p
    t = cKDTree(p); cr = np.array([any(abs(j - i) > 40 for j in t.query_ball_point(p[i], .5)) for i in range(len(p))]); cr[1:] &= ~cr[:-1]; k = np.where(np.cumsum(cr) % 2 == 0, 1, -1); o = []; e = np.r_[0, np.flatnonzero(np.diff(k)) + 1, len(k)]; tr = cKDTree(p)
    for a, b in zip(e[:-1], e[1:]):
        if b - a > 8: o.append(offset(p[a:b], k[a] * .75))
    return st([p], .7, "#3B2A5E") + st(o, .7, ORANGE), S
def e03(seed=33, n=22, most=230):
    """Stolen: the stirred rubber bands of `open` (r13_open_pegs). A band has an inside and an outside that nobody can follow. An orange or a green thread runs along the inside only."""
    from r13_open_e import wander; from r13_open_lib import Pegs, lay, soften, stir, crossings
    W, H = 620, 800; q = wander(n, W, H, 70, 13, seed, 60); P = Pegs(q[0], (-50, -50, W + 50, H + 50)); used = set()
    for a0, size in ((0, 5), (n // 2, 4)):
        g = {a0} if a0 not in used else {min(set(range(n)) - used)}
        for _ in range(size - 1):
            c = [(np.hypot(*(P.p[a] - P.p[b])), b if a in g else a) for a, b in P.edges() if (a in g) != (b in g) and max(a, b) < n and not ({a, b} - g) & used]
            if c: g.add(min(c)[1])
        used |= g; P.loop(g)
    i = stir(P, q[1:], most); L = lay(P, 9., 7); print("stirred", i, P.total(), P.info, "crossings", crossings(L)); o = []; f = []
    L = list(zip([k for k, _ in L], fit([soften(z) for _, z in L], (30, 30, W - 60, H - 60))))
    for k, z in L:
        z = res(z, .5); a = np.sum(z[:-1, 0] * z[1:, 1] - z[1:, 0] * z[:-1, 1]); z = z if a > 0 else z[::-1]; x = np.arange(len(z)); z = offset(z, .45 * np.sin(x * .5 * 2 * np.pi / 7)); z = np.c_[nd.gaussian_filter1d(z[:, 0], 1), nd.gaussian_filter1d(z[:, 1], 1)]; o.append(z); f.append((offset(z, .72), (ORANGE, CYAN)[k % 2]))
    return [dict(p=p, w=.8, c="#3B2A5E") for p in o] + [dict(p=p, w=.7, c=c) for p, c in f], (W, H)
if __name__ == "__main__":
    for n in sys.argv[1:]:
        t0 = time.time(); s, size = globals()[n](); quick(n, s, size); T_ = tint([q for q in s if q["c"] == "#3B2A5E"], [q for q in s if q["c"] != "#3B2A5E"], size); print(n, len(s), ink_time(s), "tint spread", np.round(np.percentile(T_.max(-1), [10, 50, 90]), 3), round(time.time() - t0), "s", flush=True); show(n + "-tint", np.clip(1 - T_ / np.percentile(T_, 99) * .5, 0, 1), h=700)
