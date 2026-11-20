"""GEOS operation parity: the engine's `geom::poly` vs shapely directly.

    .venv/bin/python native/engine/parity/parity.py --poly [-v]
    .venv/bin/python native/engine/parity/poly.py [-v]

Checked before any polygon module, on geometry (never through a module). Each
case is a small register program (see `axengine poly`); Python runs it with the
shapely calls the engine makes, Rust with `geom::poly`. Geometry results are
compared as little-endian 2-D WKB (so every coordinate as raw IEEE-754 bits,
and the geometry type / part / ring structure), predicates as booleans,
measures as f64 bit patterns. A case where shapely raises must fail in Rust.

  build     Polygon / LineString / Point / box construction, ring auto-closure
  buffer    lines, points, valid and self-intersecting polygons, holes, at
            distances 0, +-0.01..5 mm, every cap / join style, quad_segs 1..16,
            mitre limits; and `g.buffer(d)` with the METHOD's defaults
            (quad_segs=16, unlike `shapely.buffer`'s 8)
  boolean   union / difference / intersection / symmetric_difference of random
            polygons and buffers,
            lines minus / within masks (occlusion and regions), unary_union of
            2..60 buffered strokes (stroke-band masks)
  predicate covers / contains / intersects, plain and prepared
  simplify  rings, eroded polygons (topology-preserving) and lines (Douglas-Peucker)
  measure   is_valid, is_empty, area, length, bounds, representative_point,
            project / interpolate(normalized)
  real      the same operations on real paths captured from copies of the
            owner's projects (capture-*.pkl in the scratch dir)
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import json
import math
import pickle
import random
import subprocess
import sys

import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

SCR = common.SCRATCH / "poly"
SCR.mkdir(parents=True, exist_ok=True)

CAPS = {1: "round", 2: "flat", 3: "square"}
JOINS = {1: "round", 2: "mitre", 3: "bevel"}


def run_py(steps):
    regs = []
    for s in steps:
        op = s[0]
        if op == "polygon":
            v = Polygon(s[1])
        elif op == "polygon_holes":
            v = Polygon(s[1], s[2])
        elif op == "line":
            v = LineString(s[1])
        elif op == "point":
            v = Point(s[1], s[2])
        elif op == "box":
            v = box(*s[1:5])
        elif op == "buffer":
            v = regs[s[1]].buffer(s[2], quad_segs=s[3], cap_style=CAPS[s[4]],
                                  join_style=JOINS[s[5]], mitre_limit=s[6])
        elif op == "buffer_method":
            v = regs[s[1]].buffer(s[2])  # the METHOD's own defaults (quad_segs=16)
        elif op == "union":
            v = regs[s[1]].union(regs[s[2]])
        elif op == "difference":
            v = regs[s[1]].difference(regs[s[2]])
        elif op == "intersection":
            v = regs[s[1]].intersection(regs[s[2]])
        elif op == "symmetric_difference":
            v = regs[s[1]].symmetric_difference(regs[s[2]])
        elif op == "simplify":
            v = regs[s[1]].simplify(s[2])
        elif op == "simplify_dp":
            v = regs[s[1]].simplify(s[2], preserve_topology=False)
        elif op == "unary_union":
            v = unary_union([regs[i] for i in s[1]])
        elif op == "prepare":
            shapely.prepare(regs[s[1]])
            v = True
        elif op in ("covers", "contains", "intersects"):
            v = bool(getattr(regs[s[1]], op)(regs[s[2]]))
        elif op == "is_valid":
            v = bool(regs[s[1]].is_valid)
        elif op == "is_empty":
            v = bool(regs[s[1]].is_empty)
        elif op == "area":
            v = [regs[s[1]].area]
        elif op == "length":
            v = [regs[s[1]].length]
        elif op == "bounds":
            v = list(regs[s[1]].bounds)
        elif op == "repr_point":
            v = regs[s[1]].representative_point()
        elif op == "project":
            v = [regs[s[1]].project(regs[s[2]])]
        elif op == "interpolate":
            v = regs[s[1]].interpolate(s[2], normalized=True)
        elif op == "part":
            v = shapely.get_parts(regs[s[1]])[s[2]]
        elif op == "ring":
            g = regs[s[1]]
            v = g.exterior if s[2] == 0 else g.interiors[s[2] - 1]
            v = shapely.linearrings(v.coords)
        else:
            raise ValueError(op)
        regs.append(v)
    return regs[-1]


def encode(v):
    import struct
    if isinstance(v, bool):
        return {"bool": v}
    if isinstance(v, list):
        return {"f64": [str(struct.unpack("<Q", struct.pack("<d", x))[0]) for x in v]}
    return {"wkb": shapely.to_wkb(v, hex=False, byte_order=1, output_dimension=2).hex()}


# --- geometry generators ------------------------------------------------------

def walk(rng, n, step, x0=150.0, y0=100.0):
    x, y, a = x0, y0, rng.uniform(0, 2 * math.pi)
    pts = [(x, y)]
    for _ in range(n - 1):
        a += rng.gauss(0, 0.7)
        d = step * rng.uniform(0.2, 1.5)
        x += d * math.cos(a)
        y += d * math.sin(a)
        pts.append((x, y))
        if rng.random() < 0.03:
            pts.append((x, y))  # consecutive duplicate
    return pts


def star(rng, n, r, cx=150.0, cy=100.0, jag=0.5):
    out = []
    for i in range(n):
        t = 2 * math.pi * i / n
        rr = r * (1 - jag * rng.random())
        out.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
    out.append(out[0])
    return out


def soup(rng, n, r, cx=150.0, cy=100.0):
    pts = [(cx + rng.uniform(-r, r), cy + rng.uniform(-r, r)) for _ in range(n)]
    return pts + [pts[0]]


def bowtie(cx, cy, s):
    return [(cx - s, cy - s), (cx + s, cy + s), (cx + s, cy - s), (cx - s, cy + s), (cx - s, cy - s)]


STYLES = [(8, 1, 1, 5.0), (16, 1, 1, 5.0), (1, 1, 1, 5.0), (3, 1, 1, 5.0), (8, 2, 2, 5.0),
          (8, 3, 3, 5.0), (8, 2, 2, 2.0), (4, 1, 3, 5.0), (8, 3, 2, 1.0)]


def synthetic_cases(rng):
    cases = []
    # build + ring closure + raising constructors
    cases += [[["polygon", [(0, 0), (1, 0), (1, 1)]]], [["polygon", [(0, 0), (1, 0), (0, 0)]]],
              [["line", [(0, 0)]]], [["line", [(1, 1), (1, 1)]]], [["box", 3.5, -1.0, 7.25, 9.0]],
              [["point", 1e-300, -0.0]], [["polygon", bowtie(0, 0, 1)], ["is_valid", 0]],
              [["polygon_holes", star(rng, 20, 30), [star(rng, 12, 8, jag=0.1)]]]]
    for k in range(60):
        line = walk(rng, rng.choice([2, 3, 5, 20, 120, 400]), rng.choice([0.05, 0.5, 3.0, 12.0]))
        d = rng.choice([0.0, 0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0])
        st = STYLES[k % len(STYLES)]
        cases.append([["line", line], ["buffer", 0, d, *st]])
        cases.append([["line", line], ["buffer", 0, -0.3, *st]])
        cases.append([["point", line[0][0], line[0][1]], ["buffer", 0, d or 0.1, *st]])
        cases.append([["line", line], ["buffer_method", 0, d or 0.1]])
        cases.append([["point", line[-1][0], line[-1][1]], ["buffer_method", 0, d or 0.1]])
        cases.append([["line", line], ["length", 0]])
        cases.append([["line", line], ["bounds", 0]])
    for k in range(60):
        p = star(rng, rng.choice([5, 12, 40, 200]), rng.uniform(1, 60), jag=rng.choice([0.0, 0.3, 0.9]))
        q = soup(rng, rng.choice([4, 6, 12, 30]), rng.uniform(1, 40))
        st = STYLES[k % len(STYLES)]
        for poly in (p, q):
            cases.append([["polygon", poly], ["is_valid", 0]])
            cases.append([["polygon", poly], ["buffer_method", 0, 0.0]])
            cases.append([["polygon", poly], ["buffer_method", 0, rng.choice([-0.3, 0.8])]])
            cases.append([["polygon", poly], ["buffer", 0, 0.0, 8, 1, 1, 5.0]])
            cases.append([["polygon", poly], ["buffer", 0, rng.choice([-2.0, -0.5, 0.2, 1.5, 4.0]), *st]])
            cases.append([["polygon", poly], ["area", 0]])
            cases.append([["polygon", poly], ["buffer", 0, 0.0, 8, 1, 1, 5.0], ["repr_point", 1]])
        # nested even-odd: union / difference chains as build_mask does
        cases.append([["polygon", p], ["polygon", q], ["buffer", 1, 0.0, 8, 1, 1, 5.0], ["union", 0, 2]])
        cases.append([["polygon", p], ["polygon", q], ["buffer", 1, 0.0, 8, 1, 1, 5.0], ["difference", 0, 2]])
        cases.append([["polygon", p], ["polygon", q], ["buffer", 1, 0.0, 8, 1, 1, 5.0], ["intersection", 0, 2]])
        cases.append([["polygon", p], ["polygon", q], ["buffer", 1, 0.0, 8, 1, 1, 5.0], ["contains", 0, 2]])
        cases.append([["polygon", p], ["repr_point", 0], ["covers", 0, 1]])
        cases.append([["polygon", p], ["polygon", q], ["buffer", 1, 0.0, 8, 1, 1, 5.0],
                      ["symmetric_difference", 0, 2]])
        tol = rng.choice([0.01, 0.05, 0.1, 1.0])
        cases.append([["polygon", p], ["ring", 0, 0], ["simplify", 1, tol]])
        cases.append([["polygon", p], ["buffer", 0, -1.0, 8, 1, 2, 3.0], ["simplify", 1, tol]])
        cases.append([["line", walk(rng, 200, 0.4)], ["simplify_dp", 0, tol]])
        cases.append([["box", 10, 10, 290, 200], ["polygon", p], ["difference", 0, 1]])
    # stroke-band masks, line clipping (occlusion / regions), prepared predicates
    for k in range(80):
        n = rng.choice([2, 5, 20, 60])
        strokes = [walk(rng, rng.choice([2, 8, 60]), rng.choice([0.5, 4.0]),
                        rng.uniform(100, 200), rng.uniform(60, 140)) for _ in range(n)]
        prog = [["line", s] for s in strokes]
        half = rng.choice([0.1, 0.25, 0.005])
        prog += [["buffer", i, half, 8, 1, 1, 5.0] for i in range(n)]
        prog.append(["unary_union", list(range(n, 2 * n))])
        m = len(prog) - 1
        cases.append(prog)
        margin = rng.choice([0.5, -0.05, 2.0])
        cases.append(prog + [["buffer", m, margin, 8, 1, 1, 5.0]])
        subj = walk(rng, rng.choice([2, 30, 300]), rng.choice([0.3, 3.0]), 150, 100)
        base = prog + [["line", subj]]
        li = len(base) - 1
        cases.append(base + [["difference", li, m]])
        cases.append(base + [["intersection", li, m]])
        cases.append(base + [["intersects", m, li]])
        cases.append(base + [["prepare", m], ["intersects", m, li]])
        cases.append(base + [["prepare", m], ["point", *subj[0]], ["covers", m, li + 2]])
        cases.append(base + [["point", *subj[-1]], ["covers", m, li + 1]])
        cases.append(base + [["difference", li, m], ["part", li + 1, 0]])
        cases.append(base + [["intersection", li, m], ["interpolate", li + 1, 0.5], ["project", li, li + 2]])
        cases.append(base + [["project", li, li - 1 if li else 0]] if False else base + [["interpolate", li, 0.25]])
    return cases


def real_cases(rng, limit_paths=1500):
    cases = []
    paths = []
    for f in sorted(common.SCRATCH.glob("capture-*.pkl")):
        for call in pickle.loads(f.read_bytes()):
            for pts, filled in call["paths"]:
                if len(pts) >= 2:
                    paths.append(([tuple(map(float, p)) for p in pts], filled))
    if not paths:
        return cases
    rng.shuffle(paths)
    paths = paths[:limit_paths]
    for pts, filled in paths[:400]:
        closed = len(pts) >= 4 and pts[0] == pts[-1]
        if filled and closed:
            cases.append([["polygon", pts], ["is_valid", 0]])
            cases.append([["polygon", pts], ["buffer", 0, 0.0, 8, 1, 1, 5.0]])
            cases.append([["polygon", pts], ["area", 0]])
        cases.append([["line", pts], ["buffer", 0, rng.choice([0.1, 0.25, 0.35]), 8, 1, 1, 5.0]])
        cases.append([["line", pts], ["buffer_method", 0, rng.choice([0.05, 0.1, 0.4])]])
    # masks from groups of real strokes, then real lines clipped by them
    for k in range(60):
        group = rng.sample(paths, rng.choice([3, 10, 40]))
        prog = [["line", p] for p, _ in group]
        prog += [["buffer", i, 0.1, 8, 1, 1, 5.0] for i in range(len(group))]
        prog.append(["unary_union", list(range(len(group), 2 * len(group)))])
        m = len(prog) - 1
        cases.append(prog)
        for subj, _ in rng.sample(paths, 3):
            base = prog + [["line", subj]]
            li = len(base) - 1
            cases.append(base + [["difference", li, m]])
            cases.append(base + [["intersection", li, m]])
            cases.append(base + [["prepare", m], ["intersects", m, li]])
    return cases


def main(argv) -> int:
    verbose = "-v" in argv
    rng = random.Random(20261120)
    groups = {"synthetic": synthetic_cases(rng), "real": real_cases(rng)}
    subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=common.ENGINE, check=True)
    bad_total = 0
    for name, cases in groups.items():
        spec = SCR / f"spec-{name}.json"
        out = SCR / f"out-{name}.json"
        spec.write_text(json.dumps({"cases": cases}))
        r = subprocess.run([str(common.BIN), "poly", str(spec), str(out)], capture_output=True, text=True)
        if r.returncode:
            print(r.stderr)
            return 1
        rust = json.loads(out.read_text())
        bad = 0
        for i, (case, got) in enumerate(zip(cases, rust)):
            try:
                want = encode(run_py(json.loads(json.dumps(case))))
            except Exception as e:  # noqa: BLE001
                want = {"err": f"{type(e).__name__}: {e}"}
            ok = (("err" in want) == ("err" in got)) and ("err" in want or want == got)
            if not ok:
                bad += 1
                if verbose or bad <= 5:
                    ops = [s[0] for s in case]
                    print(f"  DIFF {name}#{i} {ops[-3:]}: py={str(want)[:160]} rust={str(got)[:160]}")
        n_geom = sum(1 for c in cases)
        print(f"{name:10s} {n_geom:5d} cases  {'identical' if not bad else f'{bad} differ'}"
              f"  ({sum(1 for g in rust if 'err' in g)} raise in both)" if not bad else
              f"{name:10s} {n_geom:5d} cases  {bad} differ")
        bad_total += bad
    print(f"GEOS {shapely.geos_capi_version_string} (shapely {shapely.__version__})")
    return 1 if bad_total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
