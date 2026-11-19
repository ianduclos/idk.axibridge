"""Q2: same captured occlusion inputs through shapely (the real
``compose.clip_paths``), vectorised shapely, Rust+pathops and a plain Rust
baseline. Wall time (median of RUNS, single-threaded) and equality.

Needs out/<project>.capture.pkl (from profile_resolve.py) and occlspike.so
(see README in the report / build.sh).

    .venv/bin/python native/spikes/pathops-occlusion/compare.py [names…]
"""
from __future__ import annotations

import common  # noqa: F401

import json
import math
import pickle
import statistics
import sys
import time

import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString

from axibridge.compose import clip_paths, _dedupe
from axibridge.model import Path, is_closed

import occlspike  # the cargo-built .so in this directory

RUNS = 5
VARIANTS = (
    ("pathops", lambda *a: occlspike.clip_pathops(*a)),            # one crossings_on per path (<=10k segs)
    ("pathops_c64", lambda *a: occlspike.clip_pathops(*a, 64)),    # 64-segment chunks (glue "index")
    ("baseline", lambda *a: occlspike.clip_baseline(*a)),          # hand-written grid clipper
)
LABELS = [v[0] for v in VARIANTS]
TOLS = (1e-6, 1e-3, 1e-2)   # mm


# --- marshaling ----------------------------------------------------------------

def pack_paths(paths: list[Path]) -> tuple[bytes, bytes]:
    lens = np.fromiter((len(p.points) for p in paths), dtype=np.uint64, count=len(paths))
    offs = np.zeros(len(paths) + 1, dtype=np.uint64)
    np.cumsum(lens, out=offs[1:])
    flat = np.fromiter((c for p in paths for q in p.points for c in q), dtype=np.float64,
                       count=int(offs[-1]) * 2)
    return flat.tobytes(), offs.tobytes()


def pack_mask(mask) -> tuple[bytes, bytes, dict]:
    rings, holes, polys, other = [], 0, 0, 0
    for g in shapely.get_parts(mask):
        if g.geom_type != "Polygon":
            other += 1
            continue
        polys += 1
        rings.append(np.asarray(g.exterior.coords, dtype=np.float64))
        for r in g.interiors:
            holes += 1
            rings.append(np.asarray(r.coords, dtype=np.float64))
    lens = np.array([len(r) for r in rings], dtype=np.uint64)
    offs = np.zeros(len(rings) + 1, dtype=np.uint64)
    np.cumsum(lens, out=offs[1:])
    flat = np.concatenate(rings).ravel() if rings else np.zeros(0)
    return flat.astype(np.float64).tobytes(), offs.tobytes(), {
        "polygons": polys, "holes": holes, "non_polygon_parts": other, "mask_vertices": int(offs[-1])}


def unpack(subject: list[Path], res) -> tuple[list[Path], list[int]]:
    coords, offs, src, untouched = res[:4]
    c = np.frombuffer(coords, dtype=np.float64).reshape(-1, 2)
    o = np.frombuffer(offs, dtype=np.uint64)
    s = np.frombuffer(src, dtype=np.uint64)
    u = np.frombuffer(untouched, dtype=np.uint8)
    out: list[Path] = []
    for k in range(len(s)):
        p = subject[int(s[k])]
        if u[k]:
            out.append(p)                       # untouched -> the same object, as clip_paths does
            continue
        pts = [(float(x), float(y)) for x, y in c[int(o[k]):int(o[k + 1])]]
        out.append(Path(points=pts, filled=p.filled and is_closed(pts)))
    return out, [int(v) for v in s]


# --- vectorised shapely (no Rust; what a Python-only rewrite could do) ----------

def clip_vectorised(subject: list[Path], mask) -> tuple[list[Path], list[int]]:
    shapely.prepare(mask)
    n = len(subject)
    lens = np.fromiter((len(p.points) for p in subject), dtype=np.int64, count=n)
    flat = np.fromiter((c for p in subject for q in p.points for c in q), dtype=np.float64,
                       count=int(lens.sum()) * 2).reshape(-1, 2)
    idx = np.repeat(np.arange(n), lens)
    multi = lens >= 2
    keep_idx = np.flatnonzero(multi)
    sel = multi[idx]
    lines = np.empty(n, dtype=object)
    rank = np.cumsum(multi) - 1          # contiguous ids over the >=2-point paths
    if len(keep_idx):
        lines[keep_idx] = shapely.linestrings(flat[sel], indices=rank[idx[sel]])
    out: list[Path] = []
    srcs: list[int] = []
    hits = np.zeros(n, dtype=bool)
    hits[keep_idx] = shapely.intersects(mask, lines[keep_idx])
    diffs = np.empty(n, dtype=object)
    hi = np.flatnonzero(hits)
    diffs[hi] = shapely.difference(lines[hi], mask)
    for i, p in enumerate(subject):
        if lens[i] == 1:
            if not mask.covers(shapely.Point(p.points[0])):
                out.append(p); srcs.append(i)
            continue
        if not hits[i]:
            out.append(p); srcs.append(i)
            continue
        d = diffs[i]
        if d.is_empty:
            continue
        for g in shapely.get_parts(d):
            if g.geom_type != "LineString":
                continue
            pts = _dedupe([(float(x), float(y)) for x, y in shapely.get_coordinates(g)])
            if len(pts) < 2:
                continue
            out.append(Path(points=pts, filled=p.filled and is_closed(pts))); srcs.append(i)
    return out, srcs


# --- equality --------------------------------------------------------------------

def plen(pts) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def ref_by_source(subject: list[Path], mask) -> list[list[Path]]:
    """The real clip_paths, one source path at a time, to attribute pieces."""
    return [clip_paths([p], mask) for p in subject]


def group(out: list[Path], srcs: list[int], n: int) -> list[list[Path]]:
    g: list[list[Path]] = [[] for _ in range(n)]
    for p, s in zip(out, srcs):
        g[s].append(p)
    return g


def compare(subject, mask, ref_g, test_g, label) -> dict:
    """Per source path: piece count, drawn length, filled flags, and for paths
    whose length differs a Hausdorff distance + unmatched length at TOLS."""
    m = {"paths": len(subject), "ref_pieces": 0, "test_pieces": 0, "ref_len": 0.0, "test_len": 0.0,
         "paths_count_diff": 0, "paths_len_diff_gt_1e-6": 0, "paths_len_diff_gt_1e-3": 0,
         "filled_diff": 0, "max_hausdorff": 0.0, "unmatched_len": {str(t): 0.0 for t in TOLS},
         "classes": {}}
    for i, (r, t) in enumerate(zip(ref_g, test_g)):
        rl = sum(plen(p.points) for p in r)
        tl = sum(plen(p.points) for p in t)
        m["ref_pieces"] += len(r); m["test_pieces"] += len(t)
        m["ref_len"] += rl; m["test_len"] += tl
        if sum(p.filled for p in r) != sum(p.filled for p in t):
            m["filled_diff"] += 1
            cls = "filled flag"
            m["classes"][cls] = m["classes"].get(cls, 0) + 1
        if len(r) != len(t):
            m["paths_count_diff"] += 1
        d = abs(rl - tl)
        if d > 1e-6:
            m["paths_len_diff_gt_1e-6"] += 1
        if d > 1e-3:
            m["paths_len_diff_gt_1e-3"] += 1
        if len(r) != len(t) or d > 1e-6:
            src = subject[i]
            closed = is_closed(src.points)
            if d <= 1e-6:
                cls = "split/merge only (same ink)" + (" closed" if closed else " open")
            elif tl < rl:
                cls = "test drops ink" + (" closed" if closed else " open")
            else:
                cls = "test keeps extra ink" + (" closed" if closed else " open")
            m["classes"][cls] = m["classes"].get(cls, 0) + 1
            gr = MultiLineString([p.points for p in r if len(p.points) >= 2]) if r else None
            gt = MultiLineString([p.points for p in t if len(p.points) >= 2]) if t else None
            if gr is not None and gt is not None and not gr.is_empty and not gt.is_empty:
                m["max_hausdorff"] = max(m["max_hausdorff"], shapely.hausdorff_distance(gr, gt))
            for tol in TOLS:
                um = 0.0
                if gt is not None and not gt.is_empty:
                    um += gt.difference(gr.buffer(tol)).length if gr is not None and not gr.is_empty else gt.length
                if gr is not None and not gr.is_empty:
                    um += gr.difference(gt.buffer(tol)).length if gt is not None and not gt.is_empty else gr.length
                m["unmatched_len"][str(tol)] += um
    m["len_rel_diff"] = abs(m["ref_len"] - m["test_len"]) / max(m["ref_len"], 1e-12)
    return m


# --- timing ----------------------------------------------------------------------

def median_time(fn, runs=RUNS):
    ts = []
    out = None
    for _ in range(runs):
        t0 = time.perf_counter()
        out = fn()
        ts.append(time.perf_counter() - t0)
    return statistics.median(ts), out


def main(names: list[str]) -> None:
    report = {}
    for name in names:
        cap_file = common.OUT / f"{name}.capture.pkl"
        if not cap_file.exists():
            continue
        calls = pickle.load(open(cap_file, "rb"))
        if not calls:
            print(f"{name}: no occlusion clip calls")
            continue
        proj = {"calls": [], "totals": {}}
        tot = {k: 0.0 for k in ["shapely", "vectorised", "marshal_in"]
               + [f"{l}_{w}" for l in LABELS for w in ("e2e", "kernel")]}
        for ci, call in enumerate(calls):
            subject = [Path(points=pts, filled=f) for pts, f in call["paths"]]
            mask0 = shapely.from_wkb(call["mask_wkb"])
            mc, mo, minfo = pack_mask(mask0)
            npts = sum(len(p.points) for p in subject)
            info = {"subject_paths": len(subject), "subject_points": npts,
                    "closed_subjects": sum(is_closed(p.points) for p in subject),
                    "filled_subjects": sum(p.filled for p in subject), **minfo}

            # shapely, the real function; fresh (unprepared) mask every run
            ts = []
            for _ in range(RUNS):
                m = shapely.from_wkb(call["mask_wkb"])
                t0 = time.perf_counter(); ref = clip_paths(subject, m); ts.append(time.perf_counter() - t0)
            t_sh = statistics.median(ts)
            cap_ok = [(list(p.points), p.filled) for p in ref] == [(list(p), f) for p, f in call["result"]]

            ts = []
            for _ in range(RUNS):
                m = shapely.from_wkb(call["mask_wkb"])
                t0 = time.perf_counter(); vec, vsrc = clip_vectorised(subject, m); ts.append(time.perf_counter() - t0)
            t_vec = statistics.median(ts)

            t_in, (sc, so) = median_time(lambda: pack_paths(subject))
            res_timings = {}
            outs = {}
            for label, fn in VARIANTS:
                call_ts, kern = [], []
                res = None
                for _ in range(RUNS):
                    t0 = time.perf_counter(); res = fn(sc, so, mc, mo); call_ts.append(time.perf_counter() - t0)
                    kern.append(res[4] / 1e9)
                t_out, (out, srcs) = median_time(lambda: unpack(subject, res))
                res_timings[label] = (statistics.median(call_ts), statistics.median(kern), t_out, res[5])
                outs[label] = (out, srcs)

            ref_g = ref_by_source(subject, mask0)
            n = len(subject)
            row = {"info": info, "capture_matches_rerun": cap_ok,
                   "time_s": {"shapely_clip_paths": t_sh, "shapely_vectorised": t_vec, "marshal_in": t_in}}
            row["eq_vectorised"] = compare(subject, mask0, ref_g, group(vec, vsrc, n), "vectorised")
            for label in LABELS:
                t_call, t_k, t_out, stats = res_timings[label]
                row["time_s"][f"{label}_call"] = t_call
                row["time_s"][f"{label}_kernel"] = t_k
                row["time_s"][f"{label}_build_out"] = t_out
                row["time_s"][f"{label}_e2e"] = t_in + t_call + t_out
                row[f"stats_{label}"] = stats
                out, srcs = outs[label]
                row[f"eq_{label}"] = compare(subject, mask0, ref_g, group(out, srcs, n), label)
            tot["shapely"] += t_sh; tot["vectorised"] += t_vec; tot["marshal_in"] += t_in
            for label in LABELS:
                tot[f"{label}_e2e"] += row["time_s"][f"{label}_e2e"]
                tot[f"{label}_kernel"] += row["time_s"][f"{label}_kernel"]
            proj["calls"].append(row)
            print(f"\n{name} call {ci}: {info}")
            print(f"   shapely {t_sh*1e3:8.2f} ms | vectorised {t_vec*1e3:8.2f} ms | marshal-in {t_in*1e3:.2f} ms")
            for label in LABELS:
                ts_ = row["time_s"]
                eq = row[f"eq_{label}"]
                print(f"   {label:11s} kernel {ts_[label+'_kernel']*1e3:8.2f} ms  call {ts_[label+'_call']*1e3:8.2f}"
                      f"  build-out {ts_[label+'_build_out']*1e3:7.2f}  e2e {ts_[label+'_e2e']*1e3:8.2f} ms   stats {row['stats_'+label]}")
                print(f"            pieces ref {eq['ref_pieces']} test {eq['test_pieces']}; len ref {eq['ref_len']:.4f} test {eq['test_len']:.4f}"
                      f" rel {eq['len_rel_diff']:.2e}; paths count-diff {eq['paths_count_diff']} len>1e-6 {eq['paths_len_diff_gt_1e-6']}"
                      f" len>1e-3 {eq['paths_len_diff_gt_1e-3']} filled-diff {eq['filled_diff']} maxHaus {eq['max_hausdorff']:.2e}"
                      f" unmatched {({k: round(v, 6) for k, v in eq['unmatched_len'].items()})} classes {eq['classes']}")
            eqv = row["eq_vectorised"]
            print(f"   vectorised eq: count-diff {eqv['paths_count_diff']} len>1e-6 {eqv['paths_len_diff_gt_1e-6']} capture-rerun-identical {cap_ok}")
        proj["totals"] = tot
        report[name] = proj
        print(f"== {name} TOTAL ms: " + ", ".join(f"{k} {v*1e3:.1f}" for k, v in tot.items()))
    with open(common.OUT / "compare_report.json", "w") as f:
        json.dump(report, f, indent=1, default=float)


if __name__ == "__main__":
    main(sys.argv[1:] or common.PROJECTS)
