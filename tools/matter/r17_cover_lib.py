"""Round 17, cover: small helpers on top of r17_lib. Everything is looked at and saved through r14_lib."""
from r17_lib import *
from scipy.interpolate import splprep, splev
from shapely import Polygon, LineString, Point, box as rect
from shapely.affinity import rotate, translate, scale
T = "r17-cover"
def curve(pts, n=1500, closed=False, s=0):
    "A smooth line through points (closed or open), even steps."
    p = A(pts, float)
    if closed: p = np.vstack([p, p[:1]])
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T) ** .6)]; t, _ = splprep(p.T, u=d / d[-1], per=closed, s=s, k=3); return res(np.c_[tuple(splev(np.linspace(0, 1, n * 2), t))], .4)
def blob(pts, s=0): return Polygon(curve(pts, closed=True, s=s)).buffer(0)
def prof(p, knots):
    "Half-widths along p from (place 0..1, mm) pairs, eased between them."
    from scipy.interpolate import PchipInterpolator
    k = A(knots, float); u = along(p); return np.maximum(PchipInterpolator(k[:, 0], k[:, 1])(u / u[-1]), .05)
def fat(g, W, w, c, angle=0.):
    "A full black area: the big pen where it fits, the small one for the edge and the points."
    core = g.buffer(-w * 1.1).buffer(-W / 2).buffer(W / 2); out = solid(core, W, c, angle) if not core.is_empty else []
    rest = g.difference(core.buffer(-W * .3)); out += ring(g, w, c) + ring(g.buffer(-w * .8), w, c)
    rest = rest.difference(g.boundary.buffer(w * 1.2)) if W > w else rest
    for q in shapely.get_parts(rest.buffer(0)):
        if q.geom_type == "Polygon" and q.area > .02:
            k = q.intersection(g.buffer(-w / 2))
            while not k.is_empty:
                for f in shapely.get_parts(k):
                    if f.geom_type != 'Polygon': continue
                    for r in (f.exterior, *f.interiors):
                        if r.length > .2: out.append(dict(p=shapely.get_coordinates(shapely.simplify(r, .01)), w=w, c=c))
                k = k.buffer(-w * .9)
    return out
def cutline(p, g, w, c, keep="out", gap=0.):
    "A line stopped at an area (out) or kept only inside it (in). gap: extra paper at the stop."
    l = LineString(p); r = l.difference(g.buffer(w / 2 + gap)) if keep == "out" else l.intersection(g.buffer(-w / 2 - gap)); return [line(shapely.get_coordinates(q), w, c) for q in shapely.get_parts(shapely.line_merge(r) if r.geom_type == "MultiLineString" else r) if q.geom_type == "LineString" and q.length > 1]
def go(name, S, size=L.A2, boxes=()): return show(name, S, T, size, boxes)
