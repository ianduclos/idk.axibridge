"""q05 again with the second solver. A thing put back is let down between the others: it grows from a tenth to its size, so nothing ends up inside anything."""
from r4_fitting_lib import *
import time
def drawer(seed=6, n=27, size=(620, 400), uses=420):
    r = np.random.default_rng(seed); t = things(); ix = r.permutation(len(t))[:n]; ks = np.exp(r.normal(size=n) * .3) * .92; gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(ix, ks)]; b = Soft(gs, 3.2); B = (0, 0, *size)
    p = r.permutation(28)[:n]; b.x = np.c_[(p % 7 + .5) * size[0] / 7, (p // 7 + .5) * size[1] / 4, r.uniform(0, 6.283, n)]
    for k in np.linspace(.1, 1, 40): b.k[:] = k; b.relax(15, B)
    b.relax(1500, B, tol=1e-3); w = 1 / (1 + np.arange(n)) ** 1.35; w[-8:] = 0; w /= w.sum(); tr = [b.x.copy()]; hand = []
    for u in range(uses):
        i = int(r.choice(n, p=w)); hand.append(i); a = r.normal() * .35 + (0 if r.random() < .8 else np.pi); z = put(b.core[i], 0, 0, a).bounds; x = np.clip(size[0] * .62 + r.normal() * 85, -z[0] + 1, size[0] - z[2] - 1); y = size[1] - z[3] - 2 - abs(r.normal()) * 25
        b.x[i] = [x, y, a]; b.free[i] = False
        for k in np.linspace(.1, 1, 24): b.k[i] = k; b.relax(8, B)
        b.relax(60, B, tol=.01); b.free[i] = True; b.relax(400, B, tol=.004); tr.append(b.x.copy())
    return b, t, ix, ks, np.array(tr), np.array(hand)
if __name__ == "__main__":
    s = time.time(); b, t, ix, ks, tr, hand = drawer(); n = len(ix); cnt = np.bincount(hand, minlength=n); print("s", round(time.time() - s), "overlap mm2", round(b.overlap(), 1))
    lifted = np.zeros((420, n), bool); lifted[np.arange(420), hand] = True; dt = np.where(lifted, 0, np.abs(np.diff(tr[:, :, 2], axis=0))); dx = np.where(lifted, 0, np.linalg.norm(np.diff(tr[:, :, :2], axis=0), axis=2)); print("largest turn in one shove", dt.max().round(2))
    for i in range(n): print(i, "used", cnt[i], "shoved mm", round(dx[:, i].sum()), "turned rad", round(dt[:, i].sum(), 1), "at", np.round(b.x[i, :2]))
    y = b.x.copy(); b.relax(3000, (0, 0, 620, 400), tol=0); print("control, nobody opens it: moves", np.abs(b.x - y)[:, :2].max().round(3)); pickle.dump(dict(x=y, ix=ix, ks=ks, tr=tr, cnt=cnt, hand=hand), open(W / "q05c.pkl", "wb"))
