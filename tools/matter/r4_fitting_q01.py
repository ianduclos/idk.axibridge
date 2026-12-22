"""q01: the printer's lift test. Things thrown in a frame, two sides tightened, frame lifted: what bears no load drops out."""
from r4_fitting_lib import *
import time
def lock(seed=3, n=42, size=(520, 370), stop=.55):
    r = np.random.default_rng(seed); t = things("cloth|plate"); n = min(n, len(t)); ix = r.permutation(len(t))[:n]; ks = np.exp(r.normal(size=n) * .38) * .8; gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(ix, ks)]
    b = Bodies(gs, 2.6); w, h = size[0] * 1.5, size[1] * 1.5; c = int(np.ceil(np.sqrt(n * 1.4))); p = r.permutation(c * -(-n // c))[:n]; b.x = np.c_[(p % c + .5) * w / c, (p // c + .5) * h / -(-n // c), r.uniform(0, 6.283, n)]
    X, Y = w, h; b.run(60, (0, 0, X, Y)); hist = []
    for k in range(500):
        X, Y = max(X - .9, 60), max(Y - .65, 60); b.run(5, (0, 0, X, Y), mu=.25, damp=.6, log=k % 5 == 4)
        if k % 5 == 4:
            ld = np.zeros(n); q = b.log
            for a in (0, 1): m = q[:, a] >= 0; np.add.at(ld, q[m, a].astype(int), q[m, 4])
            pen = sum(g.area for g in [unary_union([b.geo(i)]) for i in range(n)]) - unary_union([b.geo(i) for i in range(n)]).area; hist.append((X, Y, pen))
            if pen / sum(g.area for g in gs) > .006: break
    return b, ix, ks, t, (X, Y), hist
if __name__ == "__main__":
    s = time.time(); b, ix, ks, t, F, hist = lock(); print("frame", F, "steps", len(hist), "s", round(time.time() - s), "overlap", hist[-1][2], "fill", b.m.sum() / F[0] / F[1])
    b.run(40, (0, 0, *F), mu=.4, damp=.3, log=True); ld = np.zeros(len(ix)); q = b.log
    for a in (0, 1): m = q[:, a] >= 0; np.add.at(ld, q[m, a].astype(int), q[m, 4])
    print(np.round(np.sort(ld / b.m), 4)); pickle.dump(dict(x=b.x, ix=ix, ks=ks, F=F, ld=ld, log=q, m=b.m), open(W / "q01.pkl", "wb"))
    o = [];
    for i in range(len(ix)): o += drawn(t[ix[i]], *b.x[i], k=ks[i])
    o += [np.array([[0, 0], [F[0], 0], [F[0], F[1]], [0, F[1]], [0, 0]])]; draw(o, F, 1600).save(W / "q01-look.jpg")
