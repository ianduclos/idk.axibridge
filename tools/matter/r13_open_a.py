from r13_open_lib import *
from r13_open_storks import flock
def wander(n, W, H, steps, amp, seed, m=70):
    r = np.random.default_rng(seed); q = [np.c_[r.uniform(m, W - m, n), r.uniform(m, H - m, n)]]; v = r.normal(0, amp, (n, 2))
    for _ in range(steps):
        v = .8 * v + r.normal(0, amp * .6, (n, 2)); z = q[-1] + v; f = (z < m) | (z > A([W, H]) - m); v[f] *= -1; q.append(np.clip(z, m, A([W, H]) - m) + r.normal(0, .01, z.shape))
    return q
def raw1():
    W, H = 700, 500; q = wander(16, W, H, 60, 12, 1); P = Pegs(q[0], (-300, -300, W + 300, H + 300)); g = ring(P, [0], 5); P.loop(g); h = []
    for i, z in enumerate(q[1:]):
        P.move(z); h.append(P.total())
        if P.total() > 6000: break
    print(i, h[::5]); t = time.time(); L = lay(P, 1.2, 4.); print(P.info, time.time() - t, "crossings", crossings(L), "unsoftened", crossings(L, False)); look("a-wander", lines(L, .5), (W, H)); 
def raw2():
    W, H = 700, 500; q = wander(16, W, H, 60, 12, 1); P = Pegs(q[0], (-300, -300, W + 300, H + 300)); used = set(); r = np.random.default_rng(0)
    for s in range(16):
        if s in used: continue
        c = [b if a == s else a for a, b in P.edges() if s in (a, b) and max(a, b) < 16 and not {a, b} & used - {s}]
        if c: b = min(c, key=lambda j: np.hypot(*(P.p[j] - P.p[s]))); used |= {s, b}; P.loop({s, b})
    print(P.k)
    for i, z in enumerate(q[1:]):
        P.move(z)
        if P.total() > 7000: break
    print(i, P.total(), [P.total(k) for k in range(P.k)]); L = lay(P, 1.2, 4.); print(P.info, "crossings", crossings(L), "unsoftened", crossings(L, False)); look("a-pairs", lines(L, .6, (INK, RED, BLUE, GREEN, YELLOW, MAGENTA)), (W, H))
def raw3():
    g, n, q = flock("2015-07-19", "2015-07-28"); q = q + np.random.default_rng(0).normal(0, 1e-4, q.shape); P = Pegs(q[0], frame(q)); a, b = next(e for e in P.edges() if max(e) < P.n); P.loop({a, b})
    for i, z in enumerate(q[1:]):
        P.move(z)
        if P.total() > 5000: break
    print(str(np.datetime64(int(g[i + 1]), "s")), P.total(), P.p[:6].round(3).tolist())
def raw4():
    W, H = 700, 500; n = 40; q = wander(n, W, H, 40, 9, 3, 30); P = Pegs(q[0], (0, -1, W, H + 1)); ruled(P, 2)
    for i, z in enumerate(q[1:]):
        P.move(z)
        if P.total() > 9000: break
    t = time.time(); print(i, P.total()); L = lay(P, 1.1, 1.5, ends=(6, H - 6)); print(P.info, time.time() - t, crossings(L)); c = (INK, INK, BLUE, INK, RED); look("a-ruled", [dict(p=soften(q), w=.5, c=c[k * 5 // (n + 1)]) for k, q in L], (W, H))
if __name__ == "__main__":
    for a in sys.argv[1:]: globals()[a]()
