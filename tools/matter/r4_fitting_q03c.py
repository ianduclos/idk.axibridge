"""q03 checked with the second solver: how full does a page get with things, and with the gaps of that page? Same procedure for both."""
from r4_fitting_lib import *
from r4_fitting_q03 import gaps
def tight(gs, seed, stop=.004):
    r = np.random.default_rng(seed); n = len(gs); L = [affinity.translate(q, -q.centroid.x, -q.centroid.y) for q in gs]; A = sum(q.area for q in L); b = Soft(L, 2., .6, whisker=.3); w = (A * 2.2 * 1.4) ** .5; h = w / 1.4; c = int(np.ceil((n * 1.4) ** .5)); m = -(-n // c); p = r.permutation(c * m)[:n]
    b.x = np.c_[(p % c + .5) * w / c, (p // c + .5) * h / m, r.uniform(0, 6.283, n)]
    for k in np.linspace(.1, 1, 40): b.k[:] = k; b.relax(12, (0, 0, w, h))
    X, Y = w, h; b.relax(300, (0, 0, X, Y))
    for k in range(400):
        X *= .996; Y *= .996; b.relax(30, (0, 0, X, Y))
        if k % 4 == 3 and b.overlap() / A > stop:
            b.relax(600, (0, 0, X, Y), tol=1e-3)
            if b.overlap() / A > stop: break
    return A / X / Y, b.overlap() / A
sd = int(sys.argv[1]); d = pickle.load(open(W / f"q01d-{sd}.pkl", "rb")); t = things("cloth|plate"); G = [put(t[i]["poly"], *x, k=k) for i, k, x in zip(d["ix"], d["ks"], d["x"])]; P = gaps(G, d["F"])
print(sd, "things", np.round(tight(G, sd), 4), "| their", len(P), "gaps", np.round(tight(P, sd), 4), flush=True)
