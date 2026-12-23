"""Paint for pens. A brush of many bristles is dragged over a sheet that is still wet. Every bristle carries its own mixture, picks up what it
drags through, leaves some, runs dry. The result is not an image but an amount of each ink and a direction at every spot; then it is DRAWN:
each pen lays strokes along the direction the paint was moved in, as many as its ink asks for. Colours mix because inks lie in one place.

    P = Paint(inks=[...], size=A2)                      inks: pen colours
    P.drag(path, width, load=(..per ink..), wet=.5, pick=.12, dry=600, angle=None, mask=None)
    P.scrape(path, width, keep=.2)                      a hard edge takes the paint off and pushes it aside
    S = P.strokes(w=.4, seed=1)
"""
from r17_lib import *
import numba as nb
G = .5                                                  # mm per cell

@nb.njit(cache=True)
def _drag(Q, D, px, py, tx, ty, wid, ang, load, wear, n, pick, lay, dry, grain, tooth, mask, seed, dirt):
    H, W, C = Q.shape; np.random.seed(seed); L = np.zeros((n, C)); full = np.zeros(n); offs = np.zeros(n); pr = np.zeros(n)
    for b in range(n):
        offs[b] = (b + np.random.random()) / n * 2 - 1; f = wear[b]; full[b] = f
        for c in range(C): L[b, c] = load[b, c] * f
        pr[b] = np.random.random()
    s = 0.
    for i in range(1, len(px)):
        d = np.hypot(px[i] - px[i - 1], py[i] - py[i - 1]); s += d; ca, sa = np.cos(ang[i]), np.sin(ang[i]); hw = wid[i] / 2
        if hw < .1: continue
        fade = np.exp(-s / dry)
        for b in range(n):
            pr[b] += (np.random.random() - .5) * .18; pr[b] = min(1., max(0., pr[b]))
            x = px[i] + ca * offs[b] * hw; y = py[i] + sa * offs[b] * hw; cx, cy = int(x / G), int(y / G)
            if cx < 0 or cy < 0 or cx >= W or cy >= H or mask[cy, cx] < .5: continue
            # a bristle touches when it is pressed and wet enough for the tooth of the paper; where paint lies already it always touches
            wetc = 0.
            for c in range(C): wetc += Q[cy, cx, c]
            touch = pr[b] * .5 + .5 * fade * full[b] + .25 * min(1., wetc)
            if touch < grain[cy, cx] * tooth: continue
            # give: what the bristle still has, less where the spot is full. take: a share of what lies there. The bristle stays dirty.
            bt = 0.
            for c in range(C): bt += L[b, c]
            room = max(0., 1 - wetc / 3.2); g = lay * fade * room; u = pick if wetc > .05 else 0.
            for c in range(C):
                q = Q[cy, cx, c]; Q[cy, cx, c] = q * (1 - u) + g * L[b, c] + (u * wetc * L[b, c] / bt * .97 if bt > 1e-6 else 0.); L[b, c] += dirt * (q - L[b, c] * wetc / max(bt, 1e-6)) if wetc > .15 else 0.
                if L[b, c] < 0: L[b, c] = 0.
            k = .45; D[cy, cx, 0] = D[cy, cx, 0] * (1 - k) + tx[i] * k; D[cy, cx, 1] = D[cy, cx, 1] * (1 - k) + ty[i] * k

@nb.njit(cache=True)
def _lay(T, D, w, step, most, least, seed, tries, fill):
    "Strokes for one ink: start where ink is missing, follow the paint, stop where it is paid. T in passes; fill: what one stroke gives a cell."
    H, W = T.shape; np.random.seed(seed); need = T.copy(); out = []; n = 0; order = np.random.permutation(H * W)
    for r in range(tries):
        lim = [.75, .5, .34, .22][min(r, 3)]
        for q in order:
            y0, x0 = q // W, q % W
            if need[y0, x0] < lim: continue
            pts = np.zeros((2 * most + 1, 2)); lo = hi = most; ox, oy = x0 + np.random.random(), y0 + np.random.random(); pts[most, 0] = ox; pts[most, 1] = oy
            for sg in (1, -1):
                x, y = ox, oy; hx, hy = 0., 0.
                for k in range(most):
                    j, i = int(y), int(x); dx, dy = D[j, i, 0], D[j, i, 1]; m = np.hypot(dx, dy)
                    if m < 1e-3:
                        if k == 0: dx, dy = np.cos(seed * 1.), np.sin(seed * 1.)
                        else: dx, dy = hx, hy
                    else: dx, dy = dx / m, dy / m
                    if k == 0: dx, dy = dx * sg, dy * sg
                    elif dx * hx + dy * hy < 0: dx, dy = -dx, -dy
                    if k: dx, dy = .6 * hx + .4 * dx, .6 * hy + .4 * dy
                    m = np.hypot(dx, dy)
                    if m < .2: break
                    hx, hy = dx / m, dy / m; x += hx * step; y += hy * step
                    if x < 0 or y < 0 or x >= W or y >= H or need[int(y), int(x)] < lim * .45: break
                    if sg > 0: hi += 1; pts[hi, 0] = x; pts[hi, 1] = y
                    else: lo -= 1; pts[lo, 0] = x; pts[lo, 1] = y
            if hi - lo < least: continue
            p = pts[lo:hi + 1].copy()
            for k in range(len(p)):
                x, y = p[k, 0], p[k, 1]
                for jj in range(-1, 2):
                    for ii in range(-1, 2):
                        a, b = int(y) + jj, int(x) + ii
                        if 0 <= a < H and 0 <= b < W:
                            d2 = (a + .5 - y) ** 2 + (b + .5 - x) ** 2; need[a, b] -= fill * step * np.exp(-d2 / .8)
            out.append(p); n += 1
    return out

class Paint:
    def __init__(s, inks, size=L.A2, seed=0):
        s.inks, s.size = inks, size; s.H, s.W = int(size[1] / G), int(size[0] / G); s.Q = np.zeros((s.H, s.W, len(inks))); s.D = np.zeros((s.H, s.W, 2)); s.r = np.random.default_rng(seed); s.k = seed
        from scipy.ndimage import gaussian_filter as gf
        a = gf(s.r.normal(size=(s.H, s.W)), 1.1); b = gf(s.r.normal(size=(s.H, s.W)), (1.2, 7)); a = a / a.std() + .7 * b / b.std(); s.grain = np.argsort(np.argsort(a.ravel())).reshape(a.shape) / a.size
    def area(s, g):
        x, y = np.meshgrid((np.arange(s.W) + .5) * G, (np.arange(s.H) + .5) * G); return shapely.contains_xy(g, x, y).astype(float)
    def drag(s, path, width, load, pick=.1, lay=.3, dry=700., dirt=.02, angle=None, mask=None, tooth=.75, streak=.6, split=None, soft=0.):
        """width: mm, or an array along the path. angle: fixed angle of a flat brush (None: always square to the path). load: passes of each ink;
        split: another load, the brush carries `load` at one end and `split` at the other. streak: how unequal the bristles are."""
        s.k += 1; p = silk(path, soft, G * .6) if soft else res(path, G * .6); t = np.gradient(p, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]
        for i in (0, 1): t[:, i] = gaussian_filter1d(t[:, i], 6)
        w = np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(np.atleast_1d(width))), np.atleast_1d(width).astype(float)); a = np.arctan2(t[:, 1], t[:, 0]) + np.pi / 2 if angle is None else np.full(len(p), float(angle)); n = max(4, int(w.max() / G * 1.5))
        g = gaussian_filter1d(s.r.normal(size=n), 1.2); h = gaussian_filter1d(s.r.normal(size=n), n / 14 + 1); v = np.clip(1 + streak * (.6 * g / g.std() + .6 * h / h.std()), .02, 2.4); l = A(load, float)
        u = np.linspace(0, 1, n)[:, None]; m = l[None] if split is None else l[None] * (1 - ease(u * 1.6 - .3)) + A(split, float)[None] * ease(u * 1.6 - .3)
        _drag(s.Q, s.D, p[:, 0], p[:, 1], t[:, 0], t[:, 1], w, a, np.broadcast_to(m, (n, len(l))).copy(), v, n, pick, lay, dry, s.grain, tooth, np.ones((s.H, s.W)) if mask is None else mask, s.k, dirt)
    def scrape(s, path, width, pick=.35, mask=None, tooth=.3, **k): s.drag(path, width, np.zeros(len(s.inks)), pick=pick, lay=.0, dirt=.05, dry=1e6, mask=mask, tooth=tooth, streak=.8, **k)
    def strokes(s, w=.4, most=2.6, seed=1, long=60., short=2.2, m=11, only=None):
        from scipy.ndimage import gaussian_filter as gf
        D = np.stack([gf(s.D[..., i], .8) for i in (0, 1)], 2); S = []; e = sheet(s.size, m); step = .8
        for c, col in enumerate(s.inks):
            ww = w[c] if hasattr(w, "__len__") else w; T = np.minimum(gf(s.Q[..., c], .55) * np.minimum(1, most / np.maximum(1e-6, s.Q.sum(2))), most); T[T < .06] = 0
            for q in _lay(T, D, ww, step, int(long / G / step / 2), int(short / G / step), seed + c, 4, .37 * ww / G * 1.0): S.append(dict(p=q * G, w=ww, c=col))
        S = [dict(x, p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(x["p"]), .04))) for x in S]; return inside(S, e)
