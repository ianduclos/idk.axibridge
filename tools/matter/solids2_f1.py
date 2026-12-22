"""solids2 / f, first probes: the sewn cloth is not outlined. A ruled line far too large is laid on the flat piece before it is sewn
and hung; where the line leaves the piece, the pen runs along the cut edge instead. Only that is drawn, after hanging.
usage: solids2_f1.py a01 a02 ... [seed]"""
import os, sys, time; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
import solids_sewn_gen as G
from solids_sewn_gen import *
from solids2_carry import serve, serve_shape, cut
from matplotlib.tri import Triangulation
Q0 = {k: v["default"] for k, v in G.PARAMS.items()}; Q0["width"] = 0

def hung(seed, hold, fill=.86, **kw):
    """one inherited piece, settled and put on the sheet: body, hits, nails"""
    r = np.random.default_rng(seed); q = {**Q0, **kw}
    c, p, R = (G.band if hold in ("line", "slope") else G.around)(r, q, hold); b = fitview(c, R, fill, S); return b, Hits(b, S, .3), p, r

def zigzag(r, legs, leg, turn=(20, 160)):
    h = np.radians(r.uniform(0, 360) + np.r_[0, np.cumsum(r.choice([-1, 1], legs - 1) * r.uniform(*turn, legs - 1))])
    return np.r_[[[0, 0]], np.cumsum(r.uniform(*leg, legs)[:, None] * np.c_[np.cos(h), np.sin(h)], 0)]

class OnCloth:
    """carries lines drawn on the flat piece onto the hung body"""
    def __init__(s, b):
        s.b = b; s.f = Flat(b); c = b.c; s.uv = c.uv; s.T = c.T0; s.find = Triangulation(s.uv[:, 0], s.uv[:, 1], s.T).get_trifinder()
        s.outline = Polygon(c.uv[c.edge[0]]).buffer(0)
    def lift(s, p):
        """uv polyline -> list of 3D polylines on the body (split where a point falls off the mesh)"""
        p = resample(p, s.b.c.h * .5); t = s.find(p[:, 0], p[:, 1]); ok = t >= 0; o = []
        A, B, C = (s.uv[s.T[t, k]] for k in range(3)); d = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (C[:, 0] - A[:, 0]) * (B[:, 1] - A[:, 1]) + 1e-18
        u = ((p[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (C[:, 0] - A[:, 0]) * (p[:, 1] - A[:, 1])) / d; v = ((B[:, 0] - A[:, 0]) * (p[:, 1] - A[:, 1]) - (p[:, 0] - A[:, 0]) * (B[:, 1] - A[:, 1])) / d
        X = s.f.v[s.T[t, 0]] * (1 - u - v)[:, None] + s.f.v[s.T[t, 1]] * u[:, None] + s.f.v[s.T[t, 2]] * v[:, None]
        return [q for l, q in runs(X, ok) if l]
    def seen(s, H, ps, w=.35, eps=1.2, hidden=0.):
        o = []
        for p in ps:
            for X in s.lift(p):
                X = resample(X, .4)
                if len(X) < 4: continue
                for l, q in runs(X, np.minimum(med(H.front(X, eps), 2), 1)):
                    if len(q) < 4: continue
                    if l == 0: o += st([q], w)
                    elif hidden: o += st([q], hidden)
        return o

def deed_on(oc, r, legs=9, reach=1.6, hearings=1, adj=.03, joint=None, door=None, patience=None, lift_at=99, z=None):
    """the carried rule on the flat piece: services, pressed against the cut edge"""
    g = oc.outline; x0, y0, x1, y1 = g.bounds; ext = max(x1 - x0, y1 - y0)
    for _ in range(200 if z is None else 0):
        z = zigzag(r, legs, (.12 * ext, .75 * ext))
        if (np.ptp(z, axis=0) >= reach * np.array([x1 - x0, y1 - y0])).all(): break
    d = np.array(g.representative_point().coords[0]) if door is None else np.asarray(door); j = int(r.integers(len(z))) if joint is None else joint; a = r.uniform(0, 2 * np.pi); av = adj * np.array([np.cos(a), np.sin(a)])
    sv = [z - z[j] + d + k * av for k in range(hearings)]
    return serve_shape(g, sv, patience, lift_at=lift_at, inset=oc.b.c.h * .3)[0]

def a01(seed):   # line of nails; one hearing; nothing else drawn
    b, H, p, r = hung(seed, "line"); oc = OnCloth(b); return oc.seen(H, deed_on(oc, r)) + nails(b, p)
def a02(seed):   # the same, four hearings
    b, H, p, r = hung(seed, "line"); oc = OnCloth(b); return oc.seen(H, deed_on(oc, r, hearings=4)) + nails(b, p)
def a03(seed):   # hung from one nail, three hearings, never lifts: the edge is followed at every exit
    b, H, p, r = hung(seed, "one"); oc = OnCloth(b); return oc.seen(H, deed_on(oc, r, hearings=3, lift_at=99)) + nails(b, p)
def a04(seed):   # pulled from all sides; long Deed of many legs, never lifts
    b, H, p, r = hung(seed, "round"); oc = OnCloth(b); return oc.seen(H, deed_on(oc, r, legs=12, lift_at=99)) + nails(b, p)
def a05(seed):   # on a floor; the hidden part of the line drawn thin
    b, H, p, r = hung(seed, "floor"); oc = OnCloth(b); return oc.seen(H, deed_on(oc, r, legs=9, hearings=2, lift_at=99), hidden=.15)
def a06(seed):   # patience 3: once the piece has refused three times its whole cut edge is drawn
    b, H, p, r = hung(seed, "slope"); oc = OnCloth(b); return oc.seen(H, deed_on(oc, r, hearings=3, patience=3)) + nails(b, p)
def a07(seed):   # the flat piece itself, not hung: what was drawn on it (bare)
    b, H, p, r = hung(seed, "line"); oc = OnCloth(b); ps = deed_on(oc, r, hearings=3); x0, y0, x1, y1 = oc.outline.bounds; k = .9 * min(300 / (x1 - x0), 218 / (y1 - y0)); c = np.array([(x0 + x1) / 2, (y0 + y1) / 2]); return st([(q - c) * k + [150, 109] for q in ps], .35)
def a08(seed):   # the carried rule untouched: rectangles on the flat piece (one per leg-sized patch), same Deed on each, then hung
    b, H, p, r = hung(seed, "line"); oc = OnCloth(b); g = oc.outline; x0, y0, x1, y1 = g.bounds; n = 5; xs = np.linspace(x0, x1, n + 1); ps = []; z = zigzag(r, 7, (.2, 1.6)); j = int(r.integers(7)); u, v = r.uniform(.2, .8, 2)
    for i in range(n):
        m = .12 * (xs[1] - xs[0]); box = (xs[i] + m * r.uniform(.3, 1.5), y0 + (y1 - y0) * r.uniform(.05, .3), xs[i + 1] - m * r.uniform(.3, 1.5), y1 - (y1 - y0) * r.uniform(.05, .4)); d = np.array([box[0] + u * (box[2] - box[0]), box[1] + v * (box[3] - box[1])])
        ps += serve(box, [z - z[j] + d, z - z[j] + d + [.03, .02]], None)[0]
    return oc.seen(H, ps) + nails(b, p)
def a09(seed):   # sixty hearings on the flat piece, then hung from one nail
    b, H, p, r = hung(seed, "one"); oc = OnCloth(b); return oc.seen(H, deed_on(oc, r, legs=4, hearings=60, adj=.012, lift_at=99), w=.25) + nails(b, p)
def a10(seed):   # refused by the hung thing, not the flat one: a ruled Deed on the wall, drawn only OFF the cloth; where it would go behind, it runs round the outline
    from skimage.measure import find_contours
    b, H, p, r = hung(seed, "slope", fill=.7); m = gaussian_filter(H.mask.astype(float), 3); cs = sorted(find_contours(m, .5), key=len)[-1][:, ::-1] * H.px; g = Polygon(cs).buffer(0); g = max(getattr(g, "geoms", [g]), key=lambda q: q.area)
    wall = shapely.box(6, 6, 294, 212).difference(g); z = zigzag(r, 9, (40, 220)); z = z - z.mean(0) + [150, 109]; ps = []
    for k in range(3): ps += serve_out(g, z + k * np.array([2.5, 1.5]))
    return st(ps, .35) + nails(b, p)
def serve_out(g, z):
    """pieces of z outside g; while inside, the pen stands on g's edge"""
    from shapely import contains_xy
    q = resample(z, .4); ins = contains_xy(g, q[:, 0], q[:, 1]); e = g.exterior; o = [np.array(e.interpolate(e.project(Point(*v))).coords[0]) if i else v for v, i in zip(q, ins)]; return [crop_box(np.array(o))]
def crop_box(p): return p
def a11(seed):   # only the nails and the crossings: no outline, no Deed (how little says "cloth")
    b, H, p, r = hung(seed, "line"); return crossing(b, H, []) + nails(b, p)
def a12(seed):   # two Deeds, one on each face: one seen only where the outside shows, the other only where the lining shows
    b, H, p, r = hung(seed, "one"); oc = OnCloth(b); A = deed_on(oc, r, hearings=2, lift_at=99); B = deed_on(oc, r, legs=5, hearings=6, adj=.02, lift_at=99); o = []
    for ps, inside, w in ((A, False, .4), (B, True, .22)):
        for s in oc.seen(H, ps, w):
            q = s["p"]; t = H.at(H.G[..., 0], q, -1); side = np.where(t >= 0, b.fn[np.maximum(t, 0), 2] < 0, False)
            o += [{**s, "p": x} for l, x in runs(q, side == inside) if l and len(x) > 2]
    return o + nails(b, p)
def a13(seed):   # every nail is a door: the same Deed is served from each nail, on the flat piece, then hung
    b, H, p, r = hung(seed, "line", fill=.8); oc = OnCloth(b); g = oc.outline; x0, y0, x1, y1 = g.bounds; z = zigzag(r, 8, (.15 * (x1 - x0), .6 * (x1 - x0))); ps = []
    inv = {int(w): i for i, w in enumerate(b.c.w)}
    for k in p: ps += deed_on(oc, r, door=b.c.uv[inv[k]], joint=3, z=z)
    return oc.seen(H, ps) + nails(b, p)
def a14(seed):   # a13 with what is hidden drawn thin
    b, H, p, r = hung(seed, "slope", fill=.8); oc = OnCloth(b); g = oc.outline; x0, y0, x1, y1 = g.bounds; z = zigzag(r, 8, (.15 * (x1 - x0), .6 * (x1 - x0))); ps = []
    inv = {int(w): i for i, w in enumerate(b.c.w)}
    for k in p: ps += deed_on(oc, r, door=b.c.uv[inv[k]], joint=3, z=z)
    return oc.seen(H, ps, hidden=.15) + nails(b, p)
if __name__ == "__main__":
    names = [a for a in sys.argv[1:] if not a.isdigit()]; seeds = [int(a) for a in sys.argv[1:] if a.isdigit()] or [1]
    for n in names:
        for sd in seeds:
            t = time.time(); o = globals()[n](sd); save("solids2", f"f-{n}-{sd}", crop(o, S), S, sd, {"probe": n}); print(n, sd, len(o), round(time.time() - t, 1), flush=True)
