"""Extras, measured: (0) naive-port sensitivity (libm hypot), (i) boundary
round-trip cost, (ii) multi-threaded Rust, (iii) anand whole-resolve projection.

Run after capture.py and bench.py:
    .venv/bin/python native/spikes/effects-port/extras.py
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import itertools
import json
import pickle
import subprocess
import time

import numpy as np

import bench

RUNS = 5


def tmin(fn, runs=RUNS):
    best, out = float("inf"), None
    for _ in range(runs):
        t0 = time.perf_counter()
        out = fn()
        best = min(best, time.perf_counter() - t0)
    return best, out


# --- (i) boundary costs -----------------------------------------------------------

def to_numpy(paths):
    counts = np.fromiter((len(p.points) for p in paths), dtype=np.int64, count=len(paths))
    n = int(counts.sum())
    flat = np.fromiter(itertools.chain.from_iterable(
        itertools.chain.from_iterable(p.points for p in paths)), dtype=np.float64, count=2 * n)
    filled = np.fromiter((p.filled for p in paths), dtype=np.bool_, count=len(paths))
    return flat, np.concatenate(([0], np.cumsum(counts))), filled


def from_numpy(flat, offsets, filled, validate: bool):
    from axibridge.model import Path
    xy = flat.reshape(-1, 2)
    pts = list(zip(xy[:, 0].tolist(), xy[:, 1].tolist()))
    off = offsets.tolist()
    fl = filled.tolist()
    if validate:
        return [Path(points=pts[a:b], filled=f) for a, b, f in zip(off, off[1:], fl)]
    return [Path.model_construct(points=pts[a:b], filled=f) for a, b, f in zip(off, off[1:], fl)]


def to_json(paths):
    return json.dumps([{"points": p.points, "filled": p.filled} for p in paths])


def from_json(s):
    from axibridge.model import Path
    return [Path(points=d["points"], filled=d["filled"]) for d in json.loads(s)]


def boundary(paths, tag):
    r = {"vertices": sum(len(p.points) for p in paths), "paths": len(paths)}
    r["np_out_s"], (flat, off, fl) = tmin(lambda: to_numpy(paths))
    r["np_back_validated_s"], back = tmin(lambda: from_numpy(flat, off, fl, True))
    r["np_back_construct_s"], _ = tmin(lambda: from_numpy(flat, off, fl, False))
    assert [p.points for p in back] == [list(map(tuple, p.points)) for p in paths]
    r["json_dumps_s"], s = tmin(lambda: to_json(paths))
    r["json_loads_validated_s"], _ = tmin(lambda: from_json(s))
    inp = common.SCRATCH / f"rt-{tag}.bin"
    inp.write_bytes(common.encode_input([(p.points, p.filled) for p in paths], {}, 0, (0, 0)))
    rj = subprocess.run([str(common.BIN), "json", str(inp), str(RUNS)], capture_output=True,
                        text=True, check=True)
    r.update({f"rust_{k}": v for k, v in json.loads(rj.stdout).items()})
    # one crossing each way, same vertex count both ways
    r["roundtrip_numpy_validated_s"] = r["np_out_s"] + r["np_back_validated_s"]
    r["roundtrip_numpy_construct_s"] = r["np_out_s"] + r["np_back_construct_s"]
    r["roundtrip_json_s"] = (r["json_dumps_s"] + r["rust_parse_min_s"] + r["rust_serialize_min_s"]
                             + r["json_loads_validated_s"])
    return r


def main() -> None:
    from axibridge.model import Path
    from axibridge.registry import load_builtin_modules
    load_builtin_modules()
    report: dict = {}

    syn_ctx = {"layer_id": "synthetic", "translation": (12.5, -7.25), "seed": 2_987_654_321}
    syn200 = bench.synthetic(200_000)

    # (0) what a naive port (platform hypot) does to the output
    libm_bin = common.SPIKE / "target" / "libm" / "release" / "effects-port"
    sens = []
    for eff in ("freehand", "coherent_jitter"):
        py_out, _ = bench.run_python(eff, syn200, {}, syn_ctx, 1)
        saved = common.BIN
        common.BIN = libm_bin
        try:
            rs_out, _ = bench.run_rust(eff, syn200, {}, syn_ctx, 1, tag="libm")
        finally:
            common.BIN = saved
        c = bench.compare(py_out, rs_out)
        sens.append({"effect": eff, **c})
        print(f"(0) libm-hypot port, {eff} synthetic 200k defaults: counts "
              f"{'ok' if c['paths_equal'] and c['vertex_counts_equal'] else 'DIFF'} "
              f"({c['py_vertices']} vs {c['rs_vertices']}), max {c['max_abs_mm']:.3e} mm, "
              f"mean {c['mean_abs_mm']:.3e} mm, identical {c['bit_identical_coords']}/{c['coords']}")
    report["naive_libm_hypot"] = sens

    # (i) boundary round trip at ~200k and ~1.75M vertices
    rt = {}
    for label, nv in (("200k", 200_000), ("1.75M", 1_750_000)):
        paths = [Path(points=p, filled=f) for p, f in bench.synthetic(nv)]
        rt[label] = boundary(paths, label)
        r = rt[label]
        print(f"(i) {label}: {r['vertices']} vertices / {r['paths']} paths: "
              f"numpy out {r['np_out_s']:.3f}s, back+validate {r['np_back_validated_s']:.3f}s "
              f"(model_construct {r['np_back_construct_s']:.3f}s) -> round trip "
              f"{r['roundtrip_numpy_validated_s']:.3f}s / {r['roundtrip_numpy_construct_s']:.3f}s; "
              f"JSON dumps {r['json_dumps_s']:.3f}s + rust parse {r['rust_parse_min_s']:.3f}s + "
              f"rust ser {r['rust_serialize_min_s']:.3f}s + loads+validate "
              f"{r['json_loads_validated_s']:.3f}s = {r['roundtrip_json_s']:.3f}s")
    report["roundtrip"] = rt

    # (ii) threads: same output bit-for-bit, parallel over paths
    anand = pickle.loads((common.SCRATCH / "capture-anand.pkl").read_bytes())
    par = []
    cases = [("synthetic ~200k", "freehand", syn200, {}, syn_ctx),
             ("synthetic ~200k", "coherent_jitter", syn200, {}, syn_ctx)]
    for c in anand["calls"]:
        cases.append(("anand (real)", c["effect"], c["paths"], c["params"], c["ctx"]))
    for label, eff, paths, params, ctx in cases:
        one, t1 = bench.run_rust(eff, paths, params, ctx, 7, 1, tag="t1")
        row = {"input": label, "effect": eff, "paths": len(paths), "t1_s": t1["min_s"]}
        for th in (4, 8):
            many, tn = bench.run_rust(eff, paths, params, ctx, 7, th, tag=f"t{th}")
            same = len(one) == len(many) and all(
                a.shape == b.shape and np.array_equal(a, b) and fa == fb
                for (a, fa), (b, fb) in zip(one, many))
            row[f"t{th}_s"] = tn["min_s"]
            row[f"t{th}_identical"] = same
        par.append(row)
        print(f"(ii) {eff:15s} {label:16s} {len(paths):5d} paths: 1T {row['t1_s']:.5f}s, "
              f"4T {row['t4_s']:.5f}s ({row['t4_identical']}), "
              f"8T {row['t8_s']:.5f}s ({row['t8_identical']})")
    report["threads"] = par

    # (iii) anand whole-resolve projection
    s = common.load_session("anand")
    eff_s: dict[str, float] = {}
    from axibridge.registry import get_effect
    for eid in ("freehand", "coherent_jitter"):
        inst = get_effect(eid)
        orig = type(inst).apply

        def wrapped(self, paths, params, ctx, _o=orig, _id=eid):
            t0 = time.perf_counter()
            out = _o(self, paths, params, ctx)
            eff_s[_id] = eff_s.get(_id, 0.0) + time.perf_counter() - t0
            return out
        inst.apply = wrapped.__get__(inst)
    totals, effs = [], []
    for i in range(RUNS + 1):
        common.clear_caches(s)
        eff_s.clear()
        t0 = time.perf_counter()
        s.resolved()
        dt = time.perf_counter() - t0
        if i:
            totals.append(dt)
            effs.append(dict(eff_s))
    best = min(range(RUNS), key=totals.__getitem__)
    resolve = totals[best]
    py_eff = sum(effs[best].values())
    rust = 0.0
    bnd = 0.0
    for c in anand["calls"]:
        _, t = bench.run_rust(c["effect"], c["paths"], c["params"], c["ctx"], 7, tag="proj")
        rust += t["min_s"]
        pin = [Path(points=p, filled=f) for p, f in c["paths"]]
        pout = [Path(points=p, filled=f) for p, f in c["py_out"]]
        t_out, _ = tmin(lambda: to_numpy(pin))
        flat, off, fl = to_numpy(pout)
        t_back, _ = tmin(lambda: from_numpy(flat, off, fl, True))
        bnd += t_out + t_back
    proj = resolve - py_eff + rust + bnd
    report["anand_projection"] = {
        "resolve_min_s": resolve, "resolve_all_s": totals, "effects_py_s": effs[best],
        "rust_s": rust, "boundary_numpy_validated_s": bnd, "projected_s": proj,
        "speedup": resolve / proj}
    print(f"(iii) anand: cold resolve {resolve:.3f}s (runs {[round(t, 3) for t in totals]}), "
          f"of which effects {effs[best]} = {py_eff:.3f}s; Rust {rust:.4f}s + boundary "
          f"(numpy, validated Paths) {bnd:.3f}s -> projected {proj:.3f}s (x{resolve / proj:.2f})")
    (common.SCRATCH / "extras.json").write_text(json.dumps(report, indent=1, default=str))


if __name__ == "__main__":
    main()
