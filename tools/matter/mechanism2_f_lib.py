"""mechanism2 (f): a plate is folded flat; a part moves through the stack and its room is taken out of every leaf at once;
the plate is opened. Rooms from mechanism_gen (inherited, imported), folding from mechanism2_f_carry (carried)."""
import math, sys
import numpy as np
from shapely.affinity import affine_transform
from shapely.geometry import LineString, Polygon, Point, box, MultiLineString
from shapely.ops import unary_union, linemerge
sys.path.insert(0, "tools/matter")
import ink
import mechanism_gen as G
from mechanism_gen import T, R, S as SC, ap, pt, polys, tongue, make_motion, pose, path_ts, sweep, split_corners, ruled, bar_of
from mechanism_o_lib import dash, CENTRE
from mechanism2_f_carry import folds, leaves, fold, pleat
TH = "mechanism2"; SIZE = (300, 218)


def back(g, leaf):
    P, M, t, up = leaf; return affine_transform(g, [M[0, 0], M[0, 1], M[1, 0], M[1, 1], t[0], t[1]])


def punch(St, g):
    """What a cut through the whole stack leaves on the open sheet."""
    out = [back(h, l) for l in St for h in [g.intersection(Polygon(l[0]))] if not h.is_empty]; return unary_union(out) if out else Polygon()


def creases(St, W, H):
    b = unary_union([back(Polygon(l[0]), l).exterior for l in St]).difference(box(0, 0, W, H).exterior.buffer(.05))
    b = linemerge(b) if b.geom_type == "MultiLineString" else b
    return [h for h in ([b] if b.geom_type == "LineString" else getattr(b, "geoms", [])) if h.geom_type == "LineString" and h.length > 1]


def depth(St, p): return sum(Polygon(l[0]).contains(Point(p)) for l in St)


def deep_place(r, St, least=2, tries=300):
    V = np.vstack([l[0] for l in St]); lo, hi = V.min(0), V.max(0); best = None
    for _ in range(tries):
        p = r.uniform(lo, hi); d = depth(St, p)
        if d >= least and (best is None or d > best[0] or r.random() < .1): best = (d, p)
    return best[1] if best else (lo + hi) / 2


def a_part(r, kind=None, motion=None, s=None, stops=0, L=None):
    kind = kind or str(r.choice(G.TONGUES)); motion = motion or str(r.choice(G.MOTIONS)); s = s or r.uniform(6, 11)
    tg, reach = tongue(r, kind, s); stages, pre = make_motion(r, motion, reach, s)
    p = dict(kind=kind, motion=motion, s=s, tongue=tg, reach=reach, hb=min(r.uniform(2.4, 5.5), s * .9), stages=stages, pre=pre, collar=False, cx=.5, stops=stops, L=L or r.uniform(30, 80))
    p["geom"] = unary_union([tg, bar_of(p, p["L"])]); return p


def room(part, F, clr=.7):
    ts = path_ts(part["stages"], part["stops"]); Ms = [F @ R(part["pre"]) @ pose(part["stages"], t) for t in ts]
    return sweep(part["geom"], Ms, not part["stops"]).buffer(clr, 8, join_style=2), Ms


class Job:
    """One plate. .St the stack, .blank what is left of the open plate, .parts [(geometry at rest in the stack, leaf it lies in)]."""
    def __init__(s, seed, W=210, H=140): s.r = np.random.default_rng([seed, 2]); s.W, s.H = W, H; s.blank = box(0, 0, W, H); s.St = leaves(W, H); s.parts = []; s.old = []; s.rooms = []
    def folded(s, pleats=1, halves=1, wide=(14, 40), lean=None, spread=0.):
        if s.St and len(s.St) > 1: s.old.append(s.St)
        lean = s.r.choice([0, np.pi / 2]) if lean is None else lean; s.St = folds(s.r, s.W, s.H, pleats, wide, halves, lean, spread); return s
    def cut(self, part=None, at=None, turn=None, least=2, rest=0, **k):
        s = self; part = part or a_part(s.r, **k); at = deep_place(s.r, s.St, least) if at is None else at; F = T(*at) @ R(s.r.uniform(0, 360) if turn is None else turn)
        rm, Ms = room(part, F); s.blank = s.blank.difference(punch(s.St, rm)); s.rooms.append(rm)
        top = [l for l in s.St if Polygon(l[0]).contains(Point(at))]; s.parts.append((ap(part["geom"], Ms[rest]), top[-1] if top else s.St[-1])); return s
    def trim(s, g): s.blank = s.blank.intersection(punch(s.St, g)); return s
    def hull(s): return unary_union([Polygon(l[0]) for l in s.St])


def view(g, near=1., tilt=0., size=SIZE, at=(.5, .5)):
    x0, y0, x1, y1 = g.bounds; k = min((size[0] - 24) / (x1 - x0), (size[1] - 24) / (y1 - y0)) * near
    return T(size[0] * at[0], size[1] * at[1]) @ R(tilt) @ SC(k) @ T(-(x0 + x1) / 2, -(y0 + y1) / 2)


def outline(r, g, V, hand=1., w=.4, size=SIZE, c=None):
    out = []; sh = box(0, 0, *size)
    for pg in polys(ap(g, V)):
        for ring in [pg.exterior, *pg.interiors]:
            for e in split_corners(np.asarray(ring.simplify(.03).coords)):
                e = ruled(r, e, hand) if hand else e; l = LineString(e).intersection(sh)
                for h in ([l] if l.geom_type == "LineString" else getattr(l, "geoms", [])):
                    if h.geom_type == "LineString" and h.length > .3: out.append({"p": np.asarray(h.coords), "w": w, **({"c": c} if c else {})})
    return out


def lines(ls, V, w=.18, pat=None, size=SIZE, over=0.):
    out = []; sh = box(0, 0, *size)
    for l in ls:
        l = ap(l, V)
        if over:
            p = np.asarray(l.coords); u = (p[-1] - p[-2]); u /= np.hypot(*u) + 1e-9; v = p[0] - p[1]; v /= np.hypot(*v) + 1e-9; l = LineString(np.r_[[p[0] + v * over], p, [p[-1] + u * over]])
        l = l.intersection(sh)
        for h in ([l] if l.geom_type == "LineString" else getattr(l, "geoms", [])):
            if h.geom_type != "LineString" or h.length < .5: continue
            for d in (dash(np.asarray(h.coords), pat=pat) if pat else [np.asarray(h.coords)]): out.append({"p": d, "w": w})
    return out


def flat(j, near=1., tilt=None, crease="chain", parts="none", hand=1., plate=True, at=(.5, .5)):
    """The open plate. crease: none|chain|full. parts: none|one|all (a part drawn where it lay, in the leaf it lay in)."""
    r = j.r; tilt = r.normal(0, 3) if tilt is None else tilt; V = view(box(0, 0, j.W, j.H), near, tilt, at=at); st = outline(r, j.blank, V, hand) if plate else []
    if crease != "none":
        cs = [h for c in creases(j.St, j.W, j.H) for h in [c.intersection(j.blank)] for h in ([h] if h.geom_type == "LineString" else getattr(h, "geoms", [])) if h.geom_type == "LineString" and h.length > 2] if plate else creases(j.St, j.W, j.H)
        st += lines(cs, V, .18, CENTRE if crease == "chain" else None, over=3. if crease == "chain" else 0)
    ps = j.parts[:1] if parts == "one" else j.parts if parts == "all" else []
    for g, leaf in ps: st += outline(r, back(g, leaf), V, hand, .4)
    return st, SIZE


def stacked(j, near=1., tilt=None, hidden=True, hand=1., parts="none"):
    """The folded stack from above: each leaf with the room through it; what lies under another leaf is dashed."""
    r = j.r; tilt = r.normal(0, 3) if tilt is None else tilt; rm = unary_union(j.rooms) if j.rooms else Polygon(); V = view(j.hull(), near * .8, tilt); st = []; n = len(j.St); sh = box(0, 0, *SIZE)
    for i, l in enumerate(j.St):
        g = Polygon(l[0]).intersection(back_inv(j.blank, l)); above = unary_union([Polygon(m[0]).intersection(back_inv(j.blank, m)) for m in j.St[i + 1:]]) if i < n - 1 else Polygon()
        for pg in polys(g):
            for ring in [pg.exterior, *pg.interiors]:
                for e in split_corners(np.asarray(ring.simplify(.03).coords)):
                    e = LineString(e); vis = e.difference(above.buffer(.05)); hid = e.intersection(above.buffer(-.05)) if hidden else None
                    st += lines([h for h in ([vis] if vis.geom_type == "LineString" else getattr(vis, "geoms", [])) if h.geom_type == "LineString" and h.length > .4], V, .4)
                    if hid is not None and not hid.is_empty: st += lines([h for h in ([hid] if hid.geom_type == "LineString" else getattr(hid, "geoms", [])) if h.geom_type == "LineString" and h.length > .8], V, .18, [1.6, 1.1])
    for g, leaf in (j.parts if parts != "none" else []): st += outline(r, g, V, hand)
    return st, SIZE


def back_inv(g, leaf):
    P, M, t, up = leaf; Mi = np.linalg.inv(M); ti = -Mi @ t; return affine_transform(g, [Mi[0, 0], Mi[0, 1], Mi[1, 0], Mi[1, 1], ti[0], ti[1]])


def save(name, st_size, seed, **params):
    st, size = st_size
    try: ink.save(TH, f"mechanism2_f_{name}", st, size=size, seed=seed, params=params); print("ok", name, len(st), flush=True)
    except FileExistsError: print("exists", name)
