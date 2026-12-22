"""q05: a drawer after 420 uses. Taken out, shoved back near the hand, the rest gives way."""
from r4_fitting_lib import *
import time
def drawer(seed=6, n=27, size=(620, 400), uses=420):
    r = np.random.default_rng(seed); t = things(); ix = r.permutation(len(t))[:n]; ks = np.exp(r.normal(size=n) * .3) * .92; gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(ix, ks)]; b = Bodies(gs, 2.4)
    B = (0, 0, *size); c = 7; p = r.permutation(28)[:n]; b.x = np.c_[(p % c + .5) * size[0] / c, (p // c + .5) * size[1] / 4, r.uniform(0, 6.283, n)]; b.run(150, B, mu=.4, damp=.4)
    w = 1 / (1 + np.arange(n)) ** 1.35; w[-8:] = 0; w /= w.sum(); im, iI = b.im.copy(), b.iI.copy(); start = b.x.copy(); tr = [b.x.copy()]; cnt = np.zeros(n, int); last = np.full(n, -1)
    for u in range(uses):
        i = int(r.choice(n, p=w)); cnt[i] += 1; last[i] = u; g = gs[i]; a = r.normal() * .35 + (0 if r.random() < .8 else np.pi); z = put(g, 0, 0, a).bounds; b.v[:] = 0
        x = np.clip(size[0] * .62 + r.normal() * 85, -z[0] + 1, size[0] - z[2] - 1); y1 = size[1] - z[3] - 2 - abs(r.normal()) * 25
        b.im[i] = 0; b.iI[i] = 0
        for k in range(24): b.x[i] = [x, y1 + (1 - k / 23) * 0, a]; b.run(3, B, mu=.35, damp=.25, it=10)
        b.im[i], b.iI[i] = im[i], iI[i]; b.run(12, B, mu=.4, damp=.2, it=12); tr.append(b.x.copy())
    return b, t, ix, ks, start, np.array(tr), cnt, last
if __name__ == "__main__":
    s = time.time(); b, t, ix, ks, st, tr, cnt, last = drawer(); print("s", round(time.time() - s)); go = np.linalg.norm(np.diff(tr[:, :, :2], axis=0), axis=2).sum(0)
    for i in range(len(ix)): print(i, "used", cnt[i], "last", last[i], "travelled", round(go[i]), "y", round(b.x[i, 1]), "x", round(b.x[i, 0]))
    un = sum(b.geo(i).area for i in range(len(ix))) - unary_union([b.geo(i) for i in range(len(ix))]).area; print("overlap", un)
    pickle.dump(dict(x=b.x, ix=ix, ks=ks, tr=tr, cnt=cnt, last=last), open(W / "q05.pkl", "wb")); o = []
    for i in range(len(ix)): o += drawn(t[ix[i]], *b.x[i], k=ks[i])
    draw(o + [dict(p=tr[:, i, :2], w=.5, c="#AF3029" if cnt[i] == 0 else "#4385BE") for i in range(len(ix)) if cnt[i] < 2], (620, 400), 1600).save(W / "q05-look.jpg")
