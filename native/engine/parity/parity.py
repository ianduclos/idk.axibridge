"""Parity: every ported module, Python (the reference) vs Rust, on the same input.

    .venv/bin/python native/engine/parity/parity.py [MODULE_ID ...] [--no-real] [-v]
    .venv/bin/python native/engine/parity/parity.py --image [-v]   # the image foundation (image.py)
    .venv/bin/python native/engine/parity/parity.py --poly [-v]    # GEOS operations vs shapely (poly.py)
    .venv/bin/python native/engine/parity/parity.py --compose [-v] # whole-project resolves (compose.py)
    .venv/bin/python native/engine/parity/parity.py --svg [-v]     # the snapshot SVG reader (project.py)
    .venv/bin/python native/engine/parity/parity.py --project [-v] # project folder -> resolve, end to end (project.py)
    .venv/bin/python native/engine/parity/parity.py --tweens [--geometry] [-v] # synthetic tween projects x master t (project.py)
    .venv/bin/python native/engine/parity/parity.py --fast [-v]   # Exactness::Fast within 0.05 mm (fast.py)

Builds the release CLI first. For each module: checks the Rust field
declarations against the Python params model (names, order, defaults,
bounds, Literal options), checks that params Python rejects are rejected,
then runs every (input x params) case through both and compares:

  pass = same layer count/ids/names/colours, same width/height/source, same
         path count, same `filled` flags, same vertex counts, and every
         coordinate bit-identical (compared as raw IEEE-754 bits).

A case where Python raises must also fail in Rust. Prints one row per
module; exits non-zero if anything fails. Nothing is loosened per module: a
port that cannot be bit-identical fails here and must say why in its source.
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import json
import os
import subprocess
import sys
import time

import numpy as np

import cases

ENGINE = common.ENGINE


def build() -> None:
    env = dict(**__import__("os").environ)
    env["PATH"] = "/opt/homebrew/opt/rustup/bin:" + env.get("PATH", "")
    args = ["--profile", "app", "--features", "preserve_order"] if common.APP_BUILD else ["--release"]
    subprocess.run(["cargo", "build", *args, "-q"], cwd=ENGINE, check=True, env=env)


def rust_modules() -> list[tuple[str, str]]:
    out = subprocess.run([str(common.BIN), "list"], capture_output=True, text=True, check=True).stdout
    return [tuple(line.split()) for line in out.splitlines() if line.strip()]


def rust_schema() -> dict:
    return json.loads(subprocess.run([str(common.BIN), "schema"], capture_output=True, text=True,
                                     check=True).stdout)


def py_module(kind: str, mid: str):
    from axibridge.registry import get_effect, get_source
    return get_effect(mid) if kind == "effect" else get_source(mid)


# --- running -------------------------------------------------------------------

def run_python(kind, inst, params, paths=None, ctx=None, assets=""):
    """-> ("ok", doc tuple) | ("raise", repr)"""
    from axibridge.model import Path
    from axibridge.registry import EffectContext
    common.use_assets(assets)
    try:
        p = inst.Params(**params)
        if kind == "effect":
            out = inst.apply([Path(points=pts, filled=f) for pts, f in paths], p, EffectContext(**ctx))
            layers = [(0, "", "", [(np.asarray(q.points, dtype=float).reshape(-1, 2), bool(q.filled))
                                   for q in out])]
            return "ok", (layers, None, None, "")
        doc = inst.generate(p)
        layers = [(l.id, l.name, l.color, [(np.asarray(q.points, dtype=float).reshape(-1, 2), bool(q.filled))
                                          for q in l.paths]) for l in doc.layers]
        return "ok", (layers, doc.width, doc.height, doc.source)
    except Exception as e:  # noqa: BLE001 — the port must fail the same way
        return "raise", f"{type(e).__name__}: {str(e)[:120]}"


def run_rust(kind, mid, params, paths=None, ctx=None, iters=1, tag="p", assets=""):
    """-> ("ok", doc tuple, timing) | ("raise", stderr, None)"""
    # per process: two harness runs at once must not share request files
    req = common.SCRATCH / f"req-{tag}-{os.getpid()}.bin"
    rep = common.SCRATCH / f"rep-{tag}-{os.getpid()}.bin"
    req.write_bytes(common.encode_request(kind, mid, params, ctx, paths=paths, assets_dir=assets))
    r = subprocess.run([str(common.BIN), "run", str(req), str(rep), str(iters)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return "raise", r.stderr.strip()[:200], None
    return "ok", common.decode_doc(rep.read_bytes()), json.loads(r.stdout)


# --- comparing -------------------------------------------------------------------

def compare(py, rs) -> dict:
    """Exact comparison. -> {ok, why, coords, ident, max_abs}"""
    (pl, pw, ph, psrc), (rl, rw, rh, rsrc) = py, rs
    res = {"ok": True, "why": "", "coords": 0, "ident": 0, "max_abs": 0.0}

    def fail(why):
        if res["ok"]:
            res["ok"], res["why"] = False, why

    def same_f(a, b):
        if a is None or b is None:
            return a is None and b is None
        return np.float64(a).view(np.uint64) == np.float64(b).view(np.uint64)

    if not same_f(pw, rw) or not same_f(ph, rh):
        fail(f"width/height {pw},{ph} vs {rw},{rh}")
    if psrc != rsrc:
        fail(f"source {psrc!r} vs {rsrc!r}")
    if len(pl) != len(rl):
        fail(f"layers {len(pl)} vs {len(rl)}")
    for (pid, pn, pc, ppaths), (rid, rn, rc, rpaths) in zip(pl, rl):
        if (pid, pn, pc) != (rid, rn, rc):
            fail(f"layer meta {(pid, pn, pc)} vs {(rid, rn, rc)}")
        if len(ppaths) != len(rpaths):
            fail(f"path count {len(ppaths)} vs {len(rpaths)}")
        for i, ((pa, pf), (ra, rf)) in enumerate(zip(ppaths, rpaths)):
            if pf != rf:
                fail(f"path {i} filled {pf} vs {rf}")
            if pa.shape != ra.shape:
                fail(f"path {i} vertices {len(pa)} vs {len(ra)}")
                continue
            pa = np.ascontiguousarray(pa, dtype="<f8")
            ra = np.ascontiguousarray(ra, dtype="<f8")
            eq = pa.view(np.uint64) == ra.view(np.uint64)
            res["coords"] += eq.size
            res["ident"] += int(eq.sum())
            if not eq.all():
                d = np.abs(pa - ra)
                d = d[~np.isnan(d)]
                res["max_abs"] = max(res["max_abs"], float(d.max()) if d.size else float("nan"))
                fail(f"path {i}: {int((~eq).sum())} coords differ")
    return res


def check_schema(kind, mid, inst, rschema) -> list[str]:
    """Rust field declarations vs the Python model."""
    import typing
    errs = []
    rf = rschema.get(f"{kind}:{mid}", [])
    pf = inst.Params.model_fields
    if [f["name"] for f in rf] != list(pf):
        return [f"fields {[f['name'] for f in rf]} vs {list(pf)}"]
    for spec in rf:
        f = pf[spec["name"]]
        dflt = f.default if f.default_factory is None else f.default_factory()
        try:
            pd = json.loads(json.dumps(dflt, default=lambda o: o.model_dump(mode="json")))
        except TypeError:
            pd = repr(dflt)
        # type too: an int default on a float field must be declared as one
        # (it prints differently), see params.rs `float_int_default`
        if pd != spec["default"] or type(pd) is not type(spec["default"]):
            errs.append(f"{spec['name']}: default {pd!r} vs {spec['default']!r}")
        for attr in ("ge", "le", "gt", "lt"):
            pv = None
            for m in f.metadata:
                if getattr(m, attr, None) is not None:
                    pv = getattr(m, attr)
            if (pv is None) != (spec[attr] is None) or (pv is not None and float(pv) != spec[attr]):
                errs.append(f"{spec['name']}: {attr} {pv} vs {spec[attr]}")
        if spec["type"] == "literal":
            opts = list(typing.get_args(f.annotation))
            if opts != spec["choices"]:
                errs.append(f"{spec['name']}: choices {opts} vs {spec['choices']}")
    return errs


def run_module(kind, mid, real=True, verbose=False) -> dict:
    inst = py_module(kind, mid)
    rschema = rust_schema()
    row = {"id": mid, "kind": kind, "cases": 0, "pass": 0, "raise_both": 0, "coords": 0,
           "max_abs": 0.0, "fails": [], "schema": check_schema(kind, mid, inst, rschema)}
    # params Python rejects must be rejected by the port too
    for bad in cases.invalid_params(inst.Params):
        st_py, _ = run_python(kind, inst, bad, paths=[([(0.0, 0.0), (1.0, 1.0)], False)], ctx=cases.CTX_ZERO)
        st_rs, *_ = run_rust(kind, mid, bad, paths=[([(0.0, 0.0), (1.0, 1.0)], False)], ctx=cases.CTX_ZERO)
        if st_py == "raise" and st_rs != "raise":
            row["fails"].append(f"accepted invalid params {bad}")

    grid = cases.params_grid(inst.Params, mid)
    if kind == "effect":
        jobs = []
        for inp in cases.effect_inputs(mid, real=real):
            settings = [("stored", inp["stored"])] if "stored" in inp else []
            settings += grid if "stored" not in inp else [("defaults", {})]
            if mid in cases.IMAGE_EFFECTS and "stored" not in inp:
                # image effects: the grid over each image base (no image = a pass-through)
                for blabel, base, adir in cases.image_bases(mid):
                    for sname, params in settings:
                        jobs.append((f"{inp['label']} / {blabel}", sname, {**base, **params}, inp["paths"],
                                     inp["ctx"], adir))
                for xlabel, params, adir in cases.image_extras(mid):
                    jobs.append((f"{inp['label']} / {xlabel}", "extra", params, inp["paths"], inp["ctx"], adir))
                continue
            for sname, params in settings:
                jobs.append((inp["label"], sname, params, inp["paths"], inp["ctx"], ""))
    else:
        if mid in cases.IMAGE_SOURCES:
            # image generators: each base names an asset in a folder of assets
            jobs = [(blabel, sname, {**base, **params}, None, None, adir)
                    for blabel, base, adir in cases.image_bases(mid) for sname, params in grid]
            jobs += [(label, "extra", params, None, None, adir) for label, params, adir in cases.image_extras(mid)]
            if real:
                jobs += [(label, sname, params, None, None, adir)
                         for label, sname, params, adir in cases.stored_image_params(mid)]
        else:
            bl = cases.bases(mid) or [("-", {})]
            jobs = [(blabel, sname, {**base, **params}, None, None, "")
                    for blabel, base in bl for sname, params in grid]
            if real:
                jobs += [(label, "stored", params, None, None, "")
                         for label, params in cases.stored_source_params(mid)]
    for label, sname, params, paths, ctx, adir in jobs:
        row["cases"] += 1
        st_py, py = run_python(kind, inst, params, paths, ctx, assets=adir)
        st_rs, rs, _ = run_rust(kind, mid, params, paths, ctx, assets=adir)
        if st_py == "raise" or st_rs == "raise":
            if st_py == st_rs:
                row["pass"] += 1
                row["raise_both"] += 1
            else:
                row["fails"].append(f"[{label} / {sname}] python {st_py}: {py if st_py == 'raise' else ''}"
                                    f" | rust {st_rs}: {rs if st_rs == 'raise' else ''}")
            continue
        if mid in cases.APPROXIMATE:  # judged on rsgen_sheets.py, not by bits
            row["pass"] += 1
            row["approx"] = True
            continue
        c = compare(py, rs)
        row["coords"] += c["coords"]
        row["max_abs"] = max(row["max_abs"], c["max_abs"])
        if c["ok"]:
            row["pass"] += 1
        else:
            row["fails"].append(f"[{label} / {sname}] {c['why']}")
        if verbose:
            print(f"    {label:28s} {sname:18s} {'ok' if c['ok'] else 'FAIL ' + c['why']}", flush=True)
    return row


def main(argv) -> int:
    if "--fast" in argv:
        import fast
        return fast.main([a for a in argv if a != "--fast"])
    if "--svg" in argv:
        import project
        return project.svg_main([a for a in argv if a != "--svg"])
    if "--tweens" in argv:
        import project
        return project.tween_main([a for a in argv if a != "--tweens"])
    if "--project" in argv:
        import project
        return project.project_main([a for a in argv if a != "--project"])
    if "--compose" in argv:
        import compose
        return compose.main([a for a in argv if a != "--compose"])
    if "--poly" in argv:
        import poly
        return poly.main([a for a in argv if a != "--poly"])
    if "--image" in argv:
        import image
        return image.main([a for a in argv if a != "--image"])
    real = "--no-real" not in argv
    verbose = "-v" in argv
    only = [a for a in argv if not a.startswith("-")]
    build()
    common.load_modules()
    mods = [(k, m) for k, m in rust_modules() if not only or m in only]
    print(f"{'module':18s} {'kind':7s} {'cases':>5s} {'pass':>5s} {'raised':>6s} {'coords':>10s}  "
          f"{'result':16s} schema")
    rows, bad = [], 0
    for kind, mid in mods:
        t0 = time.perf_counter()
        row = run_module(kind, mid, real=real, verbose=verbose)
        ok = not row["fails"] and not row["schema"] and row["pass"] == row["cases"]
        bad += not ok
        result = ("same kind (sheet)" if row.get("approx") else "bit-identical") if ok \
            else f"FAIL max {row['max_abs']:.1e}"
        print(f"{mid:18s} {kind:7s} {row['cases']:5d} {row['pass']:5d} {row['raise_both']:6d} "
              f"{row['coords']:10d}  {result:16s} {'ok' if not row['schema'] else '; '.join(row['schema'])}"
              f"   ({time.perf_counter() - t0:.0f}s)", flush=True)
        for f in row["fails"][:8]:
            print(f"      {f}")
        rows.append(row)
    pj = common.SCRATCH / "parity.json"
    if only and pj.exists():  # a subset run updates its rows, keeping the others
        done = {(r["kind"], r["id"]) for r in rows}
        rows = [r for r in json.loads(pj.read_text()) if (r["kind"], r["id"]) not in done] + rows
    pj.write_text(json.dumps(rows, indent=1))
    approx = sum(1 for r in rows if r.get("approx"))
    print(f"{bad} module(s) FAILED" if bad else "ALL BIT-IDENTICAL" if not approx
          else f"ALL PASS ({approx} same-kind module(s), judged on rsgen_sheets.py)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
