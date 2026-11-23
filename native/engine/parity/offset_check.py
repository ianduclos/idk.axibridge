"""rsoff: check the anchored offset route against the reference route.

    .venv/bin/python native/engine/parity/offset_check.py [--module offset_fill|offset_fill_v2] [--only SUBSTR]

For every realistic input (offset_inputs + stone) and the parity harness's own
inputs, at several settings, runs the Rust engine twice: `AXENGINE_OFFSET=geos`
(the reference route, bit-identical to Python) and the anchored route. Checks
the anchored output on its own terms and against the reference:

* passthrough: every input path that the module passes through comes out
  unchanged, `filled` and closure included; every ring is closed and open
  (`filled=False`);
* inside: no ring vertex lies outside the even-odd region (holes respected),
  beyond 1e-6 mm;
* crossings: pairs of rings that touch or cross, new against reference;
* distance: every ring vertex's distance to the nearest reference ring and the
  reverse (max and 99.9th percentile), so "moved by hairs" or "changed
  character" is a number. The tolerance asked for is a tenth of the pen
  width (0.04 mm at 0.4 mm).
"""
from __future__ import annotations

import common  # noqa: F401

import json
import os
import subprocess
import sys

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

import bench_offset
import cases

SETTINGS = {
    "offset_fill": [("defaults", {}), ("spacing 1", {"spacing": 1.0, "max_rings": 100}),
                    ("pen 0.4 x200", {"spacing": 0.4, "max_rings": 200}),
                    ("round", {"join_style": "round", "spacing": 0.5, "max_rings": 120}),
                    ("bevel", {"join_style": "bevel"}),
                    ("round_center .5", {"round_center": 0.5}), ("simplify 0", {"simplify": 0.0, "spacing": 1.0}),
                    ("no tails", {"medial_tail": False}), ("smooth 2", {"smooth": 2, "join_style": "round"})],
}
SETTINGS["offset_fill_v2"] = SETTINGS["offset_fill"][:-1] + [
    ("rings", {"spiral": False}), ("spiral pen 0.5", {"spacing": 0.5, "max_rings": 200}),
    ("tolerance .01 round", {"tolerance": 0.01, "join_style": "round"}),
    ("arc engine", {"engine": "arc"})]


def run(mid, params, paths, ctx, route):
    req = common.SCRATCH / f"req-chk-{os.getpid()}.bin"
    rep = common.SCRATCH / f"rep-chk-{os.getpid()}.bin"
    req.write_bytes(common.encode_request("effect", mid, params, ctx, paths=paths))
    env = dict(os.environ, AXENGINE_OFFSET=route)
    r = subprocess.run([str(common.BIN), "run", str(req), str(rep), "1"], capture_output=True, text=True, env=env)
    if r.returncode:
        return None, r.stderr.strip()[-200:]
    return [(np.asarray(q[0]).reshape(-1, 2), bool(q[1])) for q in common.decode_doc(rep.read_bytes())[0][0][3]], \
        json.loads(r.stdout)["min_s"]


def region(paths):
    from functools import reduce
    sh = []
    for pts, f in paths:
        if f and len(pts) >= 4 and tuple(pts[0]) == tuple(pts[-1]):
            g = Polygon(pts)
            sh.append(g if g.is_valid else g.buffer(0))
    sh = [g for g in sh if not g.is_empty]
    return unary_union([reduce(lambda a, b: a.symmetric_difference(b), sh)]) if sh else None


def split(out, paths):
    """(passthrough paths, ring arrays) — rings are the outputs not equal to an input."""
    keys = {(f, np.asarray(p, dtype=float).tobytes()) for p, f in paths}
    pas, rings = [], []
    for pts, f in out:
        (pas if (f, pts.tobytes()) in keys else rings).append((pts, f))
    return pas, [p for p, _ in rings], [f for _, f in rings]


def crossings(rings):
    lines = [LineString(r) for r in rings if len(r) >= 2]
    if len(lines) < 2:
        return 0
    tree = shapely.STRtree(lines)
    a, b = tree.query(lines, predicate="intersects")
    return int(np.sum(a < b))


def dist(src, dst):
    """distances from src ring vertices to the nearest dst ring."""
    if not src or not dst:
        return np.array([np.inf]) if (src and not dst) else np.array([0.0])
    lines = [LineString(r) for r in dst if len(r) >= 2]
    tree = shapely.STRtree(lines)
    pts = shapely.points(np.concatenate(src))
    _, d = tree.query_nearest(pts, return_distance=True, all_matches=False)
    return d


def main(argv):
    mods = [argv[argv.index("--module") + 1]] if "--module" in argv else list(SETTINGS)
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    common.load_modules()
    ins = bench_offset.all_inputs()
    ins += [(f"parity: {c['label']}", c["paths"], c["ctx"]) for c in cases.effect_inputs("offset_fill_v2", real=False)
            if c["label"] != "synthetic ~3k + edges"]
    ins.append(("parity: synthetic 3k", cases.synthetic(3_000, seed=1), cases.CTX_SYN))
    bad = 0
    print(f"{'module':14s} {'input':32s} {'setting':18s} {'rings':>11s} {'ms geos/new':>14s} {'out':>4s} "
          f"{'cross':>7s} {'new->ref max/p99.9':>19s} {'ref->new max/p99.9':>19s}")
    rows = []
    for mid in mods:
        for lab, paths, ctx in ins:
            if only and only not in lab:
                continue
            reg = region(paths)
            for slab, params in SETTINGS[mid]:
                old, t_old = run(mid, params, paths, ctx, "geos")
                new, t_new = run(mid, params, paths, ctx, "anchored")
                if old is None or new is None:
                    print(f"{mid:14s} {lab[:32]:32s} {slab:18s} RAISE geos={t_old if old is None else 'ok'} "
                          f"new={t_new if new is None else 'ok'}")
                    bad += (old is None) != (new is None)
                    continue
                pas_o, ro, _ = split(old, paths)
                pas_n, rn, fl = split(new, paths)
                closed = all(len(r) >= 4 and tuple(r[0]) == tuple(r[-1]) for r in rn)
                spiral = mid == "offset_fill_v2" and params.get("spiral", True)
                ok_pass = len(pas_o) == len(pas_n) and not any(fl) and (closed or spiral)
                outside = 0.0
                if reg is not None and rn:
                    d = shapely.distance(shapely.points(np.concatenate(rn)), reg)
                    outside = float(d.max())
                c_o, c_n = crossings(ro), crossings(rn)
                d1, d2 = dist(rn, ro), dist(ro, rn)
                row = dict(module=mid, input=lab, setting=slab, rings_ref=len(ro), rings_new=len(rn),
                           ms_ref=t_old * 1e3, ms_new=t_new * 1e3, passthrough_ok=ok_pass, outside=outside,
                           cross_ref=c_o, cross_new=c_n, new_ref_max=float(d1.max()),
                           new_ref_p999=float(np.quantile(d1, 0.999)), ref_new_max=float(d2.max()),
                           ref_new_p999=float(np.quantile(d2, 0.999)))
                rows.append(row)
                flag = "" if ok_pass and outside <= 1e-6 else "  <-- CHECK"
                bad += bool(flag)
                print(f"{mid:14s} {lab[:32]:32s} {slab:18s} {len(ro):5d}/{len(rn):<5d} {t_old*1e3:6.1f}/{t_new*1e3:<7.1f}"
                      f" {outside:4.0e} {c_o:3d}/{c_n:<3d} {d1.max():8.3f}/{np.quantile(d1, .999):<8.3f}"
                      f"  {d2.max():8.3f}/{np.quantile(d2, .999):<8.3f}{flag}", flush=True)
    out = common.SCRATCH / "offset_check.json"
    out.write_text(json.dumps(rows, indent=1))
    print(f"{len(rows)} cases, {bad} flagged; rows in {out}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
