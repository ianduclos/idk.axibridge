"""The fast marching experiment (RESULTS-rsfm.md): Rust fast marching that does
NOT try to be bit-identical, measured against the Python reference.

    .venv/bin/python native/engine/parity/rsfm.py            # everything (~7 min)
    .venv/bin/python native/engine/parity/rsfm.py sheets     # the 8 contact sheets + per-case numbers
    .venv/bin/python native/engine/parity/rsfm.py fields     # travel-time fields on the same speed
    .venv/bin/python native/engine/parity/rsfm.py bench      # time over sizes (pure Python solver too)

Python runs the modules as the app does (scikit-fmm when importable, the venv has it; the
pure-Python heap solver is the tested reference and is timed and compared separately).
Rust runs through `axengine run` with `AXENGINE_RSFM=1` (the default; `common.py` turns it off for
the bit-identical harnesses, so it is set explicitly here). Inputs are 8 procedural images made from seeds 0..7 (two
with soft alpha), written to the scratch dir; nothing from ~/AxidrawProjects is read.

Writes `parity/sheets-rsfm/<module>-<set>.png` (rows of seed pairs: Python left, Rust right)
and `parity/sheets-rsfm/results.json` (every number in RESULTS-rsfm.md).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path as P

if not os.environ.get("AXENGINE_SCRATCH"):
    os.environ["AXENGINE_SCRATCH"] = str(P.home() / "Library" / "Caches" / "axengine-parity" / "rsfm")

import common  # noqa: E402  (before any axibridge import)
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

OUT = common.ENGINE / "parity" / "sheets-rsfm"
ASSETS = common.SCRATCH / "assets"
PAPER = (0xFF, 0xFC, 0xF0)   # flexoki paper
INK = (0x10, 0x0F, 0x0F)     # flexoki black
TX2 = (0x6F, 0x6E, 0x69)     # flexoki 600
RED = (0xAF, 0x30, 0x29)     # flexoki red-600
SEEDS = range(8)

TOPO = [
    ("A", "defaults", {}),
    ("B", "seed (0.2, 0.75), 120 lines, smoothing 1.5, offset 0.05",
     {"seed_x": 0.2, "seed_y": 0.75, "line_count": 120, "smoothing": 1.5, "speed_offset": 0.05}),
    ("C", "invert, offset 0.5, 300 lines", {"invert": True, "speed_offset": 0.5, "line_count": 300}),
    ("D", "resolution 0.5, 80 lines, contrast 40", {"resolution": 0.5, "line_count": 80, "contrast": 40}),
]
CONTOURS = [
    ("A", "defaults (top edge, boundary threading)", {}),
    ("B", "left edge, ratio 20, threading off",
     {"source_edge": "left", "max_speed_ratio": 20, "threading": "off"}),
    ("C", "bottom edge, field smoothing 2, 120 lines, max join 10",
     {"source_edge": "bottom", "field_smoothing": 2.0, "line_count": 120, "max_join": 10}),
    ("D", "right edge, resolution 1.5, ratio 200, no smoothing",
     {"source_edge": "right", "resolution": 1.5, "max_speed_ratio": 200, "smoothing": 0}),
]
MODULES = [("fast_marching_topo", TOPO), ("fast_marching_contours", CONTOURS)]


# --- inputs ----------------------------------------------------------------------

def make_assets() -> None:
    """8 procedural images: smooth noise, dark discs, a bright band, a gradient;
    even seeds portrait 600x800, odd landscape 800x600; seeds 3 and 6 RGBA with a
    soft elliptical alpha (clipping)."""
    ASSETS.mkdir(parents=True, exist_ok=True)
    for s in SEEDS:
        f = ASSETS / f"seed{s}.png"
        if f.exists():
            continue
        rng = np.random.default_rng(1000 + s)
        w, h = (600, 800) if s % 2 == 0 else (800, 600)
        coarse = (rng.random((9, 7)) * 255).astype(np.uint8)
        noise = np.asarray(Image.fromarray(coarse).resize((w, h), Image.BICUBIC), dtype=float) / 255.0
        fine = (rng.random((40, 30)) * 255).astype(np.uint8)
        noise = 0.75 * noise + 0.25 * np.asarray(Image.fromarray(fine).resize((w, h), Image.BICUBIC), dtype=float) / 255.0
        yy, xx = np.mgrid[0:h, 0:w].astype(float)
        img = 0.35 + 0.5 * noise + 0.15 * (xx / w if s % 3 else yy / h)
        for _ in range(rng.integers(3, 7)):
            cx, cy, r = rng.uniform(0.1, 0.9) * w, rng.uniform(0.1, 0.9) * h, rng.uniform(0.05, 0.2) * min(w, h)
            d = np.hypot(xx - cx, yy - cy)
            img -= 0.55 * np.clip((r - d) / (0.25 * r), 0, 1)
        y0 = rng.uniform(0.2, 0.7) * h
        img += 0.3 * np.exp(-((yy - y0 - 0.3 * (xx - w / 2)) / (0.04 * h)) ** 2)
        g = (np.clip(img, 0, 1) * 255).astype(np.uint8)
        if s in (3, 6):
            a = np.clip((1.0 - np.hypot((xx - w / 2) / (0.45 * w), (yy - h / 2) / (0.45 * h))) / 0.08, 0, 1)
            rgba = np.dstack([g, g, g, (a * 255).astype(np.uint8)])
            Image.fromarray(rgba, "RGBA").save(f)
        else:
            Image.fromarray(g, "L").convert("RGB").save(f)


# --- running ---------------------------------------------------------------------

_captured: list = []


def _install_capture():
    from axibridge.sources import _fast_marching as fmm
    if getattr(fmm, "_rsfm_wrapped", False):
        return fmm
    orig = fmm.travel_time_multi

    def wrapper(speed, seeds, progress=None):
        seeds = list(seeds)
        out = orig(speed, seeds, progress)
        _captured.append((np.array(speed, dtype=np.float64), seeds, out))
        return out

    fmm.travel_time_multi = wrapper
    fmm._rsfm_wrapped = True
    return fmm


def run_python(mid, params, solver="skfmm", iters=1):
    """-> (paths [(n,2) arrays], (w, h), min seconds, captured (speed, seeds, field))"""
    from axibridge.registry import get_source
    fmm = _install_capture()
    fmm.USE_SKFMM = solver == "skfmm"
    common.use_assets(str(ASSETS))
    inst = get_source(mid)
    best, doc = float("inf"), None
    for _ in range(iters):
        _captured.clear()
        p = inst.Params(**params)
        t0 = time.perf_counter()
        doc = inst.generate(p)
        best = min(best, time.perf_counter() - t0)
    paths = [np.asarray(q.points, dtype=float).reshape(-1, 2) for L in doc.layers for q in L.paths]
    return paths, (doc.width, doc.height), best, _captured[-1]


def run_rust(mid, params, queue=None, iters=3, threads=None):
    """-> (paths, (w, h), min seconds)"""
    req = common.SCRATCH / f"rsfm-req-{os.getpid()}.bin"
    rep = common.SCRATCH / f"rsfm-rep-{os.getpid()}.bin"
    pp = dict(params)
    if queue:
        pp["_queue"] = queue  # not a Python field: the harness's handle on the Rust queue
    req.write_bytes(common.encode_request("source", mid, pp, None, assets_dir=str(ASSETS)))
    env = dict(os.environ, AXENGINE_RSFM="1")
    if threads:
        env["RAYON_NUM_THREADS"] = str(threads)
    r = subprocess.run([str(common.BIN), "run", str(req), str(rep), str(iters)],
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    layers, w, h, _ = common.decode_doc(rep.read_bytes())
    return [np.asarray(a) for L in layers for a, _ in L[3]], (w, h), json.loads(r.stdout)["min_s"]


def rust_field(speed, seeds, queue="untidy", iters=3, levels=None, threads=None):
    """-> (field, solve seconds, trace seconds | None)"""
    h, w = speed.shape
    sp = common.SCRATCH / f"rsfm-speed-{os.getpid()}.bin"
    out = common.SCRATCH / f"rsfm-field-{os.getpid()}.bin"
    spec = common.SCRATCH / f"rsfm-spec-{os.getpid()}.json"
    sp.write_bytes(np.ascontiguousarray(speed, dtype="<f8").tobytes())
    flat = sorted({min(max(int(y), 0), h - 1) * w + min(max(int(x), 0), w - 1) for x, y in seeds})
    spec.write_text(json.dumps({"speed": str(sp), "w": w, "h": h, "seeds": flat, "queue": queue,
                                "iters": iters, "levels": levels}))
    env = dict(os.environ)
    if threads:
        env["RAYON_NUM_THREADS"] = str(threads)
    r = subprocess.run([str(common.BIN), "fmfield", str(spec), str(out)], capture_output=True, text=True,
                       check=True, env=env)
    t = json.loads(r.stdout)
    return np.frombuffer(out.read_bytes(), dtype="<f8").reshape(h, w), t["solve_s"], t["trace_s"]


# --- measuring -------------------------------------------------------------------

def stats(paths, size):
    pts = [p for p in paths if len(p) >= 2]
    if not pts:
        return {"strokes": 0, "points": 0, "length_mm": 0.0, "bbox": None}
    allp = np.concatenate(pts)
    length = float(sum(np.hypot(*np.diff(p, axis=0).T).sum() for p in pts))
    return {"strokes": len(pts), "points": int(len(allp)), "length_mm": round(length, 1),
            "bbox": [round(float(v), 2) for v in (*allp.min(0), *allp.max(0))]}


def density(paths, size, cell_mm=5.0):
    """Ink length per cell_mm square (segment midpoints), for a correlation."""
    w, h = size
    nx, ny = max(1, int(np.ceil(w / cell_mm))), max(1, int(np.ceil(h / cell_mm)))
    grid = np.zeros((ny, nx))
    for p in paths:
        if len(p) < 2:
            continue
        mid = (p[1:] + p[:-1]) / 2
        seg = np.hypot(*np.diff(p, axis=0).T)
        ix = np.clip((mid[:, 0] / cell_mm).astype(int), 0, nx - 1)
        iy = np.clip((mid[:, 1] / cell_mm).astype(int), 0, ny - 1)
        np.add.at(grid, (iy, ix), seg)
    return grid


def corr(a, b):
    a, b = a.ravel(), b.ravel()
    if a.std() == 0 or b.std() == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def field_diff(ref, got, line_count):
    """max / mean |dT| over cells finite in both, and mean |dT| in units of the
    contour spacing (range / (line_count + 1)): how far, on average, a contour
    level moves in 'lines'."""
    m = np.isfinite(ref) & np.isfinite(got)
    d = np.abs(ref[m] - got[m])
    rng = float(ref[m].max() - ref[m].min()) if m.any() else 0.0
    spacing = rng / (max(int(line_count), 2) + 1) if rng > 0 else 1.0
    sd = ref[m] - got[m]
    off = float(np.median(sd))
    return {"max": float(d.max()), "mean": float(d.mean()), "mean_lines": float(d.mean() / spacing),
            "offset": off, "mean_lines_offset_removed": float(np.abs(sd - off).mean() / spacing),
            "p99_lines": float(np.percentile(d, 99) / spacing), "identical": bool((d == 0).all()),
            "inf_mismatch": int((np.isfinite(ref) != np.isfinite(got)).sum())}


# --- drawing ---------------------------------------------------------------------

def draw(paths, size, px_w, ss=2):
    w, h = size
    s = px_w / w
    W, H = int(round(w * s)), int(round(h * s))
    im = Image.new("RGB", (W * ss, H * ss), PAPER)
    d = ImageDraw.Draw(im)
    for p in paths:
        if len(p) >= 2:
            d.line([(float(x) * s * ss, float(y) * s * ss) for x, y in p], fill=INK, width=ss)
    return im.resize((W, H), Image.LANCZOS)


def font(size):
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def sheet(mid, set_id, desc, cases, cell_w=440):
    """cases: per seed {py, rs, size, py_s, rs_s, py_stats, rs_stats}; 4 rows of 2 seed pairs."""
    pad, label_h, head = 14, 34, 60
    cell_h = max(int(round(c["size"][1] / c["size"][0] * cell_w)) for c in cases)
    cols, rows = 4, 4
    W = pad + cols * (cell_w + pad) + pad
    H = head + rows * (cell_h + label_h + pad) + pad
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    d.text((pad, 12), f"{mid}  set {set_id}: {desc}", fill=INK, font=font(22))
    d.text((pad, 38), "each pair: Python (as the app runs it, scikit-fmm) left, Rust right", fill=TX2, font=font(15))
    for k, c in enumerate(cases):
        r, pair = divmod(k, 2)
        y = head + r * (cell_h + label_h + pad)
        for side, (img_paths, secs, st) in enumerate(((c["py"], c["py_s"], c["py_stats"]),
                                                     (c["rs"], c["rs_s"], c["rs_stats"]))):
            x = pad + (pair * 2 + side) * (cell_w + pad)
            pic = draw(img_paths, c["size"], cell_w)
            im.paste(pic, (x, y))
            d.rectangle([x, y, x + pic.width - 1, y + pic.height - 1], outline=TX2)
            who = "Python" if side == 0 else "Rust"
            d.text((x, y + pic.height + 4), f"seed {c['seed']} {who}  {secs * 1000:.0f} ms",
                   fill=INK if side == 0 else RED, font=font(14))
            d.text((x, y + pic.height + 19), f"{st['strokes']} strokes, {st['length_mm'] / 1000:.2f} m ink",
                   fill=TX2, font=font(13))
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{mid.replace('fast_marching_', '')}-{set_id}.png"
    # a 32-grey palette keeps the antialiased lines and cuts the file ~5x
    im.quantize(colors=32, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(f, optimize=True)
    return f


# --- the three parts -------------------------------------------------------------

def part_sheets(results):
    rows = []
    for mid, sets in MODULES:
        for set_id, desc, params in sets:
            cases = []
            for s in SEEDS:
                p = dict(params, image=f"seed{s}.png")
                py, size, py_s, cap = run_python(mid, p, "skfmm", iters=2)
                rs, rsize, rs_s = run_rust(mid, p, iters=3)
                rs1 = run_rust(mid, p, iters=3, threads=1)[2]
                assert size == rsize, (size, rsize)
                c = {"seed": s, "py": py, "rs": rs, "size": size, "py_s": py_s, "rs_s": rs_s,
                     "py_stats": stats(py, size), "rs_stats": stats(rs, size)}
                c["density_corr"] = corr(density(py, size), density(rs, size))
                # field: Rust solver on Python's exact speed field vs scikit-fmm's field
                speed, seeds, field = cap
                rf = rust_field(speed, seeds, iters=1)[0]
                c["field_vs_skfmm"] = field_diff(field, rf, p.get("line_count", 200))
                cases.append(c)
                rows.append({"module": mid, "set": set_id, "seed": s, "size_px": list(speed.shape[::-1]),
                             "py_s": py_s, "rs_s": rs_s, "rs_1thread_s": rs1,
                             "py": c["py_stats"], "rs": c["rs_stats"], "density_corr": c["density_corr"],
                             "field_vs_skfmm": c["field_vs_skfmm"]})
                print(f"{mid[14:]:9s} {set_id} seed{s}: py {py_s*1000:7.0f} ms  rs {rs_s*1000:6.0f} ms "
                      f"(1 thr {rs1*1000:6.0f})  strokes {c['py_stats']['strokes']:4d}/{c['rs_stats']['strokes']:4d}  "
                      f"len {c['py_stats']['length_mm']:8.0f}/{c['rs_stats']['length_mm']:8.0f} mm  "
                      f"dens r {c['density_corr']:.3f}  field-vs-skfmm {c['field_vs_skfmm']['mean_lines']:.3f} lines",
                      flush=True)
            print("  wrote", sheet(mid, set_id, desc, cases))
    results["cases"] = rows


def part_fields(results, seeds=(0, 1, 3, 6)):
    """Same speed field, four solvers: pure Python (reference), scikit-fmm, Rust heap, Rust untidy."""
    rows = []
    for mid, sets in MODULES:
        for set_id, _desc, params in sets:
            for s in seeds:
                p = dict(params, image=f"seed{s}.png")
                _, _, _, (speed, sd, _) = run_python(mid, p, "skfmm")
                from axibridge.sources import _fast_marching as fmm
                t0 = time.perf_counter()
                ref = fmm._travel_time_multi_python(np.asarray(speed, dtype=np.float64), sd, None)
                pure_s = time.perf_counter() - t0
                t0 = time.perf_counter()
                sk = fmm._travel_time_multi_skfmm(np.asarray(speed, dtype=np.float64), sd, None)
                sk_s = time.perf_counter() - t0
                lc = p.get("line_count", 200)
                row = {"module": mid, "set": set_id, "seed": s, "size_px": list(speed.shape[::-1]),
                       "pure_s": pure_s, "skfmm_s": sk_s, "skfmm_vs_pure": field_diff(ref, sk, lc)}
                for q in ("heap", "untidy"):
                    f, solve_s, _ = rust_field(speed, sd, queue=q, iters=3)
                    row[f"rust_{q}_s"] = solve_s
                    row[f"rust_{q}_vs_pure"] = field_diff(ref, f, lc)
                rows.append(row)
                print(f"{mid[14:]:9s} {set_id} seed{s} {speed.shape[1]}x{speed.shape[0]}: pure {pure_s:6.2f}s "
                      f"skfmm {sk_s*1000:6.0f}ms heap {row['rust_heap_s']*1000:5.1f}ms untidy {row['rust_untidy_s']*1000:5.1f}ms | "
                      f"vs pure: skfmm {row['skfmm_vs_pure']['mean_lines']:.4f} heap "
                      f"{'IDENTICAL' if row['rust_heap_vs_pure']['identical'] else row['rust_heap_vs_pure']['max']} "
                      f"untidy {row['rust_untidy_vs_pure']['mean_lines']:.4f} lines", flush=True)
    results["fields"] = rows


def part_bench(results, pure=True):
    """Whole module over sizes (resolution), seed 0 defaults otherwise."""
    rows = []
    for mid, _ in MODULES:
        for res in (0.25, 0.5, 1.0, 2.0):
            p = {"image": "seed0.png", "resolution": res}
            _, size, sk_s, (speed, _, _) = run_python(mid, p, "skfmm", iters=3)
            pure_s = run_python(mid, p, "python", iters=1)[2] if pure else None
            row = {"module": mid, "resolution": res, "size_px": list(speed.shape[::-1]),
                   "py_pure_s": pure_s, "py_skfmm_s": sk_s}
            for q in ("heap", "untidy"):
                row[f"rs_{q}_s"] = run_rust(mid, p, queue=q, iters=5)[2]
                row[f"rs_{q}_1thread_s"] = run_rust(mid, p, queue=q, iters=5, threads=1)[2]
            rows.append(row)
            print(f"{mid[14:]:9s} res {res:4} {speed.shape[1]}x{speed.shape[0]}: pure "
                  f"{(pure_s or float('nan')):6.2f}s skfmm {sk_s*1000:6.0f}ms | rust heap {row['rs_heap_s']*1000:5.1f}ms "
                  f"(1 thr {row['rs_heap_1thread_s']*1000:5.1f}) untidy {row['rs_untidy_s']*1000:5.1f}ms "
                  f"(1 thr {row['rs_untidy_1thread_s']*1000:5.1f})", flush=True)
    results["bench"] = rows


def main(argv):
    subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=common.ENGINE, check=True,
                   env=dict(os.environ, PATH="/opt/homebrew/opt/rustup/bin:" + os.environ.get("PATH", "")))
    common.load_modules()
    make_assets()
    parts = [a for a in argv if not a.startswith("-")] or ["sheets", "fields", "bench"]
    OUT.mkdir(parents=True, exist_ok=True)
    rj = OUT / "results.json"
    results = json.loads(rj.read_text()) if rj.exists() else {}
    print(subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip())
    if "sheets" in parts:
        part_sheets(results)
    if "fields" in parts:
        part_fields(results)
    if "bench" in parts:
        part_bench(results, pure="--no-pure" not in argv)
    results["load"] = subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip()
    rj.write_text(json.dumps(results, indent=1))
    print("wrote", rj)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
