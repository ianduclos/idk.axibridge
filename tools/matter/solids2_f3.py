"""solids2 / f, third probes, on o3's tear (solids2_o_tear.py). The refusal enters the material.
d01: the tear is not drawn. A plumb line is drawn on the flat cloth down from every nail; where it meets a wound it goes round it.
d02: the plate that stopped is not drawn. Where a cloth edge would pass behind it, the pen runs round the plate instead of stopping.
usage: solids2_f3.py d01-2 d02-2 ..."""
import os, sys, time; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
from solids2_o_tear import *
from functools import reduce
from skimage.measure import find_contours
from shapely.ops import unary_union

class Rings:
    """the edge of a shape as closed rings of points; go(a, b): along the edge from near a to near b, the shorter way, or None"""
    def __init__(s, rings, step=.3):
        s.R = [resample(np.r_[q, q[:1]], step)[:-1] for q in rings if len(q) > 3]; s.id = np.concatenate([np.full(len(q), i) for i, q in enumerate(s.R)]); s.k = np.concatenate([np.arange(len(q)) for q in s.R]); s.T = cKDTree(np.vstack(s.R))
    def go(s, a, b, reach=1e9):
        (da, ia), (db, ib) = s.T.query(a), s.T.query(b)
        if max(da, db) > reach or s.id[ia] != s.id[ib]: return None
        q = s.R[s.id[ia]]; n = len(q); i, j = s.k[ia], s.k[ib]; f = (j - i) % n; return q[(i + np.arange(f + 1)) % n] if f <= n - f else q[(i - np.arange(n - f + 1)) % n]
def mask_rings(m, px):
    return [c[:, ::-1] * px for c in find_contours(np.pad(m.astype(float), 1), .5)]
def detour(p, hid, R, reach=4., keep_z=True):
    """polyline p (n,2+), hid: bool per point. The hidden stretches are replaced by a walk along R; where that cannot be had, the pen lifts."""
    out, cur = [], []
    for l, q in runs(p, hid, 1):
        if not l: cur += list(q[:, :2]); continue
        w = R.go(q[0, :2], q[-1, :2], reach)
        if w is None or not cur:
            if len(cur) > 1: out.append(np.array(cur))
            cur = [] if w is None else list(w)
        else: cur += list(w)
    if len(cur) > 1: out.append(np.array(cur))
    return out

def scene(r, layers=2, holes=2, size=(.7, 1.1), f=1.12):
    bs, so, k, at = passed(r, layers, holes, stay=True, size=size, t=(.12, .3), f=f); q = SP.place3(so[0], np.eye(3), k, [at[0], at[1], 0]); return bs, q
def cloth_edges(bs, H, o, eps=1.4):
    for b in bs:
        for p in b.open():
            p = round3(p, .7)
            for l, x in runs(p, np.minimum(med(behind(H, p, eps), 3), 1)):
                if l == 0 and len(x) > 6: o += st([x], .4)
        o += nails(b, [i for i in b.c.p if H.front(b.v[i][None], 3.)[0] == 0])
    return o
def d02(r, plate=0., **kw):   # the plate is not drawn; cloth edges that would pass behind it run round it
    bs, q = scene(r, **kw); Hc = Hits(SP.joined(bs), S, .3); Hp = Hits(q, S, .3); R = Rings(mask_rings(Hp.mask, .3)); o = []
    for b in bs:
        for p in b.open():
            p = round3(p, .7)
            if len(p) < 6: continue
            own = np.minimum(med(behind(Hc, p, 1.4), 3), 1)        # hidden by cloth: left out, as before
            for l, x in runs(p, own):
                if l or len(x) < 6: continue
                hid = med(Hp.front(x, 1.4) > 0, 3).astype(bool); o += st(detour(x, hid, R), .4)
        o += nails(b, [i for i in b.c.p if Hc.front(b.v[i][None], 3.)[0] == 0 and Hp.front(b.v[i][None], 3.)[0] == 0])
    if plate:
        H = Hits(SP.joined(bs + [q]), S, .3)
        for c in q.crz + q.silhouette([0, 0, 1]):
            c = resample(c, .4)
            for l, x in runs(c, np.minimum(med(W.behind(H, c, 1.4), 3), 1)):
                if l == 0 and len(x) > 6: o += st([x], plate)
    return o
def d03(r): return d02(r, layers=3, holes=3, size=(.8, 1.3), f=.95)     # c07's sheet
def d04(r): return d02(r, plate=.18)                                    # the plate drawn thin as well
def flat_shape(b):
    """what is left of the flat piece: polygon with holes, in the piece's own plane"""
    c = b.c; g = unary_union([Polygon(c.uv[t]).buffer(c.h * .02) for t in c.T0]); g = max(getattr(g, "geoms", [g]), key=lambda q: q.area); return g
def d01(r, draw_tear=False, plate=True, **kw):   # the tear is not drawn; plumb lines from the nails go round the wounds
    bs, q = scene(r, **kw); H = Hits(SP.joined(bs + ([q] if plate else [])), S, .3); o = []
    for b in bs:
        c = b.c; g = flat_shape(b); outer = np.array(g.exterior.coords)[:-1]; holes = [np.array(i.coords)[:-1] for i in g.interiors if Polygon(i).area > (4 * c.h) ** 2]
        if not hasattr(c, "uv0"): c.uv0 = None
        oc = OnCloth(b); oc.outline = g; inv = {int(w): i for i, w in enumerate(c.w)}; Rh = Rings(holes, c.h * .3) if holes else None; lines = []
        # the scissors' edge: the outer ring of the ORIGINAL piece that is still there (the outer ring of g minus what touches a loss)
        for p in b.open():
            p = round3(p, .7)
            if len(p) < 6: continue
            for l, x in runs(p, np.minimum(med(behind(H, p, 1.4), 3), 1)):
                if l == 0 and len(x) > 6 and (draw_tear or True): o += st([x], .4) if draw_tear else []
        y1 = c.uv[:, 1].max() + 1
        for k in c.p:
            if k not in inv: continue
            u = c.uv[inv[k]]; z = resample(np.array([u + [0, c.h * 1.5], [u[0], y1]]), c.h * .4); ins = shapely.contains_xy(g, z[:, 0], z[:, 1])
            if Rh is None: lines += [x for l, x in runs(z, ins) if l][:1]; continue
            inhole = ~ins & np.array([any(Polygon(h).contains(Point(*v)) for h in holes) for v in z]) if (~ins).any() else ~ins
            gone = ~ins & ~inhole; stop = np.argmax(gone) if gone.any() else len(z); z, inhole = z[:stop], inhole[:stop]
            if len(z) > 3: lines += detour(z, inhole, Rh, reach=c.h * 3)[:1]
        o += oc.seen(H, lines, .4)
        o += nails(b, [i for i in c.p if H.front(b.v[i][None], 3.)[0] == 0])
    if plate:
        for cz in q.crz + q.silhouette([0, 0, 1]):
            cz = resample(cz, .4)
            for l, x in runs(cz, np.minimum(med(W.behind(H, cz, 1.4), 3), 1)):
                if l == 0 and len(x) > 6: o += st([x], .4)
    return o
def d05(r): return d01(r, plate=False)
def d06(r): return d01(r, layers=3, holes=3, size=(.8, 1.3), f=.95)
if __name__ == "__main__":
    import traceback
    for nm in sys.argv[1:]:
        t = time.time(); fn, sd = nm.split("-")
        try: o = globals()[fn](np.random.default_rng(int(sd))); save("solids2", "f-" + nm, crop(o, S), S, int(sd), {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
