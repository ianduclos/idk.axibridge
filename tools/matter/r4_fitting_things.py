"""fitting: a drawer of loose things. Sewn cloths and cut plates, seen once, then flattened to silhouette + the drawing inside it.
Writes work/things.pkl: list of {"kind","poly" (shapely, centred, mm),"in": [(path, width)]}. Natural size: about 90 mm long."""
import os; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
import pickle, sys, time
from pathlib import Path
import numpy as np, shapely
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely import affinity
W = Path(__file__).resolve().parents[2] / ".local/matter/out/r4-fitting/work"
def clean(g):
    g = g.buffer(.35).buffer(-.35)
    if g.geom_type != "Polygon": g = max(g.geoms, key=lambda q: q.area)
    return Polygon(g.exterior, [h for h in g.interiors if Polygon(h).area > 12]).simplify(.12)
def from_mask(m, px):
    from skimage.measure import find_contours
    z = np.pad(m.astype(float), 2); cs = [Polygon((c[:, ::-1] - 2) * px) for c in find_contours(z, .5) if len(c) > 8]
    cs.sort(key=lambda p: -p.area); g = cs[0].buffer(0)
    for c in cs[1:]:
        if g.contains(c): g = g.difference(c)
    return g
def pack(kind, g, strokes, L=90):
    x0, y0, x1, y1 = g.bounds; k = L / max(x1 - x0, y1 - y0); c = g.centroid
    f = lambda p: (np.asarray(p, float)[:, :2] - [c.x, c.y]) * k
    return dict(kind=kind, poly=clean(affinity.scale(affinity.translate(g, -c.x, -c.y), k, k, origin=(0, 0))), **{"in": [(f(s["p"]), s.get("w", .4)) for s in strokes]})
def cloths(n):
    import solids_sewn_gen as G
    out = []
    for i in range(n):
        r = np.random.default_rng(7000 + i); q = {k: v["default"] for k, v in G.PARAMS.items()}; q["width"] = 0; h = ["loose", "one", "floor", "round", "line", "loose", "slope"][i % 7]; t = time.time()
        try:
            c, p, R = (G.band if h in ("line", "slope") else G.around)(r, q, h); b = G.fitview(c, R, .84, G.S); H = G.Hits(b, G.S, .3)
            s = G.full(b, H) if h != "floor" else G.show(b, G.S, hits=H)
            if i % 4 == 1: s = s + G.cloth(b, H, r.uniform(0, 3), .034, inside=G.inner_seen(b, H) < .5)
            out.append(pack("cloth", from_mask(H.mask, .3), s)); print("cloth", i, h, round(time.time() - t, 1), flush=True)
        except Exception as e: print("cloth", i, repr(e), flush=True)
    return out
def plates(n):
    import solids_gen as G
    out = []
    for i in range(n):
        r = np.random.default_rng(8100 + i); t = time.time()
        try:
            p = G.settle(dict(make="plates" if i % 3 else "agree", count=1, rough=0.), G.draws(r, "plates")); z = G.thing(r, p, 150); s = G.mk(z, 150); q = G.fit(s, G.cam(r), (300, 218), .8); H = G.Hits(G.joined([q]), (300, 218), .3)
            out.append(pack("plate", from_mask(H.mask, .3), G.once(G.look([q], (300, 218), .4), (300, 218)))); print("plate", i, round(time.time() - t, 1), flush=True)
        except Exception as e: print("plate", i, repr(e), flush=True)
    return out
def blanks(n):
    """flat blanks: what the plates are before they are pushed, what the cloth is before it is sewn"""
    import solids_push as P, solids_sewn_gen as G
    out = []
    for i in range(n):
        r = np.random.default_rng(9200 + i)
        try:
            if i % 3 == 0: g = Polygon(G.cutting(r, r.uniform(1.2, 1.9), int(r.integers(4, 9)), r.uniform(.07, .16), (.4, 1.3), r.uniform(.06, .22), .25, .9)).buffer(0)
            else: g = [P.cut, P.tool, P.arch, P.soft][i % 4](r)
            if g.geom_type == "Polygon": out.append(pack("blank", g, []))
        except Exception as e: print("blank", i, repr(e))
    return out
if __name__ == "__main__":
    T = blanks(36); T += plates(16); T += cloths(28); W.mkdir(parents=True, exist_ok=True); pickle.dump(T, open(W / "things.pkl", "wb")); print(len(T))
