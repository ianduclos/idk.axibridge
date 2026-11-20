"""Compositor parity: `compose::resolve_project` vs Python, on real projects.

    .venv/bin/python native/engine/parity/parity.py --compose [-v]
    .venv/bin/python native/engine/parity/compose.py [-v] [NAME ...]

For every non-snapshot project in ~/AxidrawProjects, a scratch COPY is loaded
into a private Session (never saved) and resolved with `Session.resolved()`
(default master t). The call it makes into `compose.resolve_project` is
recorded: the project, the source geometry per layer, the pens. Rust gets the
same three (project as `model_dump(mode="json")`, pens as line diameters,
geometry as raw f64) plus the project's assets folder, and resolves without
caches. A project passes only if every resolved layer has the same paths,
`filled` flags and coordinates as raw IEEE-754 bits. A project whose resolve
needs something not ported (an unported generator or effect of a visible
layer, a tween) is reported with its blockers instead.

Times: Python `compose.resolve_project(project, geo, pens)` with no caches
(the same work Rust does), min of 3, vs Rust min of 3, single thread.
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import collections
import json
import struct
import subprocess
import sys
import time

import numpy as np

SCR = common.SCRATCH / "compose"
SCR.mkdir(parents=True, exist_ok=True)


def _str(s: str) -> bytes:
    b = s.encode()
    return struct.pack("<I", len(b)) + b


def record(project_dir):
    """-> (session result, project json, diameters, geo, python time) or raises"""
    import capture
    from axibridge import compose
    s = capture.load_session(project_dir)
    seen = {}
    real = compose.resolve_project

    def spy(project, source_geometry, pens, *a, **k):
        seen.update(project=project, geo=dict(source_geometry), pens=pens)
        return real(project, source_geometry, pens, *a, **k)

    compose.resolve_project = spy
    try:
        res = s.resolved()
    finally:
        compose.resolve_project = real
    return s, res, seen


def py_time(seen, reps=3):
    from axibridge import compose
    best = float("inf")
    for _ in range(reps):
        t0 = time.perf_counter()
        compose.resolve_project(seen["project"], seen["geo"], seen["pens"])
        best = min(best, time.perf_counter() - t0)
    return best


def request(seen, assets_dir: str) -> bytes:
    pj = seen["project"].model_dump(mode="json")
    dia = {k: p.line_diameter_mm for k, p in seen["pens"].items()}
    geo = seen["geo"]
    parts = [b"AXCP0001", _str(json.dumps(pj)), _str(json.dumps(dia)), struct.pack("<I", len(geo))]
    for lid, paths in geo.items():
        parts.append(_str(lid) + common.encode_paths(paths))
    parts.append(_str(assets_dir))
    return b"".join(parts)


def decode(buf: bytes):
    pos = 0
    (n,) = struct.unpack_from("<I", buf, pos)
    pos += 4
    out = {}
    for _ in range(n):
        (k,) = struct.unpack_from("<I", buf, pos)
        pos += 4
        lid = buf[pos:pos + k].decode()
        pos += k
        (m,) = struct.unpack_from("<Q", buf, pos)
        pos += 8
        paths = []
        for _ in range(m):
            filled, c = struct.unpack_from("<BQ", buf, pos)
            pos += 9
            paths.append((np.frombuffer(buf, dtype="<f8", count=2 * c, offset=pos).reshape(c, 2), bool(filled)))
            pos += 16 * c
        out[lid] = paths
    return out


def compare(py: dict, rs: dict) -> str | None:
    if list(py) != list(rs):
        return f"layer ids/order differ: {list(py)} vs {list(rs)}"
    for lid, paths in py.items():
        got = rs[lid]
        if len(paths) != len(got):
            return f"layer {lid}: {len(paths)} paths vs {len(got)}"
        for i, (p, (arr, filled)) in enumerate(zip(paths, got)):
            want = np.asarray(p.points, dtype="<f8").reshape(-1, 2)
            if p.filled != filled:
                return f"layer {lid} path {i}: filled {p.filled} vs {filled}"
            if want.shape != arr.shape:
                return f"layer {lid} path {i}: {len(want)} points vs {len(arr)}"
            if want.tobytes() != arr.tobytes():
                d = float(np.max(np.abs(want - arr)))
                return f"layer {lid} path {i}: coordinates differ (max {d:.3g} mm)"
    return None


def run_rust(req, out, py_res, given=False, iters=3):
    """-> (info, None | why) ; info None = the CLI failed (why = stderr)"""
    if out.exists():
        out.unlink()
    args = [str(common.BIN), "compose", str(req), str(out), str(iters)] + (["given"] if given else [])
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode:
        return None, r.stderr.strip()[:300]
    info = json.loads(r.stdout.strip().splitlines()[-1])
    if "unsupported" in info:
        return info, None
    return info, compare(py_res, decode(out.read_bytes()))


def synthetic_projects(rng):
    """Projects built to exercise every compositor branch with ported effects:
    occluders (filled even-odd nests, stroke bands, dots, signed margins),
    group channels, draw / receives flags, nested group transforms and
    visibility, -0.0 transforms, regions cut / continuous, pens."""
    import math
    from axibridge.model import Path

    def walk(n, x, y, step):
        a = rng.uniform(0, 6.3)
        pts = [(x, y)]
        for _ in range(n - 1):
            a += rng.gauss(0, 0.6)
            x += step * math.cos(a)
            y += step * math.sin(a)
            pts.append((x, y))
        return pts

    def ring(cx, cy, r, n=24, jag=0.3):
        pts = [(cx + r * (1 - jag * rng.random()) * math.cos(2 * math.pi * i / n),
                cy + r * (1 - jag * rng.random()) * math.sin(2 * math.pi * i / n)) for i in range(n)]
        return pts + [pts[0]]

    def geometry():
        paths = [Path(points=walk(rng.choice([2, 10, 80]), rng.uniform(60, 240), rng.uniform(40, 170),
                                  rng.choice([0.5, 2.0])))
                 for _ in range(rng.choice([3, 12, 40]))]
        if rng.random() < 0.6:
            cx, cy = rng.uniform(100, 200), rng.uniform(70, 150)
            paths += [Path(points=ring(cx, cy, r), filled=True) for r in (40, 25, 10)]
        if rng.random() < 0.5:
            paths.append(Path(points=[(rng.uniform(80, 220), rng.uniform(50, 160))]))
        if rng.random() < 0.3:
            paths.append(Path(points=ring(150, 100, 30, n=5, jag=0.0)[:3] + [ring(150, 100, 30, n=5, jag=0.0)[0]],
                              filled=True))  # a degenerate / bowtie-ish ring
        return paths

    effects = [[], [], [{"effect": "coherent_jitter", "params": {}}],
               [{"effect": "freehand", "params": {"amplitude": 0.4}}],
               [{"effect": "freehand", "params": {}, "enabled": False}]]
    out = []
    for k in range(40):
        n = rng.choice([2, 3, 5, 7])
        layers, geo = [], {}
        for i in range(n):
            lid = f"L{k}x{i}"
            ang = rng.choice([0.0, 0.0, 0.3, -1.1])
            sc = rng.choice([1.0, 1.0, 0.8, 1.25])
            tf = {"a": sc * math.cos(ang), "b": sc * math.sin(ang), "c": -sc * math.sin(ang),
                  "d": sc * math.cos(ang), "e": rng.choice([-0.0, 0.0, 12.5, -7.0]), "f": rng.choice([0.0, 4.0])}
            lay = {"id": lid, "name": lid, "source": {"type": "svg"}, "transform": tf,
                   "effects": rng.choice(effects), "occluder": rng.random() < 0.5,
                   "receives_occlusion": rng.random() < 0.85, "draw": rng.random() < 0.9,
                   "occlusion_margin_mm": rng.choice([0.0, 0.0, 0.8, -0.3]),
                   "occlude_groups": rng.choice([[], [], ["A"], ["A", "B"]]),
                   "receives_groups": rng.choice([[], [], ["A"], ["B"]]),
                   "pen_id": rng.choice([None, "fine", "fat"]),
                   "visible": rng.random() < 0.92}
            if rng.random() < 0.15:
                lay["effect_seed"] = rng.randrange(2 ** 32)
            if i == n - 1 and rng.random() < 0.35:
                lay.update(region=True, occluder=False, region_boundary=rng.choice(["cut", "continuous"]),
                           effects=[{"effect": "coherent_jitter", "params": {"amplitude": 1.5}}])
            layers.append(lay)
            geo[lid] = geometry()
        groups = []
        if n >= 3 and rng.random() < 0.5:
            groups = [{"id": f"G{k}", "transform": {"a": 1.0, "b": 0.0, "c": 0.0, "d": 1.0, "e": 5.0, "f": -3.0},
                       "visible": rng.random() < 0.85},
                      {"id": f"H{k}", "parent_id": f"G{k}",
                       "transform": {"a": 0.0, "b": 1.0, "c": -1.0, "d": 0.0, "e": 300.0, "f": 0.0}}]
            layers[0]["group_id"] = f"G{k}"
            layers[1]["group_id"] = f"H{k}"
        out.append(({"name": f"synthetic-{k}", "layers": layers, "groups": groups,
                     "guide": {"x": 1.5, "y": 4.0, "width": 297.0, "height": 210.0}}, geo))
    return out


def synthetic(verbose) -> int:
    import random
    from axibridge import compose
    from axibridge.stores import Pen
    rng = random.Random(4242)
    pens = {"fine": Pen(id="fine", name="fine", line_diameter_mm=0.1),
            "fat": Pen(id="fat", name="fat", line_diameter_mm=0.8)}
    bad = n_ok = n_err = 0
    for pj, geo in synthetic_projects(rng):
        project = compose.Project(**pj)
        try:
            res = compose.resolve_project(project, geo, pens)
        except Exception as e:  # noqa: BLE001
            res = e
        seen = {"project": project, "geo": geo, "pens": pens}
        req, out = SCR / "req-syn.bin", SCR / "rep-syn.bin"
        req.write_bytes(request(seen, ""))
        if isinstance(res, Exception):
            info, why = run_rust(req, out, {}, iters=1)
            if info is None:
                n_err += 1
                continue
            bad += 1
            print(f"  DIFF {pj['name']}: python raised {res!r}, rust did not")
            continue
        info, why = run_rust(req, out, res, iters=1)
        if info is None or why or "unsupported" in info:
            bad += 1
            print(f"  DIFF {pj['name']}: {why or info}")
        else:
            n_ok += 1
            if verbose:
                print(f"  ok {pj['name']}")
    print(f"synthetic projects: {n_ok} identical, {n_err} raise in both, {bad} differ")
    return bad


def main(argv) -> int:
    verbose = "-v" in argv
    only = [a for a in argv if not a.startswith("-")]
    common.load_modules()
    subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=common.ENGINE, check=True)
    blockers = collections.Counter()
    identical, differ, failed, rows, given_ok = [], [], [], [], []
    if not only or "synthetic" in only:
        bad = synthetic(verbose)
        if bad:
            differ.append(("synthetic", f"{bad} cases"))
    for f in common.project_files():
        src_dir = f.parent
        name = str(src_dir.relative_to(common.PROJECTS_SRC))
        if only and not any(o in name for o in only):
            continue
        try:
            s, res, seen = record(src_dir)
        except Exception as e:  # noqa: BLE001
            failed.append((name, f"python: {type(e).__name__}: {e}"))
            print(f"  FAIL {name}: python raised {type(e).__name__}: {str(e)[:120]}")
            continue
        copy = common.copy_project(src_dir)
        assets = copy / "assets"
        req = SCR / "req.bin"
        out = SCR / "rep.bin"
        req.write_bytes(request(seen, str(assets) if assets.is_dir() else ""))
        if out.exists():
            out.unlink()
        info, why = run_rust(req, out, res)
        if info is None:
            failed.append((name, why))
            print(f"  FAIL {name}: rust: {why}")
            continue
        if "unsupported" in info:
            for b in info["unsupported"]:
                blockers[b] += 1
            # compositor-only: Python's generated geometry as given sources
            ginfo, gwhy = run_rust(req, out, res, given=True)
            if ginfo is None or "unsupported" in ginfo:
                state = "blocked by effects/tweens" if ginfo else f"FAIL {gwhy}"
            elif gwhy:
                state = f"compositor DIFF: {gwhy}"
                differ.append((name, gwhy))
            else:
                state = "compositor identical given Python's sources"
                given_ok.append(name)
            print(f"  blocked {name}: {', '.join(info['unsupported'])}  [{state}]")
            continue
        if why:
            differ.append((name, why))
            print(f"  DIFF {name}: {why}")
            continue
        pt = py_time(seen)
        npts = sum(len(p.points) for ps in res.values() for p in ps)
        nl = len(seen["project"].layers)
        rows.append((name, nl, npts, pt, info["min_s"]))
        identical.append(name)
        if verbose:
            print(f"  ok {name}")
    print(f"\nreal projects: {len(identical)} resolve fully in Rust, identical; {len(given_ok)} more "
          f"identical given Python's generated sources; {len(differ)} differ; {len(failed)} failed")
    if rows:
        print("\n| project | layers | resolved points | Python | Rust | speedup |\n|---|---|---|---|---|---|")
        for name, nl, npts, pt, rt in rows:
            print(f"| {name} | {nl} | {npts:,} | {pt * 1e3:.1f} ms | {rt * 1e3:.2f} ms | {pt / rt:.0f}x |")
    if blockers:
        print("\nblocking modules (projects blocked by each):")
        for b, n in blockers.most_common():
            print(f"  {n:3d}  {b}")
    return 1 if (differ or failed) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
