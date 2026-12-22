"""q01 again with the second solver: several pages, each locked, left alone (control), then lifted at rising need."""
from r4_fitting_lib import *
import time
def lock(seed, n=42, size=(520, 370), stop=.004, kind="cloth|plate"):
    r = np.random.default_rng(seed); t = things(kind); n = min(n, len(t)); ix = r.permutation(len(t))[:n]; ks = np.exp(r.normal(size=n) * .38) * .8; gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(ix, ks)]
    b = Soft(gs, 3.); w, h = size[0] * 1.3, size[1] * 1.3; c = 8; p = r.permutation(48)[:n]; b.x = np.c_[(p % c + .5) * w / c, (p // c + .5) * h / 6, r.uniform(0, 6.283, n)]
    for k in np.linspace(.15, 1, 60): b.k[:] = k; b.relax(12, (0, 0, w, h))
    X, Y = w, h; b.relax(300, (0, 0, X, Y)); A = b.m.sum()
    for k in range(600):
        X -= 1.; Y -= .71; b.relax(30, (0, 0, X, Y))
        if k % 4 == 3 and b.overlap() / A > stop:      # tight, or only not settled yet?
            b.relax(1500, (0, 0, X, Y), tol=1e-3)
            if b.overlap() / A > stop: break
    b.relax(6000, (0, 0, X, Y), tol=2e-5); return b, ix, ks, (X, Y)
def lift(b, F, need):
    """need is in units of the mean load per area"""
    x = b.x.copy(); b.on[:] = True; b.relax(1, (0, 0, *F)); u = (b.ld / b.m).mean() if not hasattr(b, "u") else b.u; b.u = u; at = {}; R = []
    while b.on.any():
        g = np.flatnonzero(b.on & (b.ld / b.m < need * u))
        if len(g) == 0: break
        R.append(g)
        for i in g: at[i] = b.x[i].copy()
        b.on[g] = False; b.relax(4000, (0, 0, *F), tol=1e-4)
    out = (b.x.copy(), b.on.copy(), R, at, b.log.copy()); b.x[:] = x; b.on[:] = True; return out
if __name__ == "__main__":
    sd = int(sys.argv[1]); s = time.time(); b, ix, ks, F = lock(sd); x = b.x.copy(); ov = b.overlap() / b.m.sum(); b.relax(4000, (0, 0, *F), tol=0); print(f"seed {sd} frame {np.round(F)} fill {b.m.sum() / F[0] / F[1]:.3f} overlap {ov:.4f} | control: left alone it moves {np.abs(b.x - x)[:, :2].max():.3f} mm | {time.time() - s:.0f}s", flush=True); res = {}
    for need in (.02, .05, .1, .15, .2, .3, .4, .6): q = lift(b, F, need); res[need] = q; print(f"  need {need}: stay {q[1].sum()} of {len(ix)}, area {b.m[q[1]].sum() / b.m.sum():.2f}, rounds {[len(z) for z in q[2]]}", flush=True)
    pickle.dump(dict(x=b.x, ix=ix, ks=ks, F=F, ld=b.ld, m=b.m, log=b.log, res=res), open(W / f"q01d-{sd}.pkl", "wb")); print("s", round(time.time() - s))
