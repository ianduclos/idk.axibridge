"""offset_fill / offset_fill_v2 on realistic inputs (rsoff): Python against the Rust routes.

    .venv/bin/python native/engine/parity/bench_offset.py [--runs N] [--only SUBSTR] [--no-python]
        [--module offset_fill|offset_fill_v2] [--json OUT]

Inputs: parity/offset_inputs.py (drawn blob, star, holes, several shapes, text,
bed blob, the same stacked after freehand) plus the stored `stone` call.
Settings: defaults, pen-width spacing (0.4 mm, 200 rings), round joins,
round_center 0.5; v2 adds the arc engine and rings-only. Rust columns are the
module body (min of N): `ref` = the reference route (`AXENGINE_OFFSET=geos`,
"=" when bit-identical to Python), `cold` = the anchored route with its memo
off (every call builds its anchors), `warm` = anchored with the memo (a dial
edit of spacing or ring count), `fast` = anchored, Exactness::Fast.
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import json
import os
import subprocess
import sys
import time

import offset_inputs
import parity

SETTINGS = {
    "offset_fill": [("defaults", {}), ("pen 0.4mm x200", {"spacing": 0.4, "max_rings": 200}),
                    ("round joins", {"join_style": "round"}), ("round_center .5", {"round_center": 0.5})],
    "offset_fill_v2": [("defaults (spiral)", {}), ("rings", {"spiral": False}),
                       ("pen 0.4mm x200", {"spacing": 0.4, "max_rings": 200}),
                       ("arc engine", {"engine": "arc"}),
                       ("arc pen 0.4 x200", {"engine": "arc", "spacing": 0.4, "max_rings": 200})],
}


def all_inputs():
    ins = offset_inputs.inputs()
    stacked = [(f"freehand > {lab}", offset_inputs.stacked_after_freehand(p, c), c) for lab, p, c in ins[:3]]
    ins += stacked
    try:
        import capture
        calls = capture.load("offset_fill")
        if calls:
            c = max(calls, key=lambda c: sum(len(p[0]) for p in c["paths"]))
            ins.append(("stone (stored call)", c["paths"], c["ctx"]))
    except Exception as e:  # noqa: BLE001
        print("no stone capture:", e)
    return ins


def rust(mid, params, paths, ctx, runs, fast=False, env_extra=None, warm=False):
    req = common.SCRATCH / f"req-off-{os.getpid()}.bin"
    rep = common.SCRATCH / f"rep-off-{os.getpid()}.bin"
    c = dict(ctx)
    if fast:
        c["exactness"] = "fast"
    req.write_bytes(common.encode_request("effect", mid, params, c, paths=paths))
    env = dict(os.environ)
    env.update(env_extra or {})
    r = subprocess.run([str(common.BIN), "run", str(req), str(rep), str(runs + (1 if warm else 0))],
                       capture_output=True, text=True, env=env)
    if r.returncode:
        return None, None
    t = json.loads(r.stdout)
    return (min(t["times_s"][1:]) if warm else t["min_s"]), common.decode_doc(rep.read_bytes())


def py_time(inst, params, paths, ctx, runs):
    from axibridge.model import Path
    from axibridge.registry import EffectContext
    p = inst.Params(**params)
    ip = [Path(points=pts, filled=f) for pts, f in paths]
    c = EffectContext(**ctx)
    best = float("inf")
    for i in range(runs):
        t0 = time.perf_counter()
        inst.apply(ip, p, c)
        best = min(best, time.perf_counter() - t0)
        if best > 3.0:
            break
    return best


def main(argv):
    runs = int(argv[argv.index("--runs") + 1]) if "--runs" in argv else 3
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    mods = [argv[argv.index("--module") + 1]] if "--module" in argv else list(SETTINGS)
    no_py = "--no-python" in argv
    out_json = argv[argv.index("--json") + 1] if "--json" in argv else None
    env_extra = dict(e.split("=", 1) for e in argv[argv.index("--env") + 1].split(",")) if "--env" in argv else None
    parity.build()
    common.load_modules()
    rows = []
    ins = all_inputs()
    print(f"{'module':15s} {'input':30s} {'setting':18s} {'in':>6s} {'out':>7s} {'python':>9s} "
          f"{'ref':>10s} {'cold':>9s} {'warm':>9s} {'fast':>9s}")
    for mid in mods:
        inst = parity.py_module("effect", mid)
        for lab, paths, ctx in ins:
            if only and only not in lab:
                continue
            for slab, params in SETTINGS[mid]:
                st, py = (None, None) if no_py else parity.run_python("effect", inst, params, paths, ctx)
                t_py = float("nan") if no_py else py_time(inst, params, paths, ctx, runs)
                ref_env = dict(env_extra or {}, AXENGINE_OFFSET="geos")
                new_env = dict(env_extra or {}, AXENGINE_OFFSET="anchored")
                t_ex, rs_ex = rust(mid, params, paths, ctx, runs, env_extra=ref_env)
                t_co, _ = rust(mid, params, paths, ctx, runs, env_extra=dict(new_env, AXENGINE_OFFSET_CACHE="0"))
                t_wa, _ = rust(mid, params, paths, ctx, runs, env_extra=new_env, warm=True)
                t_fa, rs_fa = rust(mid, params, paths, ctx, runs, fast=True, env_extra=new_env, warm=True)
                same = lambda rs: "" if no_py or rs is None else ("=" if parity.compare(py, rs)["ok"] else "~")  # noqa: E731
                n_in = sum(len(p[0]) for p in paths)
                n_out = sum(len(q[0]) for q in rs_ex[0][0][3]) if rs_ex else 0
                row = {"module": mid, "input": lab, "setting": slab, "in": n_in, "out": n_out,
                       "python_s": t_py, "ref_s": t_ex, "cold_s": t_co, "warm_s": t_wa, "fast_s": t_fa,
                       "ref_same": same(rs_ex)}
                rows.append(row)
                f = lambda t: "   fail  " if t is None else f"{t * 1e3:8.1f}"  # noqa: E731
                print(f"{mid:15s} {lab[:30]:30s} {slab:18s} {n_in:6d} {n_out:7d} {f(t_py)}ms "
                      f"{f(t_ex)}ms{row['ref_same']:1s} {f(t_co)}ms {f(t_wa)}ms {f(t_fa)}ms", flush=True)
    if out_json:
        open(out_json, "w").write(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
