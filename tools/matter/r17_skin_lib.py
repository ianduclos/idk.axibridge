"""Round 17, skin: things that cover each other. A Pile is drawn back to front; whatever is put on top cuts away what is under it, so no ink is laid twice.
    P = Pile(); P.put(area, strokes, gap=.6)     strokes are cut to the area, all older strokes are cut away from it (gap: a hair of paper around)
    lock(p, r, ...)  a tapering bundle that lies along p: lines leave where they would close up, so it can come to a point without a blot"""
from r17_lib import *
T = "r17-skin"; K, RED, BLU, YEL, GRN, ORG, GRY = "#100F0F", "#AF3029", "#205EA6", "#D0A215", "#66800B", "#DA702C", "#878580"
class Pile:
    def __init__(s): s.S = []
    def put(s, g, S, gap=0., cut=True):
        s.S = outside(s.S, g.buffer(gap) if gap else g) + (inside(S, g.buffer(.02)) if cut else list(S)); return s
    def hole(s, g): s.S = outside(s.S, g); return s
def full(g, w, c, a=0.): return solid(g, w, c, a, lap=.9)
def rod(p, r, w=.7, c=K, black=False, a=None):
    "A tube of even or changing half-width: (area, strokes)."
    b = body(p, np.broadcast_to(r, len(p))); d = p[-1] - p[0]; return b, full(b, 1., c, np.arctan2(d[1], d[0]) if a is None else a) if black else ring(b, w, c)
def normal(p): t = np.gradient(p, axis=0); t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]; return np.c_[-t[:, 1], t[:, 0]]
def curve(*pts, step=.5):
    "A smooth curve through points."
    from scipy.interpolate import CubicSpline
    q = A(pts, float); d = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T) ** .5)]; f = CubicSpline(d, q); return res(f(np.linspace(0, d[-1], 1500)), step)
def lock(p, r, w, c, n=33, least=None, warp=None, wob=0., seed=0):
    """Lines along p at fixed shares of the half-width r. warp(u) moves the shares (u in -1..1) so one side can be crowded. Lines are ranked by halving: when neighbours come closer than `least` the lower ranks stop."""
    least = least or 1.25 * w; N = normal(p); r = A(r); g = np.random.default_rng(seed); out = []; lev = 0
    while 2 ** lev + 1 < n: lev += 1
    m = 2 ** lev; u0 = np.linspace(-1, 1, m + 1); u = warp(u0) if warp else u0; u = -1 + 2 * (u - u[0]) / (u[-1] - u[0]); q = p[None] + (u[:, None] * r[None])[..., None] * N[None]
    for i in range(m + 1):
        k = 0 if i in (0, m) else lev - (len(bin(i & -i)) - 3)                     # rank: 0 edges, 1 middle, 2 quarters ...
        j = m // 2 ** k if k else m                                             # distance to the nearest line of the same or higher rank
        near = np.full(len(p), 1e9)
        for z in (i - j, i + j):
            if 0 <= z <= m and k: near = np.minimum(near, np.hypot(*(q[i] - q[z]).T))
        on = near > least * (1 + (.35 * g.random() if k else 0)); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
        for a, b in zip(e[::2], e[1::2]):
            if b - a > 8: out.append(line(q[i][a:b], w, c))
    return out
