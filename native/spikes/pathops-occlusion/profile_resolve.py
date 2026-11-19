"""Q1: how much of a full cold resolve is occlusion, and what else is slow?

For each project: median wall time of a cold ``Session.resolved()`` (every
cache cleared first), stage shares from wrapper timers (outermost call only,
no profiler overhead), a cProfile run for the top self-time functions, and a
capture of every occlusion ``clip_paths`` input (subject paths + mask WKB) to
out/<project>.capture.pkl for the comparison step.

    .venv/bin/python native/spikes/pathops-occlusion/profile_resolve.py [names…]
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import cProfile
import io
import json
import pickle
import pstats
import statistics
import sys
import time

from axibridge import compose
from axibridge import session as session_mod

RUNS = 3

# --- stage timers ------------------------------------------------------------
_stage: dict[str, float] = {}
_depth = [0]
_capture: list | None = None


def _caller() -> str:
    return sys._getframe(2).f_code.co_name


def _wrap(mod, name: str, classify):
    orig = getattr(mod, name)

    def wrapped(*a, **kw):
        if _depth[0]:
            return orig(*a, **kw)
        label = classify(_caller())
        _depth[0] += 1
        t0 = time.perf_counter()
        try:
            out = orig(*a, **kw)
        finally:
            _depth[0] -= 1
            _stage[label] = _stage.get(label, 0.0) + time.perf_counter() - t0
        if _capture is not None and label == "occlusion.clip":
            subject, mask = a[0], a[1]
            _capture.append({
                "paths": [(list(p.points), bool(p.filled)) for p in subject],
                "mask_wkb": mask.wkb,
                "result": [(list(p.points), bool(p.filled)) for p in out],
            })
        return out
    wrapped.__wrapped__ = orig
    setattr(mod, name, wrapped)


def _cls(prefix_occ: str, prefix_other: str, occ_callers: set[str]):
    return lambda caller: prefix_occ if caller in occ_callers else prefix_other


_wrap(compose, "shape_layer", lambda c: "shape (transform+effects)")
_wrap(compose, "build_mask", _cls("occlusion.mask", "region.mask", {"mask", "resolve_project_occ"}))
_wrap(compose, "clip_paths", _cls("occlusion.clip", "region.clip", {"clipped"}))
_wrap(compose, "clip_paths_inside", lambda c: "region.clip")
_wrap(compose, "region_stitch_paths", lambda c: "region.stitch")
_wrap(compose, "unary_union", _cls("occlusion.union", "other.union", {"union"}))
_wrap(compose, "_apply_effect_stack", lambda c: "region.effects" if c == "resolve_project" else "effects(other)")
_wrap(session_mod.Session, "_materialize_tweens", lambda c: "tweens")
_wrap(session_mod.Session, "_clip_overrides", lambda c: "clip-follow")
# placed_project is imported inside resolve_project from .groups
from axibridge import groups as _groups  # noqa: E402
_wrap(_groups, "placed_project", lambda c: "groups.placed_project")


def one_cold(s) -> tuple[float, dict]:
    common.clear_caches(s)
    _stage.clear()
    t0 = time.perf_counter()
    res = s.resolved()
    total = time.perf_counter() - t0
    return total, dict(_stage), res


def describe(s, res) -> dict:
    vis = [l for l in s.project.layers if l.visible and not l.animation_owner_id]
    src_paths = sum(len(s.source_geometry.get(l.id, [])) for l in vis)
    src_pts = sum(len(p.points) for l in vis for p in s.source_geometry.get(l.id, []))
    out_paths = sum(len(v) for v in res.values())
    out_pts = sum(len(p.points) for v in res.values() for p in v)
    return {
        "layers": len(s.project.layers), "visible": len(vis),
        "occluders": sum(1 for l in vis if l.occluder),
        "receivers": sum(1 for l in vis if l.receives_occlusion),
        "regions": sum(1 for l in vis if l.region),
        "source_paths": src_paths, "source_points": src_pts,
        "resolved_paths": out_paths, "resolved_points": out_pts,
    }


def main(names: list[str]) -> None:
    global _capture
    common.OUT.mkdir(exist_ok=True)
    report = {}
    for name in names:
        s = common.load_session(name)
        one_cold(s)                                  # warm imports / module caches
        totals, stages = [], []
        for _ in range(RUNS):
            t, st, res = one_cold(s)
            totals.append(t)
            stages.append(st)
        med = statistics.median(totals)
        # interactive-ish cases: everything cached (idle refresh) and only the
        # occlusion memo cleared (what moving an occluder forces)
        s.resolved()
        warm = []
        occ_only = []
        occ_only_stage = []
        for _ in range(RUNS):
            t0 = time.perf_counter(); s.resolved(); warm.append(time.perf_counter() - t0)
            s._occlusion_cache.clear(); _stage.clear()
            t0 = time.perf_counter(); s.resolved(); occ_only.append(time.perf_counter() - t0)
            occ_only_stage.append(sum(v for k, v in _stage.items() if k.startswith("occlusion")))
        # stage medians
        keys = sorted({k for st in stages for k in st})
        stage_med = {k: statistics.median(st.get(k, 0.0) for st in stages) for k in keys}
        # capture occlusion inputs on one more cold run
        _capture = []
        _, _, res = one_cold(s)
        cap, _capture = _capture, None
        with open(common.OUT / f"{name}.capture.pkl", "wb") as f:
            pickle.dump(cap, f, protocol=pickle.HIGHEST_PROTOCOL)
        # cProfile one cold run
        common.clear_caches(s)
        pr = cProfile.Profile()
        pr.enable()
        s.resolved()
        pr.disable()
        st = pstats.Stats(pr)
        prof_total = st.total_tt
        rows = []
        for (fn, ln, func), (cc, nc, tt, ct, _callers) in st.stats.items():
            rows.append((tt, ct, f"{fn.split('site-packages/')[-1].split('idk.axibridge/')[-1]}:{ln}({func})"))
        top_self = sorted(rows, reverse=True)[:8]
        top_cum = [r for r in sorted(rows, key=lambda r: -r[1]) if "axibridge" in r[2] or "shapely" in r[2]][:15]
        d = describe(s, res)
        d.update({
            "cold_resolve_s_median": med, "cold_resolve_s_all": totals,
            "warm_resolve_s_median": statistics.median(warm),
            "occlusion_cold_resolve_s_median": statistics.median(occ_only),
            "occlusion_cold_occlusion_s_median": statistics.median(occ_only_stage),
            "stages_s_median": stage_med,
            "occlusion_s": sum(v for k, v in stage_med.items() if k.startswith("occlusion")),
            "capture_calls": len(cap),
            "capture_in_paths": sum(len(c["paths"]) for c in cap),
            "capture_in_points": sum(len(p) for c in cap for p, _ in c["paths"]),
            "profile_total_s": prof_total,
            "top_self": [(round(tt / prof_total * 100, 1), round(tt, 3), n) for tt, ct, n in top_self],
            "top_cum": [(round(ct / prof_total * 100, 1), round(ct, 3), n) for tt, ct, n in top_cum],
        })
        report[name] = d
        print(f"\n=== {name}: cold resolve median {med*1000:.0f} ms (runs {[round(t*1000) for t in totals]})")
        print({k: v for k, v in d.items() if k in ("visible", "occluders", "receivers", "regions", "source_paths",
                                                     "source_points", "resolved_paths", "resolved_points",
                                                     "capture_calls", "capture_in_paths", "capture_in_points")})
        for k, v in sorted(stage_med.items(), key=lambda kv: -kv[1]):
            print(f"   stage {k:28s} {v*1000:9.1f} ms  {v/med*100:5.1f}%")
        print(f"   occlusion total {d['occlusion_s']*1000:.1f} ms = {d['occlusion_s']/med*100:.1f}%")
        oc = d["occlusion_cold_resolve_s_median"]
        print(f"   warm resolve {d['warm_resolve_s_median']*1000:.1f} ms; occlusion-only-cold resolve {oc*1000:.1f} ms"
              f" (occlusion {d['occlusion_cold_occlusion_s_median']*1000:.1f} ms = {d['occlusion_cold_occlusion_s_median']/max(oc,1e-9)*100:.1f}%)")
        print(f"   cProfile total {prof_total:.3f}s; top self-time:")
        for pct, tt, n in d["top_self"]:
            print(f"     {pct:5.1f}%  {tt:7.3f}s  {n}")
        print("   top cumulative (axibridge/shapely):")
        for pct, ct, n in d["top_cum"]:
            print(f"     {pct:5.1f}%  {ct:7.3f}s  {n}")
    with open(common.OUT / "profile_report.json", "w") as f:
        json.dump(report, f, indent=1)


if __name__ == "__main__":
    main(sys.argv[1:] or common.PROJECTS)
