"""Solid joints: boxes added and taken away on a grid, true hidden lines, parallel projection."""
from mechanism_o_lib import *
def edges(vol, h=1.):
    """All sharp edges of a voxel solid: runs along each axis. vol: bool [x,y,z]."""
    v = np.pad(vol, 1); o = []
    for ax in range(3):
        b, c = [i for i in range(3) if i != ax]; m = np.moveaxis(v, (ax, b, c), (0, 1, 2)); q = np.stack([m[:, :-1, :-1], m[:, 1:, :-1], m[:, :-1, 1:], m[:, 1:, 1:]], -1).astype(int); n = q.sum(-1)
        e = (n == 1) | (n == 3) | ((n == 2) & (q[..., 0] == q[..., 3])); code = q @ [1, 2, 4, 8] * e
        for j, k in zip(*np.where(e.any(0))):
            c0 = code[:, j, k]; i = 0
            while i < len(c0):
                if c0[i]:
                    i1 = i
                    while i1 < len(c0) and c0[i1] == c0[i]: i1 += 1
                    a = np.zeros(3); z = np.zeros(3); a[ax], z[ax] = i - 1, i1 - 1; a[b] = z[b] = j; a[c] = z[c] = k; o.append((a * h, z * h)); i = i1
                else: i += 1
    return o
class View:
    def __init__(s, az=.7, el=.55, scale=1., at=(150, 109)):
        ca, sa, ce, se = np.cos(az), np.sin(az), np.cos(el), np.sin(el)
        s.R = np.array([[ca, sa, 0], [-sa * se, ca * se, ce], [sa * ce, -ca * ce, se]]); s.k = scale; s.at = V(*at)   # rows: right, up, toward eye
    def pt(s, p): q = np.asarray(p) @ s.R.T; return np.stack([q[..., 0] * s.k + s.at[0], -q[..., 1] * s.k + s.at[1]], -1)
def visible(p, vols, eye, step=.35, reach=400):
    """Is each point seen? March towards the eye through every solid (vol, origin)."""
    p = np.asarray(p); vis = np.ones(len(p), bool); t = np.arange(.06, reach, step)
    for v, o in vols:
        N = np.array(v.shape); lo = np.array(o, float)
        for i in np.where(vis)[0]:
            # slab test
            with np.errstate(divide="ignore", invalid="ignore"): t0 = (lo - p[i]) / eye; t1 = (lo + N - p[i]) / eye
            a, b = np.nanmax(np.minimum(t0, t1)), np.nanmin(np.maximum(t0, t1))
            if b <= max(a, 0): continue
            tt = np.arange(max(a, 0) + .05, b, step); q = np.floor(p[i] + tt[:, None] * eye - lo).astype(int); ok = ((q >= 0) & (q < N)).all(1); q = q[ok]
            if len(q) and v[q[:, 0], q[:, 1], q[:, 2]].any(): vis[i] = False
    return vis
def drawsolids(s, vols, view, hid=False, w=.4, ds=.5):
    eye = view.R[2]
    for v, o in vols:
        for a, b in edges(v):
            a, b = a + o, b + o; L = np.abs(b - a).sum(); n = max(2, int(L / ds)); m = a + (b - a) * ((np.arange(n) + .5) / n)[:, None]
            # nudge off the surface: a point is seen if any of the four offsets round the edge is seen
            ax = int(np.argmax(np.abs(b - a))); oth = [i for i in range(3) if i != ax]; vis = np.zeros(n, bool)
            for x in (-.04, .04):
                for y in (-.04, .04):
                    d = np.zeros(3); d[oth[0]] = x; d[oth[1]] = y; q = m + d; inn = np.zeros(n, bool)
                    for vv, oo in vols:
                        g = np.floor(q - oo).astype(int); ok = ((g >= 0) & (g < vv.shape)).all(1); inn[ok] |= vv[tuple(g[ok].T)]
                    k = ~inn & ~vis
                    if k.any(): vis[np.where(k)[0]] = visible(q[k], vols, eye)
            i = 0
            while i < n:
                j = i
                while j < n and vis[j] == vis[i]: j += 1
                P = view.pt(np.array([a + (b - a) * i / n, a + (b - a) * j / n]))
                if vis[i]: s.st.append((P, 0, w, None, None))
                elif hid: s.st += [(d, 0, .2, "raw", None) for d in dash(P, 1.8, 1.)]
                i = j
def e01(seed=1, name="o-e01-burr", az=.65, el=.5, pull=13, hid=False, scale=2.4, n=3):
    """Three square bars notched through one another; drawn off along their own directions."""
    r = np.random.default_rng(seed); L, w = 44, 12; N = 60; G = np.zeros((3, N, N, N), bool); c = N // 2; h = w // 2
    for i in range(3):
        ix = [slice(c - h, c + h)] * 3; ix[i] = slice(c - L // 2, c + L // 2); off = r.integers(-2, 3, 2); G[i][tuple(ix)] = True
    own = r.integers(0, 3, (6, 6, 6)); own = np.repeat(np.repeat(np.repeat(own, 2, 0), 2, 1), 2, 2); C = slice(c - h, c + h)
    for i in range(3): G[i][C, C, C] &= own == i
    s = Sheet(seed, .25, .03); vols = []
    for i in range(3): d = np.zeros(3); d[i] = [pull, -pull * 1.7, pull * 1.5][i]; vols.append((G[i], d - c))
    drawsolids(s, vols, View(az, el, scale), hid); s.save(name, seed=seed)
if __name__ == "__main__":
    e01()
    e01(2, "o-e02-burr-seen-through", .5, .35, 0, True, 3.)
