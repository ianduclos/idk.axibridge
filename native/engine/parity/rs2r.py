"""Second Reading in Rust (RESULTS-rs2r.md), measured against the Python reference.

    .venv/bin/python native/engine/parity/rs2r.py              # everything
    .venv/bin/python native/engine/parity/rs2r.py compare      # the case spread: identical? and how different
    .venv/bin/python native/engine/parity/rs2r.py reject       # recipes Python rejects must fail in Rust too
    .venv/bin/python native/engine/parity/rs2r.py process      # the bench's step report (metadata, telemetry, trace)
    .venv/bin/python native/engine/parity/rs2r.py bench        # time, Python against Rust
    .venv/bin/python native/engine/parity/rs2r.py sheets       # the 4 contact sheets (8 seeds each)
    .venv/bin/python native/engine/parity/rs2r.py one '{"seed": 3}'   # one recipe, verbose

Python runs `second_reading` as the door does: `generate(Params(**p))`, with the
trajectory cache cleared before each timed call (the door would keep it; see the
report). Rust runs through `axengine run` (the registry, as the app calls it).
Recipes imitate the bench: Continue (turns), control changes recorded as `controls`
events, Your turn strokes (synthetic hand strokes, smoothed as the bench sends them),
and Try another (`branch` events). Nothing from ~/AxidrawProjects is read.

Writes `parity/sheets-rs2r/<set>.png` and `parity/sheets-rs2r/results.json`.
"""
from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
import time
from pathlib import Path as P

if not os.environ.get("AXENGINE_SCRATCH"):
    os.environ["AXENGINE_SCRATCH"] = str(P.home() / "Library" / "Caches" / "axengine-parity" / "rs2r")

import common  # noqa: E402  (before any axibridge import)
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

OUT = common.ENGINE / "parity" / "sheets-rs2r"
PAPER = (0xFF, 0xFC, 0xF0)   # flexoki paper
INK = (0x10, 0x0F, 0x0F)     # flexoki black
TX2 = (0x6F, 0x6E, 0x69)     # flexoki 600
RED = (0xAF, 0x30, 0x29)     # flexoki red-600
MID = "second_reading"
SEEDS = range(8)


def build() -> None:
    env = dict(os.environ)
    env["PATH"] = "/opt/homebrew/opt/rustup/bin:" + env.get("PATH", "")
    subprocess.run(["cargo", "build", "--release", "-q"], cwd=common.ENGINE, check=True, env=env)


common.load_modules()
from axibridge import trajectory  # noqa: E402
from axibridge.registry import get_source  # noqa: E402

SRC = get_source(MID)


def run_python(params, iters=1):
    """-> (paths [ndarray], seconds min of iters) or raises"""
    pp = SRC.Params(**params)
    best, doc = float("inf"), None
    for _ in range(iters):
        trajectory.clear_cache()
        t0 = time.perf_counter()
        doc = SRC.generate(pp)
        best = min(best, time.perf_counter() - t0)
    return [np.asarray(p.points, dtype=float) for L in doc.layers for p in L.paths], best, doc


def run_rust(params, iters=1, env_extra=None):
    """-> (paths, seconds) or raises RuntimeError"""
    req = common.SCRATCH / f"rs2r-req-{os.getpid()}.bin"
    rep = common.SCRATCH / f"rs2r-rep-{os.getpid()}.bin"
    req.write_bytes(common.encode_request("source", MID, params, None))
    env = dict(os.environ, **(env_extra or {}))
    r = subprocess.run([str(common.BIN), "run", str(req), str(rep), str(iters)], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    layers, w, h, source = common.decode_doc(rep.read_bytes())
    return [np.asarray(a) for L in layers for a, _ in L[3]], json.loads(r.stdout)["min_s"], (layers, w, h, source)


# --- recipes ----------------------------------------------------------------------

def hand_stroke(rng: random.Random, w: float, h: float, n: int) -> list[list[float]]:
    """A pointer stroke: a wandering curve with sub-mm jitter, inside the sheet."""
    x, y = rng.uniform(.2, .8) * w, rng.uniform(.2, .8) * h
    heading = rng.uniform(-math.pi, math.pi)
    turn = 0.0
    pts = []
    step = rng.uniform(.4, 1.2)
    for _ in range(n):
        turn += rng.gauss(0, .05)
        turn *= .95
        heading += turn
        x = min(w - 1, max(1, x + math.cos(heading) * step + rng.gauss(0, .08)))
        y = min(h - 1, max(1, y + math.sin(heading) * step + rng.gauss(0, .08)))
        pts.append([round(x, 3), round(y, 3)])
    return pts


def session(seed: int, reading: str, boundary: str, turns: int, strokes=(), controls=(), branches=(),
            smoothing=.6, base=None) -> dict:
    """A bench session as a recipe: events at turns, in the order the bench writes them."""
    rng = random.Random(seed * 7919 + turns)
    p = dict(base or {})
    p.update({"reading": reading, "boundary": boundary, "turns": turns, "seed": seed})
    w, h = float(p.get("width", 280)), float(p.get("height", 198))
    ev = []
    for t in sorted(set(strokes) | {c[0] for c in controls} | {b[0] for b in branches}):
        for b in branches:
            if b[0] == t:
                ev.append({"kind": "branch", "turn": t, "seed": b[1]})
        for c in controls:
            if c[0] == t:
                ev.append({"kind": "controls", "turn": t, **c[1]})
        if t in strokes:
            ev.append({"kind": "stroke", "turn": t, "points": hand_stroke(rng, w, h, rng.randint(40, 400)),
                       "smoothing": smoothing})
    if ev:
        p["events"] = ev
    return p


READINGS = ["responsive", "first", "shapes", "relations", "encounters"]
BOUNDARIES = ["clip", "contain", "fit"]


def spread() -> list[tuple[str, dict]]:
    cases = []
    for r in READINGS:
        for b in BOUNDARIES:
            for s in (0, 5):
                cases.append((f"{r}/{b}/s{s}/12", {"reading": r, "boundary": b, "seed": s}))
            cases.append((f"{r}/{b}/s11/64", {"reading": r, "boundary": b, "seed": 11, "turns": 64}))
        cases.append((f"{r}/stacks/s2/40", {"reading": r, "historical_stacks": True, "seed": 2, "turns": 40}))
        cases.append((f"{r}/dials-lo/s3/30", {"reading": r, "seed": 3, "turns": 30, "attention": 0, "departure": 0,
                                              "scale": 0, "persistence": 0, "reach": 0, "recurrence": 0}))
        cases.append((f"{r}/dials-hi/s4/30", {"reading": r, "seed": 4, "turns": 30, "attention": 1, "departure": 1,
                                              "scale": 1, "persistence": 1, "reach": 1, "recurrence": 1}))
        cases.append((f"{r}/small/s6/24", {"reading": r, "seed": 6, "turns": 24, "width": 60, "height": 45}))
        cases.append((f"{r}/turns0/s1", {"reading": r, "seed": 1, "turns": 0}))
    # the instrument: strokes, control changes, branches
    for r in READINGS:
        for b in BOUNDARIES:
            cases.append((f"bench:{r}/{b}/strokes", session(21, r, b, 24, strokes=(3, 9, 15))))
            cases.append((f"bench:{r}/{b}/branch", session(22, r, b, 20, branches=((5, 81), (12, 4021)))))
        cases.append((f"bench:{r}/smooth0", session(23, r, "clip", 16, strokes=(2, 7), smoothing=0)))
        cases.append((f"bench:{r}/smooth1", session(24, r, "clip", 16, strokes=(2, 7), smoothing=1)))
        cases.append((f"bench:{r}/controls", session(25, r, "clip", 30, controls=(
            (4, {"reach": .9}), (8, {"attention": .1, "departure": .9}), (13, {"persistence": .1, "recurrence": .9}),
            (19, {"scale": .95})))))
        other = READINGS[(READINGS.index(r) + 2) % 5]
        cases.append((f"bench:{r}->{other}", session(26, r, "clip", 30, controls=(
            (6, {"reading": other}), (14, {"reading": r, "reach": .2})), strokes=(10,), branches=((18, 7),))))
        cases.append((f"bench:{r}/everything/64", session(27, r, "contain", 64, strokes=(4, 20, 41),
                                                         controls=((9, {"reading": "encounters"}), (30, {"reading": r})),
                                                         branches=((25, 99), (50, 0)))))
    return cases


SETS = [
    ("A", "defaults: responsive, clip, 12 turns", {}),
    ("B", "encounters, 24 turns, reach .8, recurrence .7", {"reading": "encounters", "turns": 24, "reach": .8, "recurrence": .7}),
    ("C", "first, contain, 20 turns, persistence .2, a stroke at turn 6",
     {"reading": "first", "boundary": "contain", "turns": 20, "persistence": .2, "_strokes": (6,)}),
    ("D", "relations, fit, 30 turns, departure .9, scale .8, branch at 10",
     {"reading": "relations", "boundary": "fit", "turns": 30, "departure": .9, "scale": .8, "_branches": ((10, 333),)}),
]


def set_params(base: dict, seed: int) -> dict:
    b = {k: v for k, v in base.items() if not k.startswith("_")}
    if "_strokes" in base or "_branches" in base:
        return session(seed, b.pop("reading", "responsive"), b.pop("boundary", "clip"), b.pop("turns", 12),
                       strokes=base.get("_strokes", ()), branches=base.get("_branches", ()), base=b)
    return {**b, "seed": seed}


# --- measures ---------------------------------------------------------------------

def stats(paths):
    pts = np.concatenate(paths) if paths else np.zeros((0, 2))
    length = float(sum(np.hypot(*np.diff(p, axis=0).T).sum() for p in paths if len(p) > 1))
    bbox = [float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max())] if len(pts) else None
    return {"strokes": len(paths), "points": int(len(pts)), "length_mm": length, "bbox": bbox}


def identical(a, b) -> bool:
    return len(a) == len(b) and all(x.shape == y.shape and x.tobytes() == y.tobytes() for x, y in zip(a, b))


def densify(paths, step=.25):
    out = []
    for p in paths:
        if len(p) < 2:
            out.append(p)
            continue
        seg = np.diff(p, axis=0)
        L = np.hypot(*seg.T)
        for (x0, y0), (dx, dy), l in zip(p[:-1], seg, L):
            k = max(1, int(math.ceil(l / step)))
            t = np.arange(k) / k
            out.append(np.stack([x0 + dx * t, y0 + dy * t], 1))
        out.append(p[-1:])
    return np.concatenate(out) if out else np.zeros((0, 2))


def point_distance(a, b):
    """Linework distance: mean and max nearest-point distance, both ways (Chamfer / Hausdorff), mm."""
    from scipy.spatial import cKDTree
    A, B = densify(a), densify(b)
    if not len(A) or not len(B):
        return {"mean_mm": None, "hausdorff_mm": None}
    da, _ = cKDTree(B).query(A)
    db, _ = cKDTree(A).query(B)
    return {"mean_mm": float((da.mean() + db.mean()) / 2), "hausdorff_mm": float(max(da.max(), db.max()))}


def compare_one(name, params, iters=1):
    rec = {"name": name, "params": params}
    try:
        py, py_s, _ = run_python(params, iters)
    except Exception as e:  # noqa: BLE001
        py, py_s, rec["py_error"] = None, None, repr(e)[:200]
    try:
        rs, rs_s, _ = run_rust(params, iters)
    except RuntimeError as e:
        rs, rs_s, rec["rs_error"] = None, None, str(e)[:200]
    rec["py_s"], rec["rs_s"] = py_s, rs_s
    if py is None or rs is None:
        rec["agree"] = (py is None) == (rs is None)
        return rec
    rec["identical"] = identical(py, rs)
    rec["py"], rec["rs"] = stats(py), stats(rs)
    if not rec["identical"]:
        rec["distance"] = point_distance(py, rs)
        same = len(py) == len(rs) and all(x.shape == y.shape for x, y in zip(py, rs))
        rec["same_shape"] = same
        if same:
            rec["max_coord_diff_mm"] = float(max(np.abs(x - y).max() for x, y in zip(py, rs)))
    return rec


def part_compare(results, verbose=False):
    cases = spread()
    print(f"compare: {len(cases)} recipes")
    out = []
    for name, params in cases:
        rec = compare_one(name, params)
        out.append(rec)
        tag = "IDENTICAL" if rec.get("identical") else ("both raise" if rec.get("agree") and "py_error" in rec else "DIFF")
        if verbose or tag == "DIFF":
            extra = ""
            if "distance" in rec:
                extra = f"  mean {rec['distance']['mean_mm']:.4g} mm, hausdorff {rec['distance']['hausdorff_mm']:.4g} mm"
            if "py_error" in rec or "rs_error" in rec:
                extra += f"  py_error={rec.get('py_error')} rs_error={rec.get('rs_error')}"
            print(f"  {tag:9s} {name}{extra}")
    n_id = sum(1 for r in out if r.get("identical"))
    print(f"compare: {n_id} of {len(out)} identical bit for bit")
    results["compare"] = [{k: v for k, v in r.items() if k != "params"} for r in out]


REJECT = [
    ("unordered", {"events": [{"kind": "branch", "turn": 5, "seed": 1}, {"kind": "branch", "turn": 3, "seed": 2}]}),
    ("two branches at a turn", {"events": [{"kind": "branch", "turn": 3, "seed": 1}, {"kind": "branch", "turn": 3, "seed": 2}]}),
    ("controls after stroke", {"events": [{"kind": "stroke", "turn": 3, "points": [[1, 1], [5, 5]]},
                                          {"kind": "controls", "turn": 3, "reach": .2}]}),
    ("stroke outside", {"events": [{"kind": "stroke", "turn": 3, "points": [[1, 1], [500, 5]]}]}),
    ("stroke outside fit ok", {"boundary": "fit", "events": [{"kind": "stroke", "turn": 3, "points": [[-20, 1], [290, 5]]}]}),
    ("stroke one point twice", {"events": [{"kind": "stroke", "turn": 3, "points": [[1, 1], [1, 1]]}]}),
    ("stroke one point", {"events": [{"kind": "stroke", "turn": 3, "points": [[1, 1]]}]}),
    ("controls empty", {"events": [{"kind": "controls", "turn": 3}]}),
    ("controls bad reading", {"events": [{"kind": "controls", "turn": 3, "reading": "fourth"}]}),
    ("controls out of range", {"events": [{"kind": "controls", "turn": 3, "reach": 1.5}]}),
    ("extra key", {"events": [{"kind": "branch", "turn": 3, "seed": 1, "colour": 2}]}),
    ("no kind", {"events": [{"turn": 3, "seed": 1}]}),
    ("turn 0", {"events": [{"kind": "branch", "turn": 0, "seed": 1}]}),
    ("turn 65", {"events": [{"kind": "branch", "turn": 65, "seed": 1}]}),
    ("seed too big", {"seed": 2_147_483_648}),
    ("turns 65", {"turns": 65}),
    ("width 30", {"width": 30}),
    ("bad boundary", {"boundary": "wrap"}),
    ("smoothing 2", {"events": [{"kind": "stroke", "turn": 3, "points": [[1, 1], [5, 5]], "smoothing": 2}]}),
    ("valid: three kinds at a turn", {"events": [{"kind": "branch", "turn": 3, "seed": 1},
                                                 {"kind": "controls", "turn": 3, "reading": "first"},
                                                 {"kind": "stroke", "turn": 3, "points": [[1, 1], [5, 5]]}]}),
]


def part_reject(results):
    out, bad = [], 0
    for name, params in REJECT:
        try:
            SRC.Params(**params)
            py_ok = True
        except Exception:  # noqa: BLE001
            py_ok = False
        try:
            run_rust(params)
            rs_ok = True
        except RuntimeError:
            rs_ok = False
        agree = py_ok == rs_ok
        bad += not agree
        out.append({"name": name, "python_accepts": py_ok, "rust_accepts": rs_ok, "agree": agree})
        print(f"  {'ok ' if agree else 'BAD'} {name}: python {'accepts' if py_ok else 'rejects'}, rust {'accepts' if rs_ok else 'rejects'}")
    print(f"reject: {len(out) - bad} of {len(out)} agree")
    results["reject"] = out


def part_bench(results):
    rows = []
    cases = [
        ("defaults, 12 turns", {}),
        ("defaults, 64 turns", {"turns": 64}),
        ("first, 64 turns", {"reading": "first", "turns": 64}),
        ("shapes, contain, 64 turns", {"reading": "shapes", "boundary": "contain", "turns": 64}),
        ("relations, fit, 64 turns", {"reading": "relations", "boundary": "fit", "turns": 64}),
        ("encounters, 12 turns", {"reading": "encounters"}),
        ("encounters, 64 turns", {"reading": "encounters", "turns": 64}),
        ("encounters, contain, 64 turns", {"reading": "encounters", "boundary": "contain", "turns": 64}),
        ("bench session: 3 strokes, controls, 2 branches, 64 turns",
         session(27, "responsive", "contain", 64, strokes=(4, 20, 41),
                 controls=((9, {"reading": "encounters"}), (30, {"reading": "responsive"})), branches=((25, 99), (50, 0)))),
        ("bench session: 3 strokes, encounters, 24 turns", session(21, "encounters", "clip", 24, strokes=(3, 9, 15))),
    ]
    print("bench: min of 5; Python runs all 64 turns whatever `turns` is (its trajectory), Rust stops at `turns`")
    for name, params in cases:
        _, py_s, _ = run_python(params, 5)
        _, rs_s, _ = run_rust(params, 5)
        full = dict(params, turns=64)
        _, rs64, _ = run_rust(full, 5)
        rows.append({"case": name, "python_ms": py_s * 1e3, "rust_ms": rs_s * 1e3, "rust_64_ms": rs64 * 1e3,
                     "speedup": py_s / rs_s, "speedup_like_for_like": py_s / rs64})
        print(f"  {name:58s} python {py_s * 1e3:8.1f} ms   rust {rs_s * 1e3:7.2f} ms   rust@64 {rs64 * 1e3:7.2f} ms"
              f"   x{py_s / rs_s:6.0f} (x{py_s / rs64:5.0f} like for like)")
    results["bench"] = rows


def py_process(params):
    """`extra.process` exactly as axibridge/door.py builds it for a bench preview."""
    pp = SRC.Params(**params)
    run = SRC.trajectory(pp)
    turn = min(int(getattr(pp, SRC.time_axis)), len(run.steps) - 1)
    meta = run.metadata[turn] if run.metadata else {}
    keys = [k for k, v in run.telemetry[turn].items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    trace = {k: [float(t.get(k)) if isinstance(t.get(k), (int, float)) else None for t in run.telemetry[:turn + 1]] for k in keys}
    return json.loads(json.dumps({**meta, "turn": turn, "telemetry": run.telemetry[turn], "trace": trace}))


def part_process(results):
    """The bench's trace and step report: Rust's `process_report` against the door's."""
    f = common.SCRATCH / f"rs2r-process-{os.getpid()}.json"
    same, out = 0, []
    for name, params in spread():
        f.write_text(json.dumps(params))
        # the shared command (homeostat's too): `process ID PARAMS_FILE [ITERS]` -> {"report", "min_s"}
        r = subprocess.run([str(common.BIN), "process", MID, str(f)], capture_output=True, text=True)
        try:
            py = py_process(params)
        except Exception:  # noqa: BLE001
            py = None
        rs = json.loads(r.stdout)["report"] if r.returncode == 0 else None
        ok = py == rs
        same += ok
        if not ok:
            print(f"  DIFF {name}: python {json.dumps(py)[:300]}\n       rust   {json.dumps(rs)[:300]}")
        out.append({"name": name, "equal": ok})
    print(f"process: {same} of {len(out)} step reports equal (metadata, telemetry, trace)")
    # the switch: with AXENGINE_RS2R=0 the engine has no report (the app then asks the door)
    f.write_text("{}")
    off = subprocess.run([str(common.BIN), "process", MID, str(f)], capture_output=True, text=True,
                         env=dict(os.environ, AXENGINE_RS2R="0"))
    print(f"process: with AXENGINE_RS2R=0 {'no report (ok)' if off.returncode != 0 else 'A REPORT (wrong)'}")
    results["process"] = {"equal": same, "of": len(out)}


# --- sheets -----------------------------------------------------------------------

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


def sheet(set_id, desc, cases, cell_w=400):
    pad, label_h, head = 14, 34, 60
    cell_h = max(int(round(c["size"][1] / c["size"][0] * cell_w)) for c in cases)
    cols, rows = 4, 4
    W = pad + cols * (cell_w + pad) + pad
    H = head + rows * (cell_h + label_h + pad) + pad
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    d.text((pad, 12), f"second_reading  set {set_id}: {desc}", fill=INK, font=font(22))
    d.text((pad, 38), "each pair: Python (the door today) left, Rust right; 'identical' = every coordinate bit for bit",
           fill=TX2, font=font(15))
    for k, c in enumerate(cases):
        r, pair = divmod(k, 2)
        y = head + r * (cell_h + label_h + pad)
        for side, (img_paths, secs, st) in enumerate(((c["py"], c["py_s"], c["py_stats"]),
                                                     (c["rs"], c["rs_s"], c["rs_stats"]))):
            x = pad + (pair * 2 + side) * (cell_w + pad)
            pic = draw(img_paths, c["size"], cell_w)
            im.paste(pic, (x, y))
            d.rectangle([x, y, x + pic.width - 1, y + pic.height - 1], outline=TX2)
            who = "Python" if side == 0 else ("Rust, identical" if c["identical"] else "Rust, differs")
            d.text((x, y + pic.height + 4), f"seed {c['seed']} {who}  {secs * 1000:.1f} ms",
                   fill=INK if side == 0 else RED, font=font(14))
            d.text((x, y + pic.height + 19), f"{st['strokes']} strokes, {st['length_mm'] / 1000:.2f} m ink",
                   fill=TX2, font=font(13))
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{set_id}.png"
    im.quantize(colors=32, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(f, optimize=True)
    return f


def part_sheets(results):
    rows = []
    for set_id, desc, base in SETS:
        cases = []
        for seed in SEEDS:
            params = set_params(base, seed)
            py, py_s, doc = run_python(params, 3)
            rs, rs_s, _ = run_rust(params, 3)
            size = (doc.width, doc.height)
            c = {"seed": seed, "py": py, "rs": rs, "py_s": py_s, "rs_s": rs_s, "size": size,
                 "py_stats": stats(py), "rs_stats": stats(rs), "identical": identical(py, rs)}
            if not c["identical"]:
                c["distance"] = point_distance(py, rs)
            cases.append(c)
        f = sheet(set_id, desc, cases)
        n_id = sum(c["identical"] for c in cases)
        print(f"  {f.relative_to(common.REPO)}: {n_id} of 8 identical")
        rows.append({"set": set_id, "desc": desc, "identical": n_id,
                     "cases": [{k: v for k, v in c.items() if k not in ("py", "rs")} for c in cases]})
    results["sheets"] = rows


def main(argv):
    build()
    what = argv[1] if len(argv) > 1 else "all"
    if what == "one":
        rec = compare_one("one", json.loads(argv[2]))
        print(json.dumps({k: v for k, v in rec.items() if k != "params"}, indent=1))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    rf = OUT / "results.json"
    results = json.loads(rf.read_text()) if rf.exists() else {}
    if what in ("all", "reject"):
        part_reject(results)
    if what in ("all", "compare"):
        part_compare(results, verbose="-v" in argv)
    if what in ("all", "process"):
        part_process(results)
    if what in ("all", "bench"):
        part_bench(results)
    if what in ("all", "sheets"):
        part_sheets(results)
    rf.write_text(json.dumps(results, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv)
