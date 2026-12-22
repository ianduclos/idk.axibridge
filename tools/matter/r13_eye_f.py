"""McCollough's pair. Look at sheet A for some minutes, moving your eyes: upright bars on red, level bars on green. For hours after, black upright bars look
greenish and level ones pinkish. Sheet B is black only. dye() predicts what B looks like to somebody who has seen A."""
from r13_eye_lens import *
from r13_eye_d import st
def slabs(S, n, seed, big=(.18, .5)):
    "Rectangles laid over each other, each with its own direction. Returns a map: 0 level, 1 upright, on 1 mm cells, and the pile number."
    r = np.random.default_rng(seed); W, H = int(S[0]), int(S[1]); m = np.zeros((H, W), int); k = np.zeros((H, W), int)
    for i in range(n):
        w, h = r.uniform(*big) * W * r.choice([.35, 1.]), r.uniform(*big) * H * r.choice([.5, 1.3]); x, y = r.uniform(-.1, .95) * W, r.uniform(-.1, .95) * H; a, b, c, d = [int(max(0, v)) for v in (x, x + w, y, y + h)]; m[c:d, a:b] = 1 - (np.bincount(m[c:d, a:b].ravel()).argmax() if m[c:d, a:b].size else 0); k[c:d, a:b] = i + 1
    return m, k
def bars(m, k, pitch, off=0., margin=10):
    "Straight runs at a fixed pitch through each slab; neighbouring ends in a slab are joined, so that a slab is one line."
    H, W = m.shape; o = []; key = m + 2 * k; nk = key.max() + 1
    for v in np.unique(key):
        lab, n = nd.label(key == v); 
        for l in range(1, n + 1):
            M_ = lab == l; up = v % 2 == 1; M_ = M_.T if up else M_; cur = None; flip = 1; h, w = M_.shape; mw, mh = (H, W) if up else (W, H)
            for y in np.arange(margin + off, h - margin, pitch):
                row = np.r_[0, M_[int(y)].astype(int), 0]; row[:margin + 1] = 0; row[-margin - 1:] = 0; e = np.flatnonzero(np.diff(row)); runs = list(zip(e[::2] + pitch * .5, e[1::2] - pitch * .5)); runs = [q for q in runs if q[1] - q[0] > pitch * 2]
                if len(runs) != 1:
                    if cur is not None: o.append((up, cur)); cur = None
                    for a, b in runs: o.append((up, A([[a, y], [b, y]])))
                    continue
                a, b = runs[0]; q = A([[a, y], [b, y]])[::flip]
                if cur is not None and abs(cur[-1, 0] - q[0, 0]) < pitch * 1.5: cur = np.vstack([cur, q])
                else:
                    if cur is not None: o.append((up, cur))
                    cur = q
                flip = -flip
            if cur is not None: o.append((up, cur))
    return [(u, q[:, ::-1] if u else q) for u, q in o]
def pair(which):
    S = (560., 420.); P = 4.4
    m, k = slabs(S, 13, 7 if which == "a" else 21); b = bars(m, k, P); o = [dict(p=res(q, 2.), w=2., c=INK) for u, q in b]
    if which == "b": return o, S
    f = bars(m, k, P, off=P / 2); return [dict(p=res(q, 2.), w=2., c=RED if u else "#879A39") for u, q in f] + o, S
def f01(): return pair("a")
def f02(): return pair("b")
def wild(seed, which, S=(600., 440.), cell=2.):
    "The pair again, both sheets drawn by the over-excited cortex. Colour goes only between lines that run nearly upright or nearly level."
    from r13_eye_cortex import Cortex, lines
    nx, ny = int(S[0] / cell), int(S[1] / cell); c = Cortex(nx, ny, reach=13, hat=1.6, wide=.8, iso=.12, beta=.5); r = np.random.default_rng(seed); z = nd.gaussian_filter(r.normal(size=(ny, nx)), 26); z /= z.std(); y, x = np.mgrid[:ny, :nx]; rim = np.minimum.reduce([x, y, nx - 1 - x, ny - 1 - y]); phi = c.phi
    g = (.8 + .75 * ease((z + .75) / .5)) * ease((rim - 3) / 5); m = nd.gaussian_filter(r.normal(size=(ny, nx)), 20); m = np.tanh(m / m.std() * 1.6)[..., None]; pull = .16 * (m * np.cos(2 * phi)[None, None])
    a = c.run(pull, gain=g, steps=220, seed=seed, asym=.6); q, E = lines(a, cell, gap=2.1, lo=.32, least=14.); q = [p for p in q if len(p) > 12]; o = [dict(p=p, w=2., c=INK) for p in q]
    if which == "b": return o, S
    f = []; Q = np.vstack([res(p, .7) for p in q]); own = np.concatenate([np.full(len(res(p, .7)), i) for i, p in enumerate(q)]); t = cKDTree(Q); laid = np.zeros((int(S[1] * 2) + 4, int(S[0] * 2) + 4), bool)
    for i, p in enumerate(q):
        p = res(p, .7); T_ = np.gradient(p, axis=0); an = np.degrees(np.arctan2(np.abs(T_[:, 1]), np.abs(T_[:, 0])))
        for sg in (1, -1):
            n_ = np.c_[-T_[:, 1], T_[:, 0]] / np.maximum(1e-9, np.hypot(*T_.T))[:, None]; v = p + n_ * sg * 2.1; d, _ = t.query(v); ix = np.clip((v * 2).astype(int), 0, [laid.shape[1] - 1, laid.shape[0] - 1]); ok = (d > 1.55) & ~laid[ix[:, 1], ix[:, 0]]; k = np.where(~ok, 0, np.where(an > 62, 1, np.where(an < 28, 2, 0))); e = np.r_[0, np.flatnonzero(np.diff(k)) + 1, len(k)]
            for x0, x1 in zip(e[:-1], e[1:]):
                if k[x0] and x1 - x0 > 8:
                    f.append(dict(p=v[x0:x1], w=2., c=(RED, "#879A39")[k[x0] - 1]))
                    for u in ix[x0:x1]: laid[max(0, u[1] - 2):u[1] + 3, max(0, u[0] - 2):u[0] + 3] = True
    return f + o, S
def f03(): return wild(5, "a")
def f04(): return wild(12, "b")
def dye(L, mm, strength=.13):
    "Energy of upright and level bars, turned into the colours an adapted eye would add."
    g = 1 - L[..., 1]; s = 1.1 / mm; v, h = nd.gaussian_filter(g, s, order=(0, 1)) ** 2, nd.gaussian_filter(g, s, order=(1, 0)) ** 2; v, h = nd.gaussian_filter(v, 3 / mm), nd.gaussian_filter(h, 3 / mm); d = ((v - h) / (v + h + .1 * (v + h).max()))[..., None]; w = nd.gaussian_filter(g, .3)[..., None]
    return np.clip(L * (1 + strength * d * A([-1, 1, .1]) * (1 - w)), 0, 1)
if __name__ == "__main__":
    for n in sys.argv[1:]: s, size = globals()[n](); quick(n, s, size); print(n, len(s), ink_time(s), flush=True); L = light(s, size, 1100); show(n + "-dyed", dye(L, .5), h=700)
