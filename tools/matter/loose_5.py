from loose_ops import *
from loose_ops import *; from loose_ops import _bubble
def loft(src, n, K, dep, name, size, pen=.22, cut=np.pi, every=0, seed=0):
    s = nsteps(src, n); s = fit([s], (0, 0, 100, 100))[0]; d = steps(s); a = (np.arctan2(d[:, 1], d[:, 0]) - cut) % (2 * np.pi); ix = np.arange(len(d)); o = []; T = []; k0 = 0
    ks = np.r_[0, np.geomspace(1, n * .9, K - 1)].astype(int)
    for i, k in enumerate(ks):
        _bubble(a, ix, int(k - k0)); k0 = k; q = lay(d[ix], s[0]); o.append(q + np.array(dep) * i); inv = np.argsort(ix); T.append((q[:-1] + d[ix] / 2)[inv] + np.array(dep) * i)
    T = np.array(T); w = [pen] * len(o)
    if every: o += [T[:, j] for j in range(0, n, every)]; w += [pen] * (len(o) - len(w))
    out(name, o, size, w=w, seed=seed, params=dict(n=n, K=K, dep=dep))
r = np.random.default_rng(11)
box = np.array([[0, 0], [50, 0], [50, 14], [22, 14], [22, 30], [60, 30], [60, 60], [34, 60], [34, 44], [8, 44], [8, 74], [40, 74.]])
loft(box, 1500, 40, (3.2, 1.4), "e01-sort-as-depth", H)
loft(box, 900, 26, (0, 5.), "e02-sort-as-depth-threads", V, every=30)
x = clip3("Anna", 6000, 7500, "RightHand", "LeftFoot")[:400][:, [0, 2]]; loft(x, 1500, 46, (4., 0), "e03-hand-as-depth", W)
S = rs(one("tool", "p2-ridge_errand"), .1); D = chain(logged("edge", "a-solids-3")[0]); L = one("tool", "p3-ledger_aim"); P = one("tool", "r1-seed01"); hand = clip3("Anna", 6000, 7500, "RightHand", "LeftFoot")[:, [0, 2]]
n = 16000; S, D, L, P, hd = [nsteps(fit([z], (0, 0, 200, 200))[0], n) for z in (S, D, L, P, hand)]
out("e04-solid-with-suitcase-steps", [borrow(D, S)], Q); out("e05-hand-with-suitcase-steps-w", [borrow(hd, S, 1600)], Q); out("e06-suitcase-with-hand-steps", [borrow(S, hd, 800)], H)
out("e07-turns-in-order-solid", [sort_turns(nsteps(D, 6000), 300)], Q); out("e08-turns-in-order-hand", [sort_turns(nsteps(hand, 3000), 500, -1)], Q)
g = [rs(x, .2) for x in logged("rope", "f-past-2")[0]]; 
