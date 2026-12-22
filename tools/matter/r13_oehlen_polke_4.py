"""An outburst repeated until it is wallpaper, and work that quietens it. A pen cannot cover; it can only draw the loud line more calmly."""
from r13_oehlen_polke_3 import *
def outburst(seed=3, n=26, jump=.75):
    "One fit of temper from (0,0) to (1,0): long slashes back and forth, a knot, a tail. Smooth, one line."
    r = np.random.default_rng(seed); q = [A([0., 0.])]; a = r.uniform(0, 6)
    for i in range(n): a += np.pi + r.normal(0, .55); q.append(A([.5, 0]) + A([np.cos(a), np.sin(a) * .8]) * jump * r.uniform(.25, 1.) + r.normal(0, .06, 2))
    q.append(A([1., 0.])); q = A(q); t = np.arange(len(q)); u = np.linspace(0, len(q) - 1, 40 * len(q)); from scipy.interpolate import PchipInterpolator as Pc; z = Pc(t, q)(u); return np.c_[nd.gaussian_filter1d(z[:, 0], 9, mode="nearest"), nd.gaussian_filter1d(z[:, 1], 9, mode="nearest")]
def calm(line, much, reach=1400, step=.6):
    """The same line, drawn more calmly where much(xy) is near 1: each point becomes a running mean of its neighbours along the line, over a stretch that grows with `much`.
    At 0 nothing changes; at 1 only the general direction is left."""
    p = res(line, step); L = [p]; s = [0.]
    for z in np.geomspace(2, reach, 14): L.append(np.c_[nd.gaussian_filter1d(p[:, 0], z, mode="reflect"), nd.gaussian_filter1d(p[:, 1], z, mode="reflect")]); s.append(z)
    L = A(L); m = np.clip(much(L[-1]), 0, 1); m = nd.gaussian_filter1d(m, 60); lv = m * (len(L) - 1); i = np.minimum(lv.astype(int), len(L) - 2); f = (lv - i)[:, None]; k = np.arange(len(p)); return L[i, k] * (1 - f) + L[i + 1, k] * f
def paper(W, H, unit, rowh, seed, ext=2, **k):
    m = outburst(seed, **k); o = []
    for j, y in enumerate(np.arange(rowh * .5, H, rowh)):
        n = int(W / unit) + 2 * ext; x0 = -ext * unit + (unit / 2 if j % 2 else 0); o.append(np.vstack([(m[:-1] + [i, 0]) * unit + [x0, y] for i in range(n)]))
    return o
def n09_temper_wallpaper():
    """One outburst, repeated exactly in half-drop until it is wallpaper. In a wedge the same lines are drawn more calmly, until only threads are left. Nothing is covered; the quiet is made of the same ink."""
    W, H = 700, 700; q = paper(W, H, 62, 25, 3); mu = lambda z: ease((z[:, 0] * .55 + z[:, 1] * .35 - 210 + 60 * np.sin(z[:, 1] / 90)) / 230); return clip([dict(p=calm(p, mu, reach=500), w=.5, c=INK) for p in q], W, H, 6), (W, H), (200, 220, 180, 130)
def n08_gone_over_in_patches():
    """The outburst repeated large. Somebody has gone over the wall in patches, drawing the same lines more calmly, never quite to the end."""
    W, H = 720, 720; q = paper(W, H, 190, 72, 5, n=22); g = noise_(W, H, 85, 4); mu = lambda z: .78 * ease((g.at(z) - .05) / .9); return clip([dict(p=calm(p, mu, reach=1100), w=.8, c=INK) for p in q], W, H, 6), (W, H), (200, 220, 180, 130)
def noise_(W, H, scale, seed): a = nd.gaussian_filter(np.random.default_rng(seed).normal(size=(H // 4, W // 4)), scale / 4, mode="reflect"); return Grid((a - a.mean()) / a.std(), W, H)
if __name__ == "__main__": run(globals())
