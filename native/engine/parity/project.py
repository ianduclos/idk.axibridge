"""Project-folder parity: the engine loads and resolves a project folder alone.

    .venv/bin/python native/engine/parity/parity.py --svg [-v]       # the SVG reader
    .venv/bin/python native/engine/parity/parity.py --project [-v] [NAME ...]

--svg: every SVG under `sources/` of every folder in ~/AxidrawProjects
(recovery snapshots included; files are copied to scratch first), read by
`svg_io.doc_from_svg` and by `axengine svg`, compared layer by layer as raw
f64 bits; plus synthetic snapshots written by `project_io.snapshot_svg`
(random sizes, so the viewBox scale and its xMidYMid translation take every
rounding path; negative coordinates, one-point paths, closed filled and
unfilled rings, empty layers, tiny and large values). A file the Rust reader
refuses is counted as refused, never as identical.

--project: for every non-snapshot real project, a scratch COPY is loaded by
Python (`project_io.load_project` into a fresh Session, as `capture.py`
does) and resolved with `Session.resolved()`; Rust runs
`axengine resolve <copy> --out ... --sources ...` on the folder alone.
Compared: the loaded source geometry of every layer, then every resolved
layer, bit for bit. Times: Python load + cold resolve (fresh session, fresh
asset store), min of 3; Rust load + resolve, min of 3, one process.
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import json
import random
import shutil
import subprocess
import sys
import time

import numpy as np

SCR = common.SCRATCH / "project"
SCR.mkdir(parents=True, exist_ok=True)


def decode_layers(buf: bytes):
    import compose
    return compose.decode(buf)


def compare_paths(want, got) -> str | None:
    """want: [model Path]; got: [(ndarray, filled)]"""
    if len(want) != len(got):
        return f"{len(want)} paths vs {len(got)}"
    for i, (p, (arr, filled)) in enumerate(zip(want, got)):
        w = np.asarray(p.points, dtype="<f8").reshape(-1, 2)
        if bool(p.filled) != filled:
            return f"path {i}: filled {p.filled} vs {filled}"
        if w.shape != arr.shape:
            return f"path {i}: {len(w)} points vs {len(arr)}"
        if w.tobytes() != arr.tobytes():
            return f"path {i}: coordinates differ (max {float(np.max(np.abs(w - arr))):.3g} mm)"
    return None


# --- the SVG reader -------------------------------------------------------------

def rust_svg(path) -> tuple[dict | None, str | None]:
    out = SCR / "svg-out.bin"
    if out.exists():
        out.unlink()
    r = subprocess.run([str(common.BIN), "svg", str(path), str(out)], capture_output=True, text=True)
    if r.returncode:
        return None, r.stderr.strip()[:200]
    info = json.loads(r.stdout.strip().splitlines()[-1])
    if "err" in info:
        return None, info["err"]
    return decode_layers(out.read_bytes()), None


def check_svg(path, verbose, label) -> str:
    """-> 'ok' | 'refused' | 'diff' | 'both-raise'"""
    from axibridge.svg_io import doc_from_svg
    text = path.read_text()
    try:
        doc = doc_from_svg(text, 0.1, source=path.name)
        py = {str(l.id): l.paths for l in doc.layers}
    except Exception as e:  # noqa: BLE001
        py = e
    rs, why = rust_svg(path)
    if isinstance(py, Exception):
        if rs is None:
            return "both-raise"
        print(f"  DIFF {label}: python raised {py!r}, rust read it")
        return "diff"
    if rs is None:
        if verbose:
            print(f"  refused {label}: {why}")
        return "refused"
    if list(py) != list(rs):
        print(f"  DIFF {label}: layer ids {list(py)} vs {list(rs)}")
        return "diff"
    for lid in py:
        d = compare_paths(py[lid], rs[lid])
        if d:
            print(f"  DIFF {label} layer {lid}: {d}")
            return "diff"
    return "ok"


def synthetic_snapshots(n=300):
    from axibridge.model import Path
    from axibridge.project_io import snapshot_svg
    rng = random.Random(9177)
    out = []
    for k in range(n):
        scale = rng.choice([1.0, 10.0, 300.0, 0.01, 1e-6, 1234.5678])
        paths = []
        for _ in range(rng.choice([0, 1, 3, 20])):
            m = rng.choice([1, 2, 3, 4, 7, 50])
            pts = [(rng.uniform(-0.2, 1.0) * scale, rng.uniform(-0.2, 1.0) * scale) for _ in range(m)]
            if rng.random() < 0.3:
                pts = [(round(x, rng.choice([0, 2, 6])), round(y, 3)) for x, y in pts]
            closed = m >= 3 and rng.random() < 0.4
            if closed:
                pts.append(pts[0])
            paths.append(Path(points=pts, filled=closed and rng.random() < 0.6))
        if rng.random() < 0.2 and paths:
            paths.append(Path(points=[(-0.0, 0.0), (1e-300, 5e-324), (2.5, -0.0)]))
        f = SCR / f"syn-{k}.svg"
        f.write_text(snapshot_svg(paths))
        out.append(f)
    return out


def svg_main(argv) -> int:
    verbose = "-v" in argv
    subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=common.ENGINE, check=True)
    dst_root = SCR / "svg-real"
    if dst_root.exists():
        shutil.rmtree(dst_root)
    files = []
    for proj in sorted(p for p in common.PROJECTS_SRC.iterdir() if (p / "sources").is_dir()):
        for f in sorted((proj / "sources").glob("*.svg")):
            d = dst_root / proj.name
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, d / f.name)
            files.append((f"{proj.name}/{f.name}", d / f.name))
    counts = {"ok": 0, "refused": 0, "diff": 0, "both-raise": 0}
    for label, f in files:
        counts[check_svg(f, verbose, label)] += 1
    print(f"real SVGs ({len(files)} files): {counts}")
    syn = {"ok": 0, "refused": 0, "diff": 0, "both-raise": 0}
    for f in synthetic_snapshots():
        syn[check_svg(f, verbose, f.name)] += 1
    print(f"synthetic snapshots ({sum(syn.values())}): {syn}")
    return 1 if (counts["diff"] or syn["diff"] or syn["refused"]) else 0


# --- whole projects from the folder -----------------------------------------------

def py_load_resolve(copy, master_t=None):
    """-> (loaded geometry, resolved, seconds)"""
    from axibridge import project_io
    from axibridge.assets import asset_store
    from axibridge.session import Session
    t0 = time.perf_counter()
    project, geometry, svg, assets, staging, _h = project_io.load_project(copy)
    s = Session()
    s.project = project
    s.project_dir = None          # never let anything save back
    s.source_geometry = geometry
    s.svg_files = svg
    s.staging_documents = staging
    asset_store.replace_all(assets)
    common._assets_loaded[0] = None
    loaded = {k: list(v) for k, v in geometry.items()}
    res = s.resolved(master_t=master_t)
    return loaded, res, time.perf_counter() - t0


def rust_resolve(copy, iters=3, t=None):
    out, src = SCR / "resolved.bin", SCR / "sources.bin"
    for f in (out, src):
        if f.exists():
            f.unlink()
    r = subprocess.run([str(common.BIN), "resolve", str(copy), "--out", str(out), "--sources", str(src),
                        "--iters", str(iters)] + ([] if t is None else ["--t", repr(t)]),
                       capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    srcs = decode_layers(src.read_bytes()) if src.exists() else None
    if r.returncode == 3 and last.startswith("unsupported:"):
        return {"unsupported": last.split(":", 1)[1].strip()}, srcs, None
    if r.returncode:
        return None, srcs, r.stderr.strip()[:300]
    return json.loads(last), srcs, decode_layers(out.read_bytes())


def project_main(argv) -> int:
    """`--t=T1,T2` also compares every project at those master t values
    (`Session.resolved(master_t=T)` vs `axengine resolve --t T`)."""
    ts = [None]
    for a in argv:
        if a.startswith("--t="):
            ts += [float(x) for x in a[4:].split(",")]
    if len(ts) > 1:
        bad = 0
        for t in ts[1:]:
            print(f"master t = {t}")
            bad += project_main_at([a for a in argv if not a.startswith("--t=")], t)
        return 1 if bad else 0
    return project_main_at(argv, None)


def project_main_at(argv, master_t) -> int:
    verbose = "-v" in argv
    only = [a for a in argv if not a.startswith("-")]
    common.load_modules()
    subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=common.ENGINE, check=True)
    full, blocked, differ, failed, rows = [], [], [], [], []
    src_ok = src_layers = 0
    for f in common.project_files():
        src_dir = f.parent
        name = str(src_dir.relative_to(common.PROJECTS_SRC))
        if only and not any(o in name for o in only):
            continue
        copy = common.copy_project(src_dir)
        try:
            best = float("inf")
            for _ in range(3 if master_t is None else 1):
                loaded, res, dt = py_load_resolve(copy, master_t)
                best = min(best, dt)
        except Exception as e:  # noqa: BLE001
            failed.append(name)
            print(f"  FAIL {name}: python raised {type(e).__name__}: {str(e)[:120]}")
            continue
        info, srcs, rs = rust_resolve(copy, iters=3 if master_t is None else 1, t=master_t)
        # 1. source geometry per layer
        src_why = None
        if srcs is None:
            src_why = "no sources written"
        else:
            for lid, paths in loaded.items():
                if lid not in srcs:
                    if paths:
                        src_why = f"layer {lid}: not read"
                        break
                    continue
                src_layers += 1
                d = compare_paths(paths, srcs[lid])
                if d:
                    src_why = f"layer {lid} source: {d}"
                    break
                src_ok += 1
        if src_why:
            differ.append(name)
            print(f"  DIFF {name}: {src_why}")
            continue
        if info is None:
            failed.append(name)
            print(f"  FAIL {name}: rust: {rs}")
            continue
        if "unsupported" in info:
            blocked.append((name, info["unsupported"]))
            print(f"  blocked {name}: {info['unsupported']}  [sources identical]")
            continue
        import compose
        why = compose.compare(res, rs)
        if why:
            differ.append(name)
            print(f"  DIFF {name}: {why}")
            continue
        npts = sum(len(p.points) for ps in res.values() for p in ps)
        rows.append((name, len(loaded), npts, best, info["total_s"], info["load_s"]))
        full.append(name)
        if verbose:
            print(f"  ok {name}")
    print(f"\nsource layers identical: {src_ok} of {src_layers} read")
    print(f"real projects from the folder alone: {len(full)} identical; {len(blocked)} blocked; "
          f"{len(differ)} differ; {len(failed)} failed")
    if rows:
        print("\n| project | layers | resolved points | Python load + resolve | Rust load + resolve (load) | speedup |"
              "\n|---|---|---|---|---|---|")
        for name, nl, npts, pt, rt, rl in sorted(rows, key=lambda r: r[3]):
            print(f"| {name} | {nl} | {npts:,} | {pt * 1e3:.1f} ms | {rt * 1e3:.2f} ms ({rl * 1e3:.2f}) | {pt / rt:.0f}x |")
    return 1 if (differ or failed) else 0


# --- synthetic tween projects ---------------------------------------------------------

TWEEN_GENS = ["polygon", "grid", "lissajous", "rectangle", "flowfield", "grammar", "two_hands"]


def _perturb(rng, Params, base):
    """A random variation of a generator's params within its bounds."""
    import cases
    out = dict(base)
    for name, field in Params.model_fields.items():
        v = base.get(name, field.default)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or rng.random() < 0.4:
            continue
        lo, hi = cases._bounds(field)
        if isinstance(v, int) and field.annotation is int:
            nv = v + rng.choice([-1, 1, 2])
        else:
            nv = float(v) * rng.uniform(0.8, 1.2) + rng.choice([0.0, 0.5])
            if rng.random() < 0.2:
                nv = int(round(nv))   # a whole number stored as an int
        if lo is not None:
            nv = max(lo, nv)
        if hi is not None:
            nv = min(hi, nv)
        if name in ("points_per_turn", "width", "height", "cells_x", "cells_y", "rounds", "iterations"):
            nv = min(nv, v + 2) if isinstance(v, int) else nv
        out[name] = nv
    return out


def synthetic_tween_projects(n=40):
    """(name, project dict, geometry) for tween layers over every route."""
    import math
    from axibridge.gencache import generate_cached
    from axibridge.registry import get_source
    rng = random.Random(51515)
    projects = []
    for k in range(n):
        layers, geo = [], {}

        def add(lid, **kw):
            lay = {"id": lid, "name": kw.pop("name", lid), "visible": kw.pop("visible", False), **kw}
            layers.append(lay)
            return lay

        def tf(rot=0.0, sc=1.0, e=0.0, f=0.0, shear=0.0):
            return {"a": sc * math.cos(rot), "b": sc * math.sin(rot), "c": sc * (shear * math.cos(rot)) - sc * math.sin(rot),
                    "d": sc * (shear * math.sin(rot)) + sc * math.cos(rot), "e": e, "f": f}

        def effects():
            return rng.choice([[], [], [{"effect": "coherent_jitter", "params": {"amplitude": rng.uniform(0.2, 2.0)}}],
                               [{"effect": "freehand", "params": {"amplitude": rng.uniform(0.1, 0.6), "seed": rng.choice([0, 3, 7])}},
                                {"effect": "smoothen", "params": {}, "enabled": rng.random() < 0.5}],
                               [{"effect": "perspective", "params": {}}]])

        gen = rng.choice(TWEEN_GENS)
        src = get_source(gen)
        base = src.Params().model_dump()
        nkeys = rng.choice([2, 2, 2, 3, 4])
        keys = []
        route = rng.choice(["param", "param", "structural", "mixed"])
        fx0 = effects()
        for i in range(nkeys):
            lid = f"k{k}x{i}"
            if route == "param" or (route == "mixed" and i % 2 == 0):
                params = _perturb(rng, src.Params, base)
                g = gen
            else:
                g = rng.choice(TWEEN_GENS)
                params = _perturb(rng, get_source(g).Params, get_source(g).Params().model_dump())
            doc = generate_cached(get_source(g), params)
            paths = [p for lyr in doc.layers for p in lyr.paths]
            if route == "structural" and i > 0:
                # baked copy of key 0 with moved points (same structure)
                g, params = None, None
                paths = [type(p)(points=[(x + rng.uniform(-3, 3), y + rng.uniform(-3, 3)) for x, y in p.points],
                                 filled=p.filled if rng.random() < 0.7 else not p.filled) for p in geo[keys[0]]]
            source = ({"type": "generator", "generator": g, "params": params} if g else {"type": "baked"})
            rot = rng.choice([0.0, 0.4, -2.9, 3.0, 1.2])
            lay = add(lid, source=source, transform=tf(rot, rng.choice([1.0, 0.7, 1.3]), rng.uniform(-20, 40),
                                                       rng.uniform(-10, 30), rng.choice([0.0, 0.0, 0.2])),
                      effects=fx0 if rng.random() < 0.6 else effects())
            if rng.random() < 0.2:
                lay["effect_seed"] = rng.randrange(2 ** 32)
            if g == "grammar" and rng.random() < 0.6:
                # grammar declares a time axis (iterations): offsets fold into it
                lay["frame_offset"] = rng.choice([0.25, -0.4, 0.9])
                lay["frame_follow"] = rng.random() < 0.5
            geo[lid] = paths
            keys.append(lid)
        tp = {"a": keys[0], "b": keys[-1], "t": rng.choice([0.0, 0.25, 0.5, 0.5, 0.71, 1.0, 1]),
              "sweep": rng.choice([1, 1, 1, 3, 6]), "follow_master": rng.random() < 0.6,
              "time_curve": rng.choice(["linear", "cosine", "cosine_pingpong"]),
              "window_from": rng.choice([0.0, 0.0, 0.2]), "window_to": rng.choice([1.0, 1.0, 0.8, 0.2])}
        if nkeys > 2 or rng.random() < 0.2:
            tp["keys"] = keys
        tw = add(f"T{k}", source={"type": "tween", "params": tp}, visible=True,
                 transform=tf(0.0, 1.0, rng.choice([0.0, 5.0]), 0.0), effects=rng.choice([[], [], effects()]),
                 occluder=rng.random() < 0.3, pen_id=rng.choice([None, "fine"]))
        geo[tw["id"]] = []
        if rng.random() < 0.3 and route != "structural":
            # a nested sweep between this tween and a second one over the same generator
            a2 = add(f"k{k}y0", source={"type": "generator", "generator": gen, "params": _perturb(rng, src.Params, base)})
            b2 = add(f"k{k}y1", source={"type": "generator", "generator": gen, "params": _perturb(rng, src.Params, base)})
            for l2 in (a2, b2):
                d2 = generate_cached(src, l2["source"]["params"])
                geo[l2["id"]] = [p for lyr in d2.layers for p in lyr.paths]
            t2 = add(f"U{k}", source={"type": "tween", "params": {"a": a2["id"], "b": b2["id"], "t": 0.3,
                                                                    "follow_master": True}})
            geo[t2["id"]] = []
            n2 = add(f"N{k}", source={"type": "tween", "params": {"a": tw["id"], "b": t2["id"], "t": 0.6,
                                                                    "sweep": rng.choice([1, 3])}}, visible=True)
            geo[n2["id"]] = []
        # a plain layer underneath, to be occluded
        add(f"P{k}", source={"type": "generator", "generator": "rectangle", "params": {}}, visible=True)
        geo[f"P{k}"] = [p for lyr in generate_cached(get_source("rectangle"), {}).layers for p in lyr.paths]
        layers.reverse()  # the tweens above their endpoints
        pj = {"name": f"tween-syn-{k}", "layers": layers,
              "pens_used": {"fine": {"id": "fine", "name": "fine", "line_diameter_mm": 0.15}}}
        projects.append((f"tween-syn-{k}", pj, geo))
    return projects


def _geometry_params(rng, gen, shape):
    """A pen / drawing / brush / shape params dict over a structure `shape` (counts per stroke), points at random."""
    def pt3(i):
        return [rng.uniform(20, 280), rng.uniform(20, 200), round(i * 0.04, 3)]

    def anchor():
        a = {"x": rng.uniform(20, 280), "y": rng.uniform(20, 200)}
        r = rng.random()
        if r < 0.4:
            a["out_handle"] = [rng.uniform(-15, 15), rng.uniform(-15, 15)]
            a["in_handle"] = [rng.uniform(-15, 15), rng.uniform(-15, 15)]
        elif r < 0.6:
            a["out_handle"] = [rng.uniform(-15, 15), rng.uniform(-15, 15)]
        if rng.random() < 0.3:
            a["join"] = rng.choice(["corner", "smooth", "symmetric"])
        return a

    if gen == "drawing":
        return {"strokes": [[pt3(i) for i in range(n)] for n in shape],
                "render": rng.choice(["centerline", "centerline", "velocity_tube"]), "smooth": rng.choice([0, 1, 2])}
    if gen == "pen":
        return {"subpaths": [{"anchors": [anchor() for _ in range(n)], "closed": rng.random() < 0.5,
                              **({"filled": rng.random() < 0.5} if rng.random() < 0.3 else {})} for n in shape]}
    if gen == "brush":
        return {"strokes": [{"points": [pt3(i) for i in range(n)], "radius": rng.uniform(2, 9),
                             **({"mode": "erase"} if k and rng.random() < 0.3 else {})} for k, n in enumerate(shape)]}
    ops = []
    for k, n in enumerate(shape):
        mode = "subtract" if k and rng.random() < 0.3 else "add"
        if k % 2 == 0:
            ops.append({"kind": "brush", "mode": mode, "points": [pt3(i) for i in range(n)], "radius": rng.uniform(3, 9)})
        else:
            ops.append({"kind": "pen", "mode": mode, "anchors": [anchor() for _ in range(max(3, n))], "closed": True})
    return {"ops": ops}


def _moved(rng, gen, base):
    """`base` with every point and handle moved (the same structure: what Animate and Add key make, then edited);
    now and then a handle dropped or grown, or an editing-intent key added on one side only."""
    import copy
    p = copy.deepcopy(base)

    def mv3(q):
        return [q[0] + rng.uniform(-12, 12), q[1] + rng.uniform(-12, 12), q[2]]

    def mva(a):
        a["x"] += rng.uniform(-12, 12)
        a["y"] += rng.uniform(-12, 12)
        for h in ("in_handle", "out_handle"):
            if h in a and rng.random() < 0.15:
                a[h] = None  # a curve that retracts into a corner
            elif h in a and a[h] is not None:
                a[h] = [a[h][0] + rng.uniform(-5, 5), a[h][1] + rng.uniform(-5, 5)]
            elif rng.random() < 0.15:
                a[h] = [rng.uniform(-9, 9), rng.uniform(-9, 9)]  # a corner that grows a curve
        if rng.random() < 0.1:
            a["join"] = "smooth"

    if gen == "drawing":
        p["strokes"] = [[mv3(q) for q in s] for s in p["strokes"]]
    elif gen == "pen":
        for sp in p["subpaths"]:
            for a in sp["anchors"]:
                mva(a)
            if rng.random() < 0.1:
                sp["kind"] = "curvature"
    elif gen == "brush":
        for st in p["strokes"]:
            st["points"] = [mv3(q) for q in st["points"]]
            st["radius"] = min(50.0, max(0.3, st["radius"] * rng.uniform(0.7, 1.4)))
    else:
        for op in p["ops"]:
            if op["kind"] == "brush":
                op["points"] = [mv3(q) for q in op["points"]]
            else:
                for a in op["anchors"]:
                    mva(a)
    return p


GEOMETRY_GENS = ["drawing", "pen", "brush", "shape"]


def synthetic_geometry_tween_projects(n=24):
    """(name, project dict, geometry) for tweens whose keys are captured geometry (pen, drawing, brush, shape):
    `_blend_geometry`'s morph when the keys share a structure, its stepped value when they do not, in pairs, chains,
    sweeps and a nested tween."""
    from axibridge.gencache import generate_cached
    from axibridge.registry import get_source
    rng = random.Random(70707)
    projects = []
    for k in range(n):
        gen = GEOMETRY_GENS[k % len(GEOMETRY_GENS)]
        src = get_source(gen)
        layers, geo = [], {}

        def add(lid, **kw):
            lay = {"id": lid, "name": kw.pop("name", lid), "visible": kw.pop("visible", False), **kw}
            layers.append(lay)
            return lay

        def key(lid, params):
            doc = generate_cached(src, params)
            geo[lid] = [p for lyr in doc.layers for p in lyr.paths]
            return add(lid, source={"type": "generator", "generator": gen, "params": params},
                       transform={"a": 1.0, "b": 0.0, "c": 0.0, "d": 1.0, "e": rng.choice([0.0, 0.0, 6.0]), "f": 0.0})

        shape = [rng.randint(2, 9) for _ in range(rng.randint(1, 3))]
        base = _geometry_params(rng, gen, shape)
        nkeys = rng.choice([2, 2, 3, 3, 4])
        keys = []
        for i in range(nkeys):
            if i == 0:
                params = base
            elif rng.random() < 0.15:
                # a key of another structure: the field steps at t = 0.5
                params = _geometry_params(rng, gen, [rng.randint(2, 9) for _ in range(rng.randint(1, 3))])
            else:
                params = _moved(rng, gen, base)
            keys.append(key(f"g{k}x{i}", params)["id"])
        tp = {"a": keys[0], "b": keys[-1], "t": rng.choice([0.0, 0.3, 0.5, 0.71, 1.0]),
              "sweep": rng.choice([1, 1, 1, 3]), "follow_master": rng.random() < 0.7,
              "time_curve": rng.choice(["linear", "linear", "cosine", "cosine_pingpong"])}
        if nkeys > 2 or rng.random() < 0.3:
            tp["keys"] = keys
        tw = add(f"G{k}", source={"type": "tween", "params": tp}, visible=True,
                 effects=rng.choice([[], [], [{"effect": "coherent_jitter", "params": {"amplitude": 0.5}}]]))
        geo[tw["id"]] = []
        if k % 6 == 5:
            # a sweep between this tween and a second one over the same generator (the nested reduction steps)
            b0 = key(f"g{k}y0", _moved(rng, gen, base))
            b1 = key(f"g{k}y1", _moved(rng, gen, base))
            t2 = add(f"H{k}", source={"type": "tween", "params": {"a": b0["id"], "b": b1["id"], "t": 0.3,
                                                                    "follow_master": True}})
            geo[t2["id"]] = []
            n2 = add(f"M{k}", source={"type": "tween", "params": {"a": tw["id"], "b": t2["id"], "t": 0.6,
                                                                    "sweep": rng.choice([1, 3])}}, visible=True)
            geo[n2["id"]] = []
        layers.reverse()
        projects.append((f"tween-geo-{k}-{gen}", {"name": f"tween-geo-{k}", "layers": layers}, geo))
    return projects


def tween_main(argv) -> int:
    from axibridge import project_io
    from axibridge.compose import Project
    verbose = "-v" in argv
    common.load_modules()
    subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=common.ENGINE, check=True)
    root = SCR / "tween-projects"
    if root.exists():
        shutil.rmtree(root)
    ok = bad = blocked = nonempty = 0
    # --geometry: only the captured-geometry tweens (pen, drawing, brush, shape)
    every = ([] if "--geometry" in argv else synthetic_tween_projects()) + synthetic_geometry_tween_projects()
    for name, pj, geo in every:
        d = root / name
        project = Project.model_validate(pj)
        project_io.save_project(project, geo, {}, d)
        for mt in (None, 0.0, 0.37, 1.0):
            try:
                from axibridge.assets import asset_store
                from axibridge.session import Session
                p2, g2, svg, assets, staging, _h = project_io.load_project(d)
                s = Session()
                s.project, s.project_dir, s.source_geometry, s.svg_files = p2, None, g2, svg
                asset_store.replace_all(assets)
                res = s.resolved(master_t=mt)
            except Exception as e:  # noqa: BLE001
                print(f"  FAIL {name} t={mt}: python raised {e!r}"[:200])
                bad += 1
                continue
            info, _srcs, rs = rust_resolve(d, iters=1, t=mt)
            if info is None:
                bad += 1
                print(f"  FAIL {name} t={mt}: rust: {rs}")
                continue
            if "unsupported" in info:
                blocked += 1
                if verbose:
                    print(f"  blocked {name} t={mt}: {info['unsupported']}")
                continue
            import compose
            why = compose.compare(res, rs)
            if why:
                bad += 1
                print(f"  DIFF {name} t={mt}: {why}")
                continue
            ok += 1
            if any(res[l.id] for l in p2.layers if l.source.type == "tween" and l.id in res):
                nonempty += 1
            if verbose:
                print(f"  ok {name} t={mt}")
    print(f"synthetic tween projects x master t: {ok} identical ({nonempty} with drawn tween geometry), "
          f"{blocked} unsupported, {bad} differ/fail")
    return 1 if bad else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(svg_main(a) if "--svg" in a else tween_main(a) if "--tweens" in a else project_main(a))
