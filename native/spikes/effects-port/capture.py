"""Capture what the engine passes into freehand / coherent_jitter during a cold
resolve of a scratch copy of a real project, and time that resolve.

For each project: min wall time of a cold ``Session.resolved()`` over RUNS,
the Python time spent inside each effect during those resolves (wrapper
timers, min over runs), and every effect call's (paths, params, ctx) pickled
to SCRATCH/capture-<project>.pkl.

    .venv/bin/python native/spikes/effects-port/capture.py angels anand
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import pickle
import sys
import time

RUNS = 5
IDS = ("freehand", "coherent_jitter")


def main(names: list[str]) -> None:
    from axibridge.registry import get_effect, load_builtin_modules
    load_builtin_modules()

    calls: list[dict] = []
    eff_time: dict[str, float] = {}
    recording = [False]

    for eid in IDS:
        inst = get_effect(eid)
        orig = type(inst).apply

        def wrapped(self, paths, params, ctx, _orig=orig, _id=eid):
            t0 = time.perf_counter()
            out = _orig(self, paths, params, ctx)
            dt = time.perf_counter() - t0
            eff_time[_id] = eff_time.get(_id, 0.0) + dt
            if recording[0]:
                calls.append({
                    "effect": _id,
                    "params": params.model_dump(),
                    "ctx": ctx.model_dump(),
                    "paths": [(list(p.points), bool(p.filled)) for p in paths],
                    "py_out": [(list(p.points), bool(p.filled)) for p in out],
                    "py_s_in_resolve": dt,
                })
            return out
        inst.apply = wrapped.__get__(inst)      # instance attribute: registry entry only

    for name in names:
        s = common.load_session(name)
        totals, per_eff = [], []
        for i in range(RUNS + 1):
            common.clear_caches(s)
            eff_time.clear()
            calls.clear()
            recording[0] = (i == RUNS)
            t0 = time.perf_counter()
            res = s.resolved()
            dt = time.perf_counter() - t0
            if i:                                   # first run warms imports
                totals.append(dt)
                per_eff.append(dict(eff_time))
        verts = sum(len(p.points) for v in res.values() for p in v)
        best = min(range(len(totals)), key=totals.__getitem__)
        info = {
            "project": name, "resolve_min_s": min(totals), "resolve_all_s": totals,
            "effect_s_at_min_run": per_eff[best],
            "effect_s_min": {k: min(d.get(k, 0.0) for d in per_eff) for k in IDS},
            "resolved_vertices": verts,
            "calls": list(calls),
        }
        out = common.SCRATCH / f"capture-{name}.pkl"
        out.write_bytes(pickle.dumps(info))
        print(f"{name}: cold resolve min {min(totals):.3f}s (runs {[round(t, 3) for t in totals]}), "
              f"resolved vertices {verts}")
        print(f"  effect time at min run: {per_eff[best]}")
        for c in calls:
            nv = sum(len(p[0]) for p in c["paths"])
            print(f"  call {c['effect']}: {len(c['paths'])} paths, {nv} vertices in, "
                  f"{sum(len(p[0]) for p in c['py_out'])} out, params={c['params']}, "
                  f"ctx.seed={c['ctx']['seed']} tr={c['ctx']['translation']}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["angels", "anand"])
