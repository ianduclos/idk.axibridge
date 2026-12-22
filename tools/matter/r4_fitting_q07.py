"""q07: half a sheet of cloth on a bed of crumbs; the crumb that bears least is taken away, again and again, until the big thing comes down."""
from r4_fitting_lib import *
import time
S = (560, 640); FL = (0, 0, S[0], S[1]); s0 = time.time(); r = np.random.default_rng(8); t = things(); big = int(sys.argv[1]); K = 4.1; N = 210
ix = r.choice(len(t), N); ks = np.exp(r.normal(size=N) * .45) * .21; gs = [affinity.scale(t[big]["poly"], K, K, origin=(0, 0)).simplify(.5)] + [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.1) for i, k in zip(ix, ks)]
b = Rub(gs, 2.4, 1., whisker=.5); b.w = b.m / b.m[1:].mean(); b.w[0] = 60; c = 20; p = np.arange(N); G = (0, .15)
b.x[0] = [280, 100, float(sys.argv[2])]; b.x[1:] = np.c_[(p % c + .5) * S[0] / c, 330 + (p // c + .5) * 27, r.uniform(0, 6.283, N)]; b.on[0] = False
for k in np.linspace(.2, 1, 25): b.k[1:] = k; b.relax(20, FL, g=(0, 1.))
b.mu = .15; b.relax(2500, FL, tol=.002, g=(0, 1.)); b.relax(1500, FL, tol=.002, g=G)
top = min(put(b.core[i], *b.x[i]).bounds[1] for i in range(1, N + 1)); b.on[0] = True; b.x[0, 1] += top - put(gs[0], *b.x[0]).bounds[3] - 1; b.mu = .6
for _ in range(25):
    y = b.x.copy(); b.relax(400, FL, tol=.0015, g=G)
    if np.abs(b.x[0] - y[0]).max() < .02: break
y = b.x.copy()
for _ in range(4): b.relax(400, FL, tol=0, g=G)
print("settled in", round(time.time() - s0), "s; control, nothing taken: big moves", np.abs(b.x[0] - y[0])[:2].max().round(3), "mm, crumbs", np.abs(b.x[1:] - y[1:])[:, :2].max().round(2), flush=True)
hist, states = [], []
while b.on.sum() > 2 and time.time() - s0 < 110:
    j = np.flatnonzero(b.on)[1:]; states.append((b.x.copy(), b.on.copy(), b.log.copy())); g = j[np.argsort(b.ld[j])[:4 if len(j) > 60 else 1]]; y0 = b.x[0].copy(); b.on[g] = False
    for _ in range(6):
        z = b.x[0].copy(); b.relax(300, FL, tol=.0015, g=G)
        if np.abs(b.x[0] - z).max() < .03: break
    hist.append((len(j), round(b.x[0, 1] - y0[1], 2), round(b.x[0, 0] - y0[0], 2), round(b.x[0, 2] - y0[2], 3)))
print("crumbs before, drop, slide, turn:"); print([h for h in hist if abs(h[1]) > 1.5 or abs(h[3]) > .01]); print("s", round(time.time() - s0)); pickle.dump(dict(states=states, hist=hist, ix=ix, ks=ks, big=big, K=K, S=S), open(W / f"q07-{big}.pkl", "wb"))
def pic(k):
    x, on, _ = states[k]; o = drawn(t[big], *x[0], k=K)
    for i in np.flatnonzero(on)[1:]: o += drawn(t[ix[i - 1]], *x[i], k=ks[i - 1])
    return o
if __name__ == "__main__":
    for n, k in enumerate((0, len(states) // 2, len(states) * 3 // 4, len(states) - 1)): draw(pic(k), S, 1000).save(W / f"q07-{big}-look{n}.jpg")
