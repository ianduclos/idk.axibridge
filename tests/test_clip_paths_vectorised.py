"""``compose.clip_paths`` runs on whole shapely arrays (2026-11-19). Its
contract is that the output is IDENTICAL to the per-path loop it replaced:
same pieces, same order, same coordinates to the bit, same ``filled`` flags,
untouched paths handed back as the very same objects. ``_reference_clip``
below is that old loop, kept here (not in the package) as the oracle.
"""

import shapely
from shapely.geometry import LineString, Point as ShPoint, box

from axibridge.compose import _dedupe, clip_paths
from axibridge.model import Path, is_closed


def _reference_clip(shaped, mask):
    """The pre-vectorisation ``clip_paths``, verbatim."""
    if mask.is_empty:
        return list(shaped)
    shapely.prepare(mask)
    mnx, mny, mxx, mxy = mask.bounds
    out = []
    for p in shaped:
        xs = [q[0] for q in p.points]
        ys = [q[1] for q in p.points]
        if max(xs) < mnx or min(xs) > mxx or max(ys) < mny or min(ys) > mxy:
            out.append(p)
            continue
        if len(p.points) == 1:
            if not mask.covers(ShPoint(p.points[0])):
                out.append(p)
            continue
        line = LineString(p.points)
        if not mask.intersects(line):
            out.append(p)
            continue
        diff = line.difference(mask)
        if diff.is_empty:
            continue
        for g in getattr(diff, "geoms", [diff]):
            if g.geom_type != "LineString" or len(g.coords) < 2:
                continue
            pts = _dedupe([(float(x), float(y)) for x, y in g.coords])
            if len(pts) < 2:
                continue
            out.append(Path(points=pts, filled=p.filled and is_closed(pts)))
    return out


def _sig(out, subject):
    """Exact geometry plus which source object came back untouched."""
    src = {id(p): i for i, p in enumerate(subject)}
    return [(list(p.points), p.filled, src.get(id(p))) for p in out]


def _square(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


# A 40×40 mask square with a 10×10 hole in the middle.
MASK_WKB = box(30, 30, 70, 70).difference(box(45, 45, 55, 55)).wkb

SUBJECT = [
    # open zigzag crossing the mask (and its hole) several times -> many pieces
    Path(points=[(10, 40), (90, 42), (10, 50), (90, 52), (10, 60.5)]),
    # closed filled square well clear of the mask: survives whole, stays filled
    Path(points=_square(80, 80, 95, 95), filled=True),
    # closed filled square inside the bbox but in the hole: untouched, filled
    Path(points=_square(47, 47, 53, 53), filled=True),
    # closed filled square straddling the mask edge: cut, loses filled
    Path(points=_square(20, 20, 40, 40), filled=True),
    # open line entirely inside the mask band: hidden
    Path(points=[(32, 32), (42, 32), (42, 40)]),
    # closed square entirely hidden
    Path(points=_square(32, 60, 40, 68), filled=True),
    # dots: one hidden, one in the hole, one far away
    Path(points=[(35.0, 35.0)]),
    Path(points=[(50.0, 50.0)]),
    Path(points=[(5.0, 5.0)]),
    # inside the mask's bbox corner region but off its geometry? (the mask is
    # a square, so use the hole edge instead: a line along the hole interior)
    Path(points=[(46, 46), (54, 46), (54, 54)]),
    # near-duplicate vertices that ``_dedupe`` must collapse on a cut piece
    Path(points=[(10, 35), (20, 35), (20 + 5e-8, 35), (50, 35), (80, 35)]),
]


def test_matches_reference_piece_for_piece():
    new = clip_paths(SUBJECT, shapely.from_wkb(MASK_WKB))
    ref = _reference_clip(SUBJECT, shapely.from_wkb(MASK_WKB))
    assert _sig(new, SUBJECT) == _sig(ref, SUBJECT)
    for p in new:
        assert all(type(q) is tuple and type(q[0]) is float for q in p.points)


def test_the_case_exercises_what_it_claims():
    """Guard the fixture: if the geometry drifts, the equality above would
    still pass while no longer covering the cases it is meant to."""
    mask = shapely.from_wkb(MASK_WKB)
    per_src = [clip_paths([p], mask) for p in SUBJECT]   # clipping is per path
    untouched = {i for i, out in enumerate(per_src)
                 if len(out) == 1 and out[0] is SUBJECT[i]}
    assert untouched == {1, 2, 7, 8, 9}
    assert SUBJECT[1].filled and SUBJECT[2].filled       # ...and stay filled
    assert len(per_src[0]) >= 4                          # zigzag: many pieces
    assert per_src[3] and not any(p.filled for p in per_src[3])  # cut ring
    assert per_src[4] == per_src[5] == per_src[6] == []  # entirely hidden
    # the near-duplicate vertex is collapsed on the surviving left piece
    assert per_src[10] == [Path(points=[(10.0, 35.0), (20.0, 35.0), (30.0, 35.0)]),
                           Path(points=[(70.0, 35.0), (80.0, 35.0)])]


def test_empty_input_and_empty_mask():
    mask = shapely.from_wkb(MASK_WKB)
    assert clip_paths([], mask) == [] == _reference_clip([], mask)
    empty = shapely.Polygon()
    out = clip_paths(SUBJECT, empty)
    assert out == SUBJECT and all(a is b for a, b in zip(out, SUBJECT))


def test_many_paths_span_several_chunks():
    """More candidate lines than one vectorised chunk, interleaved with
    untouched paths, so chunk boundaries cannot reorder or drop pieces."""
    subject = []
    for k in range(700):
        y = 31 + (k % 38)
        if k % 3 == 0:
            subject.append(Path(points=[(5, y), (95, y + 0.25)]))           # cut
        elif k % 3 == 1:
            subject.append(Path(points=_square(80, 1, 90, 11), filled=True))  # clear
        else:
            subject.append(Path(points=[(0, y), (100, y), (100, y + 0.5), (0, y + 0.5), (0, y)],
                                filled=True))                                # cut ring
    mask = shapely.from_wkb(MASK_WKB)
    assert _sig(clip_paths(subject, mask), subject) == _sig(
        _reference_clip(subject, shapely.from_wkb(MASK_WKB)), subject)
