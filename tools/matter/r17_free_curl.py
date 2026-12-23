"""Hairs that roll up: curvature grows with age, a tip stops at any ink of its own kind, its own earlier self included. Children leave on the outer side and turn the other way."""
from r17_free_grow import *
@nb.njit(cache=True)
def _curl(own, when, old, sx, sy, sa, st, sk, sep, k0, tight, br, noise, life, step, seed, maxtips, maxpts, through, cell, fc, fresh):
    np.random.seed(seed); H, W = own.shape; FH, FW = sep.shape; X = np.zeros(maxtips); Y = np.zeros(maxtips); T = np.zeros(maxtips); K = np.zeros(maxtips); D = np.zeros(maxtips); born = np.zeros(maxtips); age = np.zeros(maxtips); par = np.full(maxtips, -1, np.int64); pa = np.zeros(maxtips); lastb = np.zeros(maxtips); alive = np.zeros(maxtips, np.bool_)
    head = np.full(maxtips, -1, np.int64); px = np.zeros(maxpts, np.float32); py = np.zeros(maxpts, np.float32); prev = np.full(maxpts, -1, np.int64); npt = 0; n = len(sx); order = np.zeros(maxtips, np.int64); t = 0.
    for i in range(n): X[i] = sx[i]; Y[i] = sy[i]; T[i] = sa[i]; born[i] = st[i]; K[i] = sk[i]; alive[i] = True
    while npt < maxpts - maxtips:
        t += step; m = 0; left = 0
        for i in range(n):
            if alive[i]:
                left += 1
                if born[i] <= t: order[m] = i; m += 1
        if left == 0: break
        for j in range(m - 1, 0, -1): k = np.random.randint(0, j + 1); order[j], order[k] = order[k], order[j]
        for q in range(m):
            i = order[q]; fi = min(FH - 1, max(0, int(Y[i] / fc))); fj = min(FW - 1, max(0, int(X[i] / fc))); s = sep[fi, fj]
            D[i] = D[i] * .97 + np.random.normal() * noise[fi, fj] * .24; kk = K[i] * k0[fi, fj] * (1 + age[i] * tight[fi, fj]) + D[i]; a = T[i] + max(-1.1, min(1.1, kk)) * step
            x = X[i] + np.cos(a) * step; y = Y[i] + np.sin(a) * step; ci = int(y / cell); cj = int(x / cell)
            if ci < 2 or cj < 2 or ci >= H - 2 or cj >= W - 2: alive[i] = False; continue
            r = max(1, int(np.ceil(s / cell))); hit = False; dx = np.cos(a); dy = np.sin(a)
            for u in range(-r, r + 1):
                for v in range(-r, r + 1):
                    d2 = u * u + v * v
                    if d2 > r * r: continue
                    yy = ci + u; xx = cj + v
                    if yy < 0 or xx < 0 or yy >= H or xx >= W: continue
                    o = own[yy, xx]
                    if o == 0: continue
                    f = v * dx + u * dy
                    if f < 0: continue
                    if o == -1: hit = hit or d2 <= 2; continue
                    if o == i + 1:
                        if age[i] - when[yy, xx] < s * 3.2: continue
                    elif o == par[i] + 1:
                        if abs(when[yy, xx] - pa[i]) < s * 4 and age[i] < s * 5: continue
                    elif par[o - 1] == i and abs(age[i] - pa[o - 1]) < s * 5: continue
                    hit = True
            if old[ci, cj] > 0 and np.random.random() > through ** (old[ci, cj] * step): hit = True
            if np.random.random() > np.exp(-step / life[fi, fj]): hit = True
            if hit: alive[i] = False; continue
            if head[i] < 0: px[npt] = X[i]; py[npt] = Y[i]; prev[npt] = -1; head[i] = npt; npt += 1
            X[i] = x; Y[i] = y; T[i] = a; age[i] += step; px[npt] = x; py[npt] = y; prev[npt] = head[i]; head[i] = npt; npt += 1; own[ci, cj] = i + 1; when[ci, cj] = age[i]
            if n < maxtips and age[i] - lastb[i] > s * 2.5 and np.random.random() < br[fi, fj] * step:
                sg = -np.sign(K[i]); X[n] = x; Y[n] = y; T[n] = a + sg * (.35 + .4 * np.random.random()); K[n] = sg * (.6 + .8 * np.random.random()); born[n] = t; par[n] = i; pa[n] = age[i]; alive[n] = True; lastb[i] = age[i]; n += 1
        if fresh > 0 and np.random.random() < fresh * step and n < maxtips:   # a new hair starts where there is room
            for tr in range(40):
                ci = np.random.randint(12, H - 12); cj = np.random.randint(12, W - 12); ok = True; e = int(1.6 * sep[min(FH - 1, int(ci * cell / fc)), min(FW - 1, int(cj * cell / fc))] / cell) + 1
                for u in range(-e, e + 1):
                    for v in range(-e, e + 1):
                        if 0 <= ci + u < H and 0 <= cj + v < W and own[ci + u, cj + v] != 0: ok = False
                if ok: X[n] = cj * cell; Y[n] = ci * cell; T[n] = np.random.random() * 6.283; K[n] = (1 if np.random.random() < .5 else -1) * (.6 + .8 * np.random.random()); born[n] = t; alive[n] = True; n += 1; break
        if t > 900: break
    return n, head, prev, px, py, age
def curls(G, seeds, sep, k0, tight, br, noise=.01, life=400., through=1., seed=1, step=.2, fresh=0., tips=300000, pts=8000000, least=1.5, ink_=1., blur=1.):
    from scipy.ndimage import gaussian_filter
    q = np.asarray(seeds, float); own = np.where(G.walls, -1, 0).astype(np.int32); f = lambda v: G.f(v).copy()
    n, head, prev, px, py, age = _curl(own, np.zeros(own.shape, np.float32), G.old, q[:, 0], q[:, 1], q[:, 2], q[:, 3], q[:, 4], f(sep), f(k0), f(tight), f(br), f(noise), f(life), step, seed, tips, pts, float(through), CELL, G.FC, float(fresh)); out = []
    for i in range(n):
        if head[i] < 0 or age[i] < least: continue
        k = head[i]; z = []
        while k >= 0: z.append(k); k = prev[k]
        z = np.array(z[::-1]); out.append((silk(np.c_[px[z], py[z]].astype(float), .5, .25), 0))
    d = gaussian_filter((own > 0).astype(np.float32), blur / CELL); G.old = np.maximum(G.old, np.clip(d / max(1e-6, np.quantile(d[own > 0], .5)), 0, 1.5) * ink_); return out
def strewn(n, box, rng, t=40.): return np.c_[rng.uniform(box[0], box[0] + box[2], n), rng.uniform(box[1], box[1] + box[3], n), rng.uniform(0, 6.283, n), rng.uniform(0, t, n), rng.choice([-1, 1], n) * rng.uniform(.6, 1.4, n)]
if __name__ == "__main__":
    import time
    T = "r17-free"; G = Ground(); only(G, shapely.box(13, 13, 581, 407)); rng = np.random.default_rng(1); t0 = time.time()
    a = curls(G, strewn(60, (30, 30, 530, 360), rng), sep=lambda q: .7 + 1.5 * (q[..., 0] / 594) ** 2, k0=.03, tight=.05, br=.09, noise=.012, fresh=2.); print(len(a), metres(a), time.time() - t0)
    print(show("k1", ink(a, .4, "#241A18"), T, boxes=[(60, 150, 60, 45), (270, 200, 60, 45), (440, 280, 60, 45)]))
