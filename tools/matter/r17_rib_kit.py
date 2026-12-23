"""Round 17, rib: small helpers shared by the r17_rib_* sheets. Strokes are r14_lib strokes; everything is mm on A2."""
from r17_lib import *
from scipy.interpolate import make_interp_spline
T = "r17-rib"; INK = "#100F0F"
def spline(pts, step=.4, key=None):
    "A smooth open curve through my own points. Extra columns ride along (a width, say)."
    P = A(pts, float); d = np.r_[0, np.cumsum(np.hypot(*np.diff(P[:, :2], axis=0).T) ** .5)]; f = make_interp_spline(d, P, 3); t = np.linspace(0, d[-1], 4000); q = f(t); s = along(q[:, :2]); u = np.arange(0, s[-1], step); return np.c_[tuple(np.interp(u, s, q[:, k]) for k in range(q.shape[1]))]
def limb(pts):
    "Points (x, y, half-width) -> centre line, widths, area."
    q = spline(pts); r = np.maximum(q[:, 2], .15); return q[:, :2], r, body(q[:, :2], r)
def spans(g, axis, at, lo=0, hi=600):
    "Intervals where a line x=at (axis 0) or y=at (axis 1) is inside the area g."
    l = shapely.LineString([(at, lo), (at, hi)] if axis == 0 else [(lo, at), (hi, at)]); q = shapely.intersection(g, l); k = 1 - axis
    return sorted((min(c[:, k]), max(c[:, k])) for c in (shapely.get_coordinates(p) for p in shapely.get_parts(q)) if len(c) > 1)
def seg(axis, at, a, b, w, c): return dict(p=A([(at, a), (at, b)] if axis == 0 else [(a, at), (b, at)], float), w=w, c=c)
