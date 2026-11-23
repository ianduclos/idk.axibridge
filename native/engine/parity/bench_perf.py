"""Every ported module, timed four ways: Python, Rust 1 thread, Rust every core,
Rust Fast (every core) — the measurement behind RESULTS-rsperf.md.

    .venv/bin/python native/engine/parity/bench_perf.py [MODULE_ID ...] [--runs N] [--json OUT]

Cases are bench.BENCH's (defaults when a module has none) plus HEAVY below.
Rust times are the module body (the runner after params parse, min of N);
Python's are `apply` / `generate` with validated params (min of N, fewer runs
past a second). The 1-thread column sets RAYON_NUM_THREADS=1; the Fast column
adds `"exactness": "fast"` to an effect's ctx (sources have no Fast route).
Each Rust result is checked against Python: "=" bit-identical, "~" differs.
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import json
import os
import subprocess
import sys
import time

import bench
import cases
import parity

#: heavier settings for the polygon modules (the live cost Ian sees on a dense layer)
HEAVY: dict[str, list[tuple[str, dict | None, str | None]]] = {
    "offset_fill": [("syn200k, spacing 0.5, 80 rings", {"spacing": 0.5, "max_rings": 80}, "syn200k"),
                    ("syn200k, round joins", {"join_style": "round"}, "syn200k"),
                    ("syn200k, round_center 0.5", {"round_center": 0.5}, "syn200k")],
    "hatch_fill": [("syn200k, spacing 0.3", {"spacing": 0.3}, "syn200k")],
    "fat_tube": [("syn200k, width 3, smooth 16", {"width": 3.0, "smooth": 16}, "syn200k")],
    "invert": [("syn200k, margin 1, stroke 1", {"margin": 1.0, "stroke_width": 1.0}, "syn200k")],
}


def rust_time(kind, mid, params, paths, ctx, adir, runs, threads=None, fast=False):
    req = common.SCRATCH / f"req-perf-{os.getpid()}.bin"
    rep = common.SCRATCH / f"rep-perf-{os.getpid()}.bin"
    c = dict(ctx or {})
    if fast and kind == "effect":
        c["exactness"] = "fast"
    req.write_bytes(common.encode_request(kind, mid, params, c if kind == "effect" else None, paths=paths,
                                          assets_dir=adir))
    env = dict(os.environ)
    if threads:
        env["RAYON_NUM_THREADS"] = str(threads)
    r = subprocess.run([str(common.BIN), "run", str(req), str(rep), str(runs)], capture_output=True, text=True,
                       env=env)
    if r.returncode:
        return None, None
    return json.loads(r.stdout)["min_s"], common.decode_doc(rep.read_bytes())


def main(argv) -> int:
    runs = 5
    if "--runs" in argv:
        runs = int(argv[argv.index("--runs") + 1])
    out_json = None
    if "--json" in argv:
        out_json = argv[argv.index("--json") + 1]
    skip = {argv[i + 1] for i, a in enumerate(argv) if a in ("--runs", "--json")}
    only = [a for a in argv if not a.startswith("-") and a not in skip]
    parity.build()
    common.load_modules()
    rows = []
    print(f"{'module':18s} {'case':40s} {'python':>10s} {'rs 1t':>10s} {'rs all':>10s} {'rs fast':>10s} "
          f"{'x1t':>6s} {'xall':>6s}")
    for kind, mid in parity.rust_modules():
        if only and mid not in only:
            continue
        inst = parity.py_module(kind, mid)
        specs = bench.BENCH.get(mid, [("defaults", {}, "syn200k" if kind == "effect" else None)]) + HEAVY.get(mid, [])
        for label, params, spec in specs:
            try:
                paths, ctx, stored, adir = bench._input(kind, mid, spec)
            except Exception as e:  # noqa: BLE001
                print(f"{mid:18s} {label:40s} input failed: {e}")
                continue
            if (kind == "effect" and paths is None) or (params is None and stored is None):
                continue
            params = stored if params is None else params
            common.use_assets(adir)
            st, py = parity.run_python(kind, inst, params, paths, ctx, assets=adir)
            if st != "ok":
                print(f"{mid:18s} {label:40s} python raised")
                continue
            t0 = time.perf_counter()
            bench.time_python(kind, inst, params, paths, ctx, 1)
            one = time.perf_counter() - t0
            t_py = min(one, bench.time_python(kind, inst, params, paths, ctx, 1 if one > 2 else (2 if one > 0.5 else runs)))
            t1, d1 = rust_time(kind, mid, params, paths, ctx, adir, runs, threads=1)
            ta, da = rust_time(kind, mid, params, paths, ctx, adir, runs)
            tf, df = rust_time(kind, mid, params, paths, ctx, adir, runs, fast=True) if kind == "effect" else (None, None)
            same = lambda d: "-" if d is None else ("=" if parity.compare(py, d)["ok"] else "~")  # noqa: E731
            n_in = sum(len(p[0]) for p in paths) if paths else 0
            n_out = sum(len(q[0]) for l in py[0] for q in l[3])
            row = {"id": mid, "kind": kind, "case": label, "in_points": n_in, "out_points": n_out, "python_s": t_py,
                   "rust1_s": t1, "rust_s": ta, "fast_s": tf, "same1": same(d1), "same": same(da), "samef": same(df)}
            rows.append(row)
            f = lambda v: f"{v * 1e3:8.2f}ms" if v is not None else f"{'-':>10s}"  # noqa: E731
            x = lambda v: f"{t_py / v:5.1f}x" if v else f"{'-':>6s}"  # noqa: E731
            print(f"{mid:18s} {label[:40]:40s} {f(t_py)} {f(t1)}{row['same1']}{f(ta)}{row['same']}{f(tf)}{row['samef']}"
                  f" {x(t1)} {x(ta)}", flush=True)
    if out_json:
        with open(out_json, "w") as fh:
            json.dump(rows, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
