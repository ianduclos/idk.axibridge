"""Explain the mismatches between shapely's clip and the Rust clippers, per
source path, by cause:

* extra breaks at the subject's own self-crossings (GEOS nodes the line);
* breaks at a closed ring's start/end vertex (not merged through it);
* self-overlapping (retraced) subjects, whose duplicate ink GEOS dissolves;
* tiny pieces (< 0.01 mm) that one side keeps and the other doesn't;
* `filled` flag differences.

    .venv/bin/python native/spikes/pathops-occlusion/why_split.py <variant> <project> [...]
    variant: pathops | pathops_c64 | baseline
"""
from __future__ import annotations

import common  # noqa: F401

import math
import pickle
import sys

import shapely
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from axibridge.compose import clip_paths
from axibridge.model import Path, is_closed

import compare


def ends(pieces):
    return {pt for p in pieces for pt in (tuple(p.points[0]), tuple(p.points[-1]))}


def visits(src: list, pt) -> int:
    """How many separate places along the source polyline pass through pt."""
    P = Point(pt)
    hits = [k for k in range(len(src) - 1) if LineString([src[k], src[k + 1]]).distance(P) < 1e-7]
    v, last = 0, -10
    for k in hits:
        if k != last + 1:
            v += 1
        last = k
    if is_closed(src) and hits and hits[0] == 0 and hits[-1] == len(src) - 2 and v > 1:
        v -= 1                                   # wraps through the closing vertex
    return v


def plen(p):
    return sum(math.dist(a, b) for a, b in zip(p.points, p.points[1:]))


variant = sys.argv[1]
fn = dict((l, f) for l, f in compare.VARIANTS)[variant]
for name in sys.argv[2:]:
    calls = pickle.load(open(common.OUT / f"{name}.capture.pkl", "rb"))
    t = {"paths_mismatch": 0, "ref_extra_breaks": 0, "  at_self_crossing": 0, "  at_ring_start": 0,
         "  on_mask_boundary": 0, "  other": 0, "test_extra_breaks": 0, "self_overlapping_subjects": 0,
         "ref_tiny_pieces_not_in_test": 0, "test_tiny_pieces_not_in_ref": 0, "filled_diff_paths": 0}
    examples = []
    for call in calls:
        subject = [Path(points=pts, filled=f) for pts, f in call["paths"]]
        mask = shapely.from_wkb(call["mask_wkb"])
        sc, so = compare.pack_paths(subject)
        mc, mo, _ = compare.pack_mask(mask)
        out, srcs = compare.unpack(subject, fn(sc, so, mc, mo))
        test_g = compare.group(out, srcs, len(subject))
        for i, p in enumerate(subject):
            ref = clip_paths([p], mask)
            tst = test_g[i]
            rl, tl = sum(map(plen, ref)), sum(map(plen, tst))
            fd = sum(q.filled for q in ref) != sum(q.filled for q in tst)
            if len(ref) == len(tst) and abs(rl - tl) <= 1e-6 and not fd:
                continue
            t["paths_mismatch"] += 1
            if fd:
                t["filled_diff_paths"] += 1
            if len(p.points) >= 2:
                line = LineString(p.points)
                if line.length - unary_union(line).length > 1e-6:
                    t["self_overlapping_subjects"] += 1
            rb, tb = ends(ref), ends(tst)
            for pt in rb - tb:
                t["ref_extra_breaks"] += 1
                if is_closed(p.points) and pt == tuple(p.points[0]):
                    t["  at_ring_start"] += 1
                elif visits(p.points, pt) >= 2:
                    t["  at_self_crossing"] += 1
                elif mask.boundary.distance(Point(pt)) < 1e-7:
                    t["  on_mask_boundary"] += 1
                else:
                    t["  other"] += 1
            t["test_extra_breaks"] += len(tb - rb)
            rt = [q for q in ref if plen(q) < 1e-2]
            tt = [q for q in tst if plen(q) < 1e-2]
            t["ref_tiny_pieces_not_in_test"] += sum(
                1 for q in rt if not any(LineString(z.points).distance(Point(q.points[0])) < 1e-6 for z in tst))
            t["test_tiny_pieces_not_in_ref"] += sum(
                1 for q in tt if not any(LineString(z.points).distance(Point(q.points[0])) < 1e-6 for z in ref))
            if len(examples) < 12 and (abs(rl - tl) > 1e-6 or fd):
                examples.append({
                    "closed": is_closed(p.points), "filled": p.filled, "n_pts": len(p.points),
                    "ref": [(len(q.points), round(plen(q), 6), q.filled, is_closed(q.points)) for q in ref],
                    "test": [(len(q.points), round(plen(q), 6), q.filled, is_closed(q.points)) for q in tst],
                    "subject_len": round(plen(p), 6),
                    "self_overlap_mm": round(LineString(p.points).length - unary_union(LineString(p.points)).length, 6)
                    if len(p.points) >= 2 else 0.0,
                })
    print(f"{name} [{variant}]: {t}")
    for e in examples:
        print("   ", e)
