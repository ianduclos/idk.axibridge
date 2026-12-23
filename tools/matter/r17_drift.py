"""Round 17: the shapes Ian pointed at, the first gesture studies `hybrid_hands-drift` (smooth) and `-chainctx` (chain): one line whose hand
moves matisse > shikasta > lichtenberg. Everything here is made FROM that line; nothing is smoothed, nothing is invented beside it.

    p = drift(7000, "smooth", box=(x, y, w, h))      the line itself, mm. joins "smooth" (taut arcs into a knot) or "chain" (corners, straight runs)
    faces(p)                                          the areas it closes by crossing itself, largest first
    hull(p)                                           its outer silhouette          odd(p)  inside/outside by crossings (figure-ground flips)
    weight(7000, "chain", box, mass=9.)               the same line danced: an area, thin and heavy by timing (kit demo 2)
    part(p, a, b)                                     the stretch between shares a and b of its length; the ends and the knot are different worlds
hands: any list of library hands; the default is the one Ian means."""
import functools, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "gesture")]
import numpy as np, shapely
from shapely.ops import unary_union
from between import res
HANDS = ("matisse", "shikasta", "lichtenberg")
def _recipe(seed, joins, hands, length, blend, mods=()): return dict(kit=1, frame=[267., 180.], seed=seed, margin=None, arranger=dict(id="single"), parts=[dict(voice=dict(id="drift", hands=list(hands), blend=blend, plateau=.12, length=length, joins=joins), modulators=list(mods))])
@functools.lru_cache(64)
def _raw(seed, joins, hands, length, blend):
    from gesture import kit
    return np.vstack([np.asarray(m.points, float) for m in kit.run(_recipe(seed, joins, hands, length, blend)).marks[:1]])
def _into(q, ref, box, turn=0., flip=False):
    c, s = np.cos(turn), np.sin(turn); R = np.array([[c, s], [-s, c]]); f = np.array([-1., 1.]) if flip else np.ones(2); a = (ref * f) @ R; lo, hi = a.min(0), a.max(0); k = min(box[2] / (hi[0] - lo[0]), box[3] / (hi[1] - lo[1])); return ((q * f) @ R - (lo + hi) / 2) * k + [box[0] + box[2] / 2, box[1] + box[3] / 2]
def drift(seed, joins="smooth", box=(20, 20, 554, 380), turn=0., flip=False, hands=HANDS, length=6., blend="mixture"): p = _raw(seed, joins, tuple(hands), length, blend); return res(_into(p, p, box, turn, flip), .4)
def faces(p, least=30.): return sorted([f for f in shapely.get_parts(shapely.polygonize([unary_union(shapely.LineString(p))])) if f.area > least], key=lambda f: -f.area)
def hull(p, close=0.): u = unary_union(faces(p, 0)); u = u.buffer(close).buffer(-close) if close else u; return shapely.Polygon(max(shapely.get_parts(u), key=lambda g: g.area).exterior)
def odd(p):
    f = faces(p, 0); q = np.vstack([p, p[:1]]); c = np.array([g.representative_point().coords[0] for g in f]); v = q[None] - c[:, None]; a = np.unwrap(np.arctan2(v[..., 1], v[..., 0]), axis=1); n = np.round((a[:, -1] - a[:, 0]) / 2 / np.pi).astype(int); return unary_union([g for g, k in zip(f, n) if k % 2])
def part(p, a, b): return p[int(a * (len(p) - 1)):int(b * (len(p) - 1)) + 1]
def weight(seed, joins="chain", box=(20, 20, 554, 380), turn=0., flip=False, mass=9., tempo="staccato", hands=HANDS, length=6., blend="mixture"):
    from gesture import kit, regime as rg; from gesture.kit.renderers_base import regime_stroke
    s = kit.run(_recipe(seed, joins, tuple(hands), length, blend, [dict(id="timing", tempo=tempo, amount=1., wrist_nib=True, mass_width=mass, pen=.4, jitter_gain=1., q_mass=6.)])); G = []
    rg.render(regime_stroke(s.marks[0]), .4, nib_renderer=lambda strokes, pen, paths, parts: (G.append(parts["G"]), paths)[1]); ref = np.asarray(s.marks[0].points, float); return shapely.transform(G[0], lambda q: _into(q, ref, box, turn, flip)).buffer(0)
