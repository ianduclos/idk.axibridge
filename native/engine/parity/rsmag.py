"""The magnetic field port (RESULTS-rsmag.md): Rust `magnetic_field` against the Python reference.

    .venv/bin/python native/engine/parity/rsmag.py            # everything (~4 min)
    .venv/bin/python native/engine/parity/rsmag.py sheets     # 4 contact sheets (8 seeds each) + per-case numbers
    .venv/bin/python native/engine/parity/rsmag.py bench      # time over magnet counts, densities and styles
    .venv/bin/python native/engine/parity/rsmag.py switch     # AXENGINE_RSMAG=0 leaves the id to the door

Python runs the module as the app's door does (`inst.generate(Params(**p))`); Rust through
`axengine run` (the module body, min of N). Bit parity itself is `parity.py magnetic_field`;
this file measures what the user sees: time, strokes, ink length, bounding box and a
point-distance measure per case, and draws Python beside Rust. Inputs are synthetic magnet
scenes from fixed seeds; nothing from ~/AxidrawProjects is read.

Writes `parity/sheets-rsmag/set-<X>.png` (rows of seed pairs: Python left, Rust right) and
`parity/sheets-rsmag/results.json` (every number in RESULTS-rsmag.md).
"""
from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
import time

if not os.environ.get("AXENGINE_SCRATCH"):
    from pathlib import Path as _P
    os.environ["AXENGINE_SCRATCH"] = str(_P.home() / "Library" / "Caches" / "axengine-parity" / "rsmag")

import common  # noqa: E402  (before any axibridge import)
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from cases import _magnet  # noqa: E402

OUT = common.ENGINE / "parity" / "sheets-rsmag"
PAPER = (0xFF, 0xFC, 0xF0)   # flexoki paper
INK = (0x10, 0x0F, 0x0F)     # flexoki black
TX2 = (0x6F, 0x6E, 0x69)     # flexoki 600
RED = (0xAF, 0x30, 0x29)     # flexoki red-600
BLUE = (0x20, 0x5E, 0xA6)    # flexoki blue-600 (the magnets layer)
SEEDS = range(8)
MID = "magnetic_field"


def scatter(seed: int, n: int, kinds=("bar", "north", "south"), w=240.0, h=170.0) -> list[dict]:
    rng = random.Random(f"rsmag-{seed}-{n}-{''.join(kinds)}")
    return [_magnet(rng, rng.choice(kinds), w, h) for _ in range(n)]


#: (id, description, params for a seed)
SETS = [
    ("A", "defaults: two bars, continuous (seed varies)", lambda s: {"seed": s}),
    ("B", "chains, 4 mixed magnets scattered per seed, density 90",
     lambda s: {"seed": s, "style": "chains", "density": 90, "magnets": scatter(s, 4)}),
    ("C", "filings, 6 free poles scattered per seed, magnets hidden, no silhouettes",
     lambda s: {"seed": s, "style": "filings", "magnets": scatter(s, 6, ("north", "south")),
                "show_magnets": False, "keep_silhouettes": False}),
    ("D", "continuous, 12 mixed magnets, pole spacing 1.5, escaping routes removed, 300 x 218",
     lambda s: {"seed": s, "magnets": scatter(s, 12, w=300.0, h=218.0), "width": 300.0, "height": 218.0,
                "pole_spacing": 1.5, "remove_escaping": True}),
]


# --- running ---------------------------------------------------------------------

def run_python(params, iters=1):
    """-> (layers [(name, [(n,2) arrays])], (w, h), min seconds)"""
    from axibridge.registry import get_source
    inst = get_source(MID)
    best, doc = float("inf"), None
    for _ in range(iters):
        p = inst.Params(**params)
        t0 = time.perf_counter()
        doc = inst.generate(p)
        best = min(best, time.perf_counter() - t0)
    layers = [(L.name, [np.asarray(q.points, dtype=float).reshape(-1, 2) for q in L.paths]) for L in doc.layers]
    return layers, (doc.width, doc.height), best


def run_rust(params, iters=5, threads=None, env_extra=None):
    """-> (layers, (w, h), min seconds)"""
    req = common.SCRATCH / f"rsmag-req-{os.getpid()}.bin"
    rep = common.SCRATCH / f"rsmag-rep-{os.getpid()}.bin"
    req.write_bytes(common.encode_request("source", MID, params, None))
    env = dict(os.environ, **(env_extra or {}))
    if threads:
        env["RAYON_NUM_THREADS"] = str(threads)
    r = subprocess.run([str(common.BIN), "run", str(req), str(rep), str(iters)],
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    layers, w, h, _ = common.decode_doc(rep.read_bytes())
    return [(name, [np.asarray(a) for a, _ in paths]) for _, name, _, paths in layers], (w, h), \
        json.loads(r.stdout)["min_s"]


# --- measuring -------------------------------------------------------------------

def field_paths(layers):
    return [p for name, ps in layers if name == "Magnetic field" for p in ps]


def all_paths(layers):
    return [p for _, ps in layers for p in ps]


def stats(paths):
    pts = [p for p in paths if len(p) >= 2]
    if not pts:
        return {"strokes": 0, "points": 0, "length_mm": 0.0, "bbox": None}
    allp = np.concatenate(pts)
    length = float(sum(np.hypot(*np.diff(p, axis=0).T).sum() for p in pts))
    return {"strokes": len(pts), "points": int(len(allp)), "length_mm": round(length, 3),
            "bbox": [round(float(v), 4) for v in (*allp.min(0), *allp.max(0))]}


def distance(py, rs):
    """Point distance between the two drawings: when every stroke has the same vertex count,
    the max and mean |delta| over corresponding vertices (and how many coordinates differ in
    their bits); otherwise the symmetric mean nearest-vertex distance (a KD tree each way)."""
    a, b = all_paths(py), all_paths(rs)
    if len(a) == len(b) and all(p.shape == q.shape for p, q in zip(a, b)):
        if not a:
            return {"matched": True, "max_mm": 0.0, "mean_mm": 0.0, "coords_differ": 0}
        pa, pb = np.concatenate(a), np.concatenate(b)
        d = np.hypot(*(pa - pb).T)
        differ = int((np.ascontiguousarray(pa).view(np.uint64) != np.ascontiguousarray(pb).view(np.uint64)).sum())
        return {"matched": True, "max_mm": float(d.max()), "mean_mm": float(d.mean()), "coords_differ": differ}
    from scipy.spatial import cKDTree
    pa, pb = np.concatenate(a), np.concatenate(b)
    da, _ = cKDTree(pb).query(pa)
    db, _ = cKDTree(pa).query(pb)
    return {"matched": False, "max_mm": float(max(da.max(), db.max())),
            "mean_mm": float((da.mean() + db.mean()) / 2), "coords_differ": None}


# --- drawing ---------------------------------------------------------------------

def draw(layers, size, px_w, ss=2):
    w, h = size
    s = px_w / w
    W, H = int(round(w * s)), int(round(h * s))
    im = Image.new("RGB", (W * ss, H * ss), PAPER)
    d = ImageDraw.Draw(im)
    for name, paths in layers:
        colour = BLUE if name == "Magnets" else INK
        for p in paths:
            if len(p) >= 2:
                d.line([(float(x) * s * ss, float(y) * s * ss) for x, y in p], fill=colour, width=ss)
    return im.resize((W, H), Image.LANCZOS)


def font(size):
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def sheet(set_id, desc, cases, cell_w=440):
    pad, label_h, head = 14, 50, 60
    cell_h = max(int(round(c["size"][1] / c["size"][0] * cell_w)) for c in cases)
    cols, rows = 4, 4
    W = pad + cols * (cell_w + pad) + pad
    H = head + rows * (cell_h + label_h + pad) + pad
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    d.text((pad, 12), f"magnetic_field  set {set_id}: {desc}", fill=INK, font=font(22))
    d.text((pad, 38), "each pair: Python (the door's module) left, Rust right; magnets in blue", fill=TX2, font=font(15))
    for k, c in enumerate(cases):
        r, pair = divmod(k, 2)
        y = head + r * (cell_h + label_h + pad)
        for side, (layers, secs, st) in enumerate(((c["py"], c["py_s"], c["py_stats"]),
                                                  (c["rs"], c["rs_s"], c["rs_stats"]))):
            x = pad + (pair * 2 + side) * (cell_w + pad)
            pic = draw(layers, c["size"], cell_w)
            im.paste(pic, (x, y))
            d.rectangle([x, y, x + pic.width - 1, y + pic.height - 1], outline=TX2)
            who = "Python" if side == 0 else "Rust"
            d.text((x, y + pic.height + 4), f"seed {c['seed']} {who}  {secs * 1000:.1f} ms",
                   fill=INK if side == 0 else RED, font=font(14))
            d.text((x, y + pic.height + 19), f"{st['strokes']} strokes, {st['length_mm'] / 1000:.2f} m ink",
                   fill=TX2, font=font(13))
            if side == 1:
                dd = c["distance"]
                same = ("identical bits" if dd.get("coords_differ") == 0
                        else f"max {dd['max_mm']:.2g} mm, mean {dd['mean_mm']:.2g} mm")
                d.text((x, y + pic.height + 33), f"vs Python: {same}", fill=TX2, font=font(13))
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"set-{set_id}.png"
    im.quantize(palette=_palette(), dither=Image.Dither.NONE).save(f, optimize=True)
    return f


def _palette():
    """Paper-to-ink and paper-to-blue ramps plus the label colours: keeps the antialiased lines and the
    blue magnets, and cuts the file ~5x against RGB."""
    def ramp(a, b, n):
        return [tuple(round(a[k] + (b[k] - a[k]) * i / (n - 1)) for k in range(3)) for i in range(n)]
    cols = ramp(PAPER, INK, 24) + ramp(PAPER, BLUE, 8)[1:] + [RED, TX2]
    flat = [v for c in cols for v in c]
    pal = Image.new("P", (1, 1))
    pal.putpalette(flat + flat[-3:] * (256 - len(cols)))
    return pal


# --- the parts -------------------------------------------------------------------

def part_sheets(results):
    rows = []
    for set_id, desc, make in SETS:
        cases = []
        for s in SEEDS:
            p = make(s)
            py, size, py_s = run_python(p, iters=2)
            rs, rsize, rs_s = run_rust(p, iters=5)
            assert size == rsize, (size, rsize)
            c = {"seed": s, "py": py, "rs": rs, "size": size, "py_s": py_s, "rs_s": rs_s,
                 "py_stats": stats(field_paths(py)), "rs_stats": stats(field_paths(rs)),
                 "distance": distance(py, rs)}
            cases.append(c)
            rows.append({"set": set_id, "seed": s, "py_s": py_s, "rs_s": rs_s, "py": c["py_stats"],
                         "rs": c["rs_stats"], "distance": c["distance"],
                         "magnets_layer_same": stats(all_paths(py)) == stats(all_paths(rs))})
            print(f"{set_id} seed{s}: py {py_s * 1000:7.1f} ms  rs {rs_s * 1000:6.2f} ms  "
                  f"strokes {c['py_stats']['strokes']:5d}/{c['rs_stats']['strokes']:5d}  "
                  f"len {c['py_stats']['length_mm']:9.1f}/{c['rs_stats']['length_mm']:9.1f} mm  "
                  f"dist max {c['distance']['max_mm']:.2g} differ {c['distance']['coords_differ']}", flush=True)
        print("  wrote", sheet(set_id, desc, cases))
    results["sheets"] = rows


BENCH = [  # (label, params)
    *[(f"{n} mixed magnets, continuous", {"magnets": scatter(100 + n, n), "seed": 7}) for n in (1, 2, 4, 8, 16)],
    *[(f"{n} mixed magnets, chains", {"magnets": scatter(100 + n, n), "seed": 7, "style": "chains"}) for n in (2, 8, 16)],
    *[(f"{n} mixed magnets, filings", {"magnets": scatter(100 + n, n), "seed": 7, "style": "filings"}) for n in (2, 8, 16)],
    ("defaults (2 bars)", {}),
    ("defaults, density 24", {"density": 24}),
    ("defaults, density 100", {"density": 100}),
    ("defaults, 300 x 218", {"width": 300.0, "height": 218.0}),
    ("defaults, pole spacing 1.0", {"pole_spacing": 1.0}),
    ("16 magnets, pole spacing 3, density 100", {"magnets": scatter(116, 16), "pole_spacing": 3.0, "density": 100}),
    ("8 poles hidden, no silhouettes", {"magnets": scatter(5, 8, ("north", "south")), "show_magnets": False,
                                        "keep_silhouettes": False}),
]


def part_bench(results):
    rows = []
    for label, p in BENCH:
        py, _, py_s = run_python(p, iters=3)
        _, _, rs_s = run_rust(p, iters=10)
        _, _, rs1 = run_rust(p, iters=10, threads=1)
        st = stats(field_paths(py))
        rows.append({"label": label, "py_s": py_s, "rs_s": rs_s, "rs_1thread_s": rs1, "strokes": st["strokes"],
                     "points": st["points"]})
        print(f"{label:42s} py {py_s * 1000:8.1f} ms  rust {rs_s * 1000:7.2f} ms (1 thread {rs1 * 1000:7.2f})  "
              f"x{py_s / rs_s:6.0f} (1 thr x{py_s / rs1:5.0f})  {st['strokes']} strokes {st['points']} pts",
              flush=True)
    results["bench"] = rows


def part_switch(results):
    on = subprocess.run([str(common.BIN), "list"], capture_output=True, text=True, check=True).stdout
    off = subprocess.run([str(common.BIN), "list"], capture_output=True, text=True, check=True,
                         env=dict(os.environ, AXENGINE_RSMAG="0")).stdout
    res = {"default_lists_it": f"source {MID}" in on.splitlines(), "rsmag0_lists_it": f"source {MID}" in off.splitlines()}
    print("switch:", res)
    results["switch"] = res


def main(argv):
    subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=common.ENGINE, check=True,
                   env=dict(os.environ, PATH="/opt/homebrew/opt/rustup/bin:" + os.environ.get("PATH", "")))
    common.load_modules()
    parts = [a for a in argv if not a.startswith("-")] or ["switch", "sheets", "bench"]
    OUT.mkdir(parents=True, exist_ok=True)
    rj = OUT / "results.json"
    results = json.loads(rj.read_text()) if rj.exists() else {}
    print(subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip())
    if "switch" in parts:
        part_switch(results)
    if "sheets" in parts:
        part_sheets(results)
    if "bench" in parts:
        part_bench(results)
    results["load"] = subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip()
    rj.write_text(json.dumps(results, indent=1))
    print("wrote", rj)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
