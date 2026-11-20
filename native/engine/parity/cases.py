"""Parity cases: per ported module, the inputs and the params grid.

The grid is built from the PYTHON model (the reference), never from the port:
  * defaults (`{}`);
  * every bounded numeric field alone at its low and its high bound
    (clamped by the module's LIMITS entry where a bound is unreasonable to
    run, e.g. a 0.1 mm step over a whole sheet in pure Python);
  * every bool flipped, every Literal option;
  * all fields at their low bounds together, and all at their high bounds;
  * RANDOM_SETTINGS random settings drawn from a fixed seed;
  * real stored params: generator params read from copies of the owner's
    projects; effect params come with their captured real inputs.
"""
from __future__ import annotations

import json
import math
import random
import typing

import numpy as np

import common

RANDOM_SETTINGS = 6

# ---------------------------------------------------------------------------
# inputs
# ---------------------------------------------------------------------------


def synthetic(target_vertices: int, seed: int = 0) -> list[tuple[list, bool]]:
    """Smooth curves on the bed, ~0.5 mm spacing: closed (half filled)
    ellipses with first==last, open Lissajous strokes, open spirals."""
    rng = np.random.default_rng(target_vertices + seed)
    paths, total, k = [], 0, 0
    while total < target_vertices:
        cx, cy = rng.uniform(30, 270), rng.uniform(30, 190)
        n = int(rng.integers(60, 400))
        t = np.linspace(0.0, 1.0, n)
        kind = k % 3
        if kind == 0:
            a, b = rng.uniform(5, 25), rng.uniform(5, 25)
            th = 2 * math.pi * t
            pts = [(float(x), float(y)) for x, y in zip(cx + a * np.cos(th), cy + b * np.sin(th))]
            pts[-1] = pts[0]
            filled = bool(rng.random() < 0.5)
        elif kind == 1:
            fa, fb, ph = rng.integers(1, 4), rng.integers(1, 4), rng.uniform(0, 3)
            xs = cx + 20 * np.sin(2 * math.pi * fa * t + ph)
            ys = cy + 15 * np.sin(2 * math.pi * fb * t)
            pts = [(float(x), float(y)) for x, y in zip(xs, ys)]
            filled = False
        else:
            r = 2 + 18 * t
            th = 6 * math.pi * t
            pts = [(float(cx + rr * math.cos(a)), float(cy + rr * math.sin(a))) for rr, a in zip(r, th)]
            filled = False
        paths.append((pts, filled))
        total += len(pts)
        k += 1
    return paths


def edge_paths() -> list[tuple[list, bool]]:
    """The awkward shapes effects must survive."""
    sq = [(10.0, 10.0), (30.0, 10.0), (30.0, 30.0), (10.0, 30.0), (10.0, 10.0)]
    return [
        ([(5.0, 5.0)], False),                                         # a dot
        ([(1.0, 2.0), (41.5, 2.25)], False),                           # one segment
        ([(0.0, 0.0), (10.0, 0.0), (0.0, 0.0)], False),                # back and forth (not closed)
        (sq, True),                                                    # filled square
        (sq, False),                                                   # closed, unfilled
        ([(50.0, 50.0), (50.0, 50.0), (60.0, 50.0), (60.0, 50.0), (60.0, 61.0)], False),  # duplicates
        ([(70.0, 70.0), (70.05, 70.0), (70.1, 70.02)], False),         # shorter than any step
        ([(0.0, 100.0), (299.0, 100.0)], False),                       # long straight line
        ([(100.0, 100.0), (110.0, 100.0), (120.0, 100.0), (130.0, 100.0)], False),  # collinear
        ([(200.0, 20.0), (210.0, 25.0), (200.0, 20.0), (210.0, 25.0), (200.0, 20.0)], True),  # degenerate "closed"
        ([(-20.0, -15.5), (-3.0, -40.0), (12.0, -7.0)], False),        # negative coordinates
    ]


CTX_SYN = {"layer_id": "synthetic", "translation": (12.5, -7.25), "seed": 2_987_654_321,
           "page": (0.0, 0.0, 297.0, 210.0), "line_diameter_mm": 0.3}
CTX_ZERO = {"layer_id": "", "translation": (0.0, 0.0), "seed": 0, "page": None, "line_diameter_mm": 0.2}


def effect_inputs(eid: str, real: bool = True) -> list[dict]:
    """[{label, paths, ctx, stored}] for an effect: synthetic + edge + captured real."""
    small = synthetic(3_000, seed=1) + edge_paths()
    out = [{"label": "synthetic ~3k + edges", "paths": small, "ctx": CTX_SYN},
           {"label": "edges, zero ctx", "paths": edge_paths(), "ctx": CTX_ZERO}]
    if real:
        import capture
        for c in capture.load(eid):
            out.append({"label": c["label"], "paths": c["paths"], "ctx": c["ctx"], "stored": c["params"]})
    return out


def stored_source_params(sid: str) -> list[tuple[str, dict]]:
    """Generator params stored in the owner's projects (read-only, deduplicated)."""
    seen, out = set(), []
    for f in common.project_files():
        d = json.loads(f.read_text())
        for layer in d.get("layers", []):
            src = layer.get("source") or {}
            if src.get("type") == "generator" and src.get("generator") == sid:
                key = json.dumps(src.get("params") or {}, sort_keys=True)
                if key not in seen:
                    seen.add(key)
                    out.append((f"{f.parent.name} (stored)", src.get("params") or {}))
    return out


# ---------------------------------------------------------------------------
# params grid from the Python model
# ---------------------------------------------------------------------------

#: per-module clamps on the grid's ranges: {field: (lo, hi)} — "within reason"
LIMITS: dict[str, dict[str, tuple[float, float]]] = {
    "smoothen": {"resolution": (0.1, 5.0)},
    "freehand": {"step": (0.1, 2.0)},
    "flowfield": {"separation": (1.0, 20.0), "width": (10, 250), "height": (10, 250),
                  "step": (0.4, 5.0)},
    "lissajous": {"points_per_turn": (32, 4096), "turns": (0.1, 20)},
}


def _bounds(field):
    lo = hi = None
    for m in field.metadata:
        for attr, kind in (("ge", "lo"), ("gt", "lo"), ("le", "hi"), ("lt", "hi")):
            v = getattr(m, attr, None)
            if v is not None:
                if kind == "lo":
                    lo = v
                else:
                    hi = v
    return lo, hi


def _kind(field):
    ann = field.annotation
    if ann is bool:
        return "bool"
    if ann is int:
        return "int"
    if ann is float:
        return "float"
    if typing.get_origin(ann) is typing.Literal:
        return "literal"
    return "other"


def params_grid(Params, mid: str) -> list[tuple[str, dict]]:
    lim = LIMITS.get(mid, {})
    fields = Params.model_fields
    grid: list[tuple[str, dict]] = [("defaults", {})]
    lows, highs = {}, {}
    for name, f in fields.items():
        k = _kind(f)
        if k in ("int", "float"):
            lo, hi = _bounds(f)
            if name in lim:
                lo, hi = lim[name]
            if lo is None or hi is None:
                continue
            if k == "int":
                lo, hi = math.ceil(lo), math.floor(hi)
            lows[name], highs[name] = lo, hi
            grid.append((f"{name}=lo", {name: lo}))
            grid.append((f"{name}=hi", {name: hi}))
        elif k == "bool":
            grid.append((f"{name}={not f.default}", {name: not f.default}))
        elif k == "literal":
            for opt in typing.get_args(f.annotation):
                if opt != f.default:
                    grid.append((f"{name}={opt}", {name: opt}))
    if lows:
        grid.append(("all lo", dict(lows)))
        grid.append(("all hi", dict(highs)))
    rng = random.Random(20261120)
    for i in range(RANDOM_SETTINGS):
        s = {}
        for name, f in fields.items():
            k = _kind(f)
            if name in lows:
                s[name] = rng.randint(lows[name], highs[name]) if k == "int" else rng.uniform(lows[name], highs[name])
            elif k == "bool":
                s[name] = rng.random() < 0.5
            elif k == "literal":
                s[name] = rng.choice(typing.get_args(f.annotation))
        grid.append((f"random {i}", s))
    return grid


#: params Python must REJECT (and so must the port): a value beyond a bound,
#: an int field given a fraction, a wrong type
def invalid_params(Params) -> list[dict]:
    out = []
    for name, f in Params.model_fields.items():
        k = _kind(f)
        lo, hi = _bounds(f)
        if k in ("int", "float") and hi is not None:
            out.append({name: hi + 1})
        if k == "int":
            out.append({name: 1.5})
        if k in ("int", "float"):
            out.append({name: [1]})
        if k == "literal":
            out.append({name: "__nope__"})
    return out


# ---------------------------------------------------------------------------
# geometry-as-params sources: synthetic captured params (the grid runs on
# top of each base: {**base, **setting})
# ---------------------------------------------------------------------------

def _walk(rng, n, x0, y0, step, lo=(-10.0, -10.0), hi=(310.0, 228.0), with_t=False):
    pts, x, y, t = [], x0, y0, 0.0
    for _ in range(n):
        x = min(max(x + rng.uniform(-step, step), lo[0]), hi[0])
        y = min(max(y + rng.uniform(-step, step), lo[1]), hi[1])
        t += rng.choice([0.0, rng.uniform(0.001, 0.05)])
        pts.append([round(x, 3), round(y, 3)] + ([round(t, 4)] if with_t else []))
    return pts


def _pen_subpaths(rng, k, empty=False):
    sps = []
    for i in range(k):
        anchors = []
        for _ in range(rng.randint(1 if i == 0 else 2, 8)):
            a = {"x": rng.uniform(-350, 650), "y": rng.uniform(-250, 470)}
            for h in ("in_handle", "out_handle"):
                r = rng.random()
                if r < 0.6:
                    a[h] = [rng.uniform(-40, 40), rng.uniform(-40, 40)]
                elif r < 0.8:
                    a[h] = None
            if rng.random() < 0.3:
                a["join"] = rng.choice(["corner", "smooth", "symmetric"])
            anchors.append(a)
        sps.append({"anchors": anchors, "closed": rng.random() < 0.5,
                    "kind": rng.choice(["bezier", "curvature"])})
    if empty:
        sps.append({"anchors": []})
    return sps


def bases(mid: str) -> list[tuple[str, dict]]:
    rng = random.Random(f"bases-{mid}")
    if mid == "pen":
        return [("12 subpaths", {"subpaths": _pen_subpaths(rng, 12)}),
                ("tight handles", {"subpaths": [{"anchors": [{"x": 10, "y": 10, "out_handle": [0, 1e-9]},
                                                              {"x": 10, "y": 10, "in_handle": [0, 0]}]}]}),
                ("with an empty subpath (raises)", {"subpaths": _pen_subpaths(rng, 3, empty=True)}),
                ("2001 anchors (raises)", {"subpaths": [{"anchors": [{"x": i % 300, "y": 5} for i in range(2001)]}]})]
    if mid == "territory":
        strokes = [_walk(rng, rng.randint(1, 400), rng.uniform(0, 300), rng.uniform(0, 218), 2.0)
                   for _ in range(30)]
        return [("30 strokes, alias", {"strokes": strokes, "recipe": {"continue": 1.25, "seed": 7, "zz": 1},
                                       "engine": "v10"}),
                ("budget overflow", {"strokes": [_walk(rng, 130_000, 150, 100, 0.3) for _ in range(2)]}),
                ("bad recipe (raises)", {"recipe": {"ink": 101}})]
    if mid == "mosca2":
        part = lambda i, vis=True: {  # noqa: E731
            "id": f"p{i}", "label": f"part {i}", "kind": rng.choice(["territory", "flowing", "response"]),
            "visible": vis, "strokes": [_walk(rng, rng.randint(0, 200), 150, 100, 1.5, (0, 0), (300, 218))
                                        for _ in range(8)]}
        hist = {"id": "h", "label": "x", "before": [_walk(rng, 20, 50, 50, 1, (0, 0), (300, 218))],
                "events": [{"t_ms": 10.5, "kind": "contact"}], "settings": {"seed": 4}}
        return [("4 parts + history", {"parts": [part(0), part(1, False), part(2), part(3)], "history": [hist]}),
                ("extra key (raises)", {"parts": [part(0)], "bogus": 1}),
                ("off-bed point (raises)", {"parts": [{"id": "a", "label": "", "kind": "flowing",
                                                       "strokes": [[[1, 2], [300.5, 3]]]}]})]
    if mid == "drawing":
        strokes = [_walk(rng, rng.randint(1, 300), rng.uniform(0, 300), rng.uniform(0, 218), 3.0, with_t=True)
                   for _ in range(20)] + [[]]
        return [("20 strokes", {"strokes": strokes}),
                ("tube", {"strokes": strokes, "render": "velocity_tube", "keep_centerline": True}),
                ("too dense (raises)", {"strokes": [[[1, 1, 0]] * 50_001]})]
    return []
