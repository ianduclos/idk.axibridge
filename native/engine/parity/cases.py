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


def nested_shapes() -> list[tuple[list, bool]]:
    """Filled rings for the polygon effects: a ring with a hole and an island
    inside the hole (even-odd), a concave star, a comb with deep notches,
    a bow-tie (invalid: buffer(0)), and two overlapping discs."""
    def circle(cx, cy, r, n=48):
        pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        return pts + [pts[0]]
    star = [(150 + (30 if i % 2 == 0 else 11) * math.cos(math.pi * i / 7),
             60 + (30 if i % 2 == 0 else 11) * math.sin(math.pi * i / 7)) for i in range(14)]
    comb = [(200.0, 150.0)]
    for k in range(6):
        x = 200.0 + 10 * k
        comb += [(x + 3.0, 150.0), (x + 3.0, 110.0), (x + 7.0, 110.0), (x + 7.0, 150.0)]
    comb += [(262.0, 150.0), (262.0, 160.0), (200.0, 160.0), (200.0, 150.0)]
    return [(circle(60, 60, 40), True), (circle(60, 60, 22), True), (circle(60, 60, 8), True),
            (star + [star[0]], True), (comb, True),
            ([(20.0, 150.0), (60.0, 190.0), (60.0, 150.0), (20.0, 190.0), (20.0, 150.0)], True),
            (circle(120, 170, 20), True), (circle(135, 175, 18), True)]


def spiral_shapes() -> list[tuple[list, bool]]:
    """Filled shapes a spiral fill walks: a 120 mm square, a C (long and
    thin), a 96-gon circle (the arc engine's case), an annulus (a hole) and a
    dumbbell that splits in two as it erodes."""
    def circle(cx, cy, r, n=96):
        pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        return pts + [pts[0]]
    sq = [(10.0, 10.0), (130.0, 10.0), (130.0, 130.0), (10.0, 130.0), (10.0, 10.0)]
    c_shape = []
    for i in range(41):
        a = math.radians(40 + 280 * i / 40)
        c_shape.append((200 + 45 * math.cos(a), 60 + 45 * math.sin(a)))
    for i in range(41):
        a = math.radians(320 - 280 * i / 40)
        c_shape.append((200 + 30 * math.cos(a), 60 + 30 * math.sin(a)))
    c_shape.append(c_shape[0])
    bell = [(150.0, 150.0), (190.0, 150.0), (190.0, 165.0), (200.0, 165.0), (200.0, 150.0), (240.0, 150.0),
            (240.0, 200.0), (200.0, 200.0), (200.0, 185.0), (190.0, 185.0), (190.0, 200.0), (150.0, 200.0),
            (150.0, 150.0)]
    return [(sq, True), (c_shape, True), (circle(70, 175, 30), True), (circle(270, 160, 25, 64), True),
            (circle(270, 160, 9, 64), True), (bell, True)]


def effect_inputs(eid: str, real: bool = True) -> list[dict]:
    """[{label, paths, ctx, stored}] for an effect: synthetic + edge + captured real."""
    small = synthetic(3_000, seed=1) + edge_paths()
    out = [{"label": "synthetic ~3k + edges", "paths": small, "ctx": CTX_SYN},
           {"label": "edges, zero ctx", "paths": edge_paths(), "ctx": CTX_ZERO}]
    if eid == "ribbon":
        # open strokes with sharp turns, near-reversals, a loop and short hops
        # (corner envelopes, self masks, edge balancing)
        zig = [(20.0 + 6 * i, 40.0 + (8.0 if i % 2 else 0.0)) for i in range(12)]
        hair = [(150.0, 60.0), (190.0, 61.0), (150.5, 62.5), (185.0, 75.0)]
        loop = [(100.0 + 25 * math.cos(a / 10), 140.0 + 25 * math.sin(a / 10)) for a in range(0, 70)]
        out.append({"label": "sharp turns / reversal / loop", "ctx": CTX_SYN,
                    "paths": [(zig, False), (hair, False), (loop, False), ([(5.0, 5.0), (5.4, 5.1)], False)]})
    if eid in ("hatch_fill", "contract_expand", "offset_fill_v2", "bitmap"):
        out.append({"label": "nested / concave / invalid rings", "paths": nested_shapes(), "ctx": CTX_SYN})
    if eid == "bitmap":
        bed = [(2.0, 3.0), (295.0, 3.0), (295.0, 207.0), (2.0, 207.0), (2.0, 3.0)]
        out.append({"label": "bed-sized filled rect (fill cap) + spiral shapes", "ctx": CTX_SYN,
                    "paths": [(bed, True)] + spiral_shapes()})
    if eid == "offset_fill_v2":
        out.append({"label": "spiral shapes", "paths": spiral_shapes(), "ctx": CTX_SYN})
    if eid == "hand":
        # closed rings (seams, folds at concave corners, the bow-tie's own crossing), spirals
        out.append({"label": "nested / concave rings + spiral shapes", "ctx": CTX_SYN,
                    "paths": nested_shapes() + spiral_shapes()})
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
    grid += EXTRA_GRID.get(mid, [])
    return grid


#: per-module settings added to the generic grid (combinations it does not reach)
EXTRA_GRID: dict[str, list[tuple[str, dict]]] = {
    "hand": [("hokusai, wander", {"hand": "hokusai", "wander": True}),
             ("nastaliq, stray 8, bend 6", {"hand": "nastaliq", "stray_mm": 8.0, "bend_mm": 6.0}),
             ("trail_beetle, step 0.15", {"hand": "trail_beetle", "step": 0.15}),
             ("river_oxbow, wander, stray 12", {"hand": "river_oxbow", "wander": True, "stray_mm": 12.0}),
             ("dancer_anna, seed 777", {"hand": "dancer_anna", "seed": 777}),
             ("pinned (current)", {"hand": "matisse", "pin": "matisse@3b4643415073"}),
             ("stale pin", {"hand": "matisse", "pin": "matisse@000000000000"}),
             ("pin of another hand", {"hand": "aaron", "pin": "matisse@3b4643415073"}),
             ("unknown hand", {"hand": "no_such_hand"}),
             ("bad hand id", {"hand": "Matisse!"}),
             ("bad pin", {"pin": "matisse"})],
    "bitmap": [("blocks, cell 0.5", {"style": "blocks", "cell": 0.5}),
               ("blocks, cell 25", {"style": "blocks", "cell": 25.0}),
               ("blocks, cell 1.3, hollow", {"style": "blocks", "cell": 1.3, "solid": False}),
               ("blocks, cell 3.7", {"style": "blocks", "cell": 3.7}),
               ("lines, cell 0.5", {"cell": 0.5}), ("lines, cell 7.25", {"cell": 7.25})],
    "offset_fill_v2": [
        ("arc, spacing 4", {"engine": "arc", "spacing": 4.0}),
        ("arc, round joins, rings", {"engine": "arc", "join_style": "round", "spiral": False}),
        ("arc, bevel, round centre .6", {"engine": "arc", "join_style": "bevel", "round_center": 0.6}),
        ("arc, fine tol, blend 0", {"engine": "arc", "tolerance": 0.01, "blend": 0.0, "spacing": 3.0}),
        ("arc, coarse tol, no tail", {"engine": "arc", "tolerance": 0.5, "medial_tail": False}),
        ("arc, 1 mm, 60 rings", {"engine": "arc", "spacing": 1.0, "max_rings": 60}),
        ("round joins, round centre 1", {"join_style": "round", "round_center": 1.0}),
        ("1 mm spiral, blend 1", {"spacing": 1.0, "max_rings": 80, "blend": 1.0}),
        ("0.5 mm spiral, fine tol (budget)", {"spacing": 0.5, "max_rings": 200, "tolerance": 0.01}),
        ("spiral, no simplify, blend .9", {"simplify": 0.0, "blend": 0.9, "spacing": 3.0}),
        ("rings, round centre .5, bevel", {"spiral": False, "round_center": 0.5, "join_style": "bevel"}),
        ("coarse eps", {"pos_eq_eps": 0.01, "simplify": 0.3}),
    ],
}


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


def _magnet(rng, kind, w=240.0, h=170.0) -> dict:
    """One random magnet whose body fits a w x h frame (magnetic_field's check_fit)."""
    if kind == "bar":
        rot, length, thick = rng.uniform(-180, 180), rng.uniform(8, 60), rng.uniform(4, 24)
        c, s = abs(math.cos(math.radians(rot))), abs(math.sin(math.radians(rot)))
        xe, ye = c * length / 2 + s * thick / 2, s * length / 2 + c * thick / 2
    else:
        rot, length, thick, xe, ye = 0.0, 48.0, 12.0, 4.0, 4.0
    return {"kind": kind, "x": rng.uniform(xe + 0.01, w - xe - 0.01), "y": rng.uniform(ye + 0.01, h - ye - 0.01),
            "rotation": rot, "length": length, "thickness": thick, "strength": rng.uniform(0.1, 3.0),
            "flipped": rng.random() < 0.4, "locked": rng.random() < 0.2}


def bases(mid: str) -> list[tuple[str, dict]]:
    rng = random.Random(f"bases-{mid}")
    if mid == "pen":
        return [("12 subpaths", {"subpaths": _pen_subpaths(rng, 12)}),
                ("tight handles", {"subpaths": [{"anchors": [{"x": 10, "y": 10, "out_handle": [0, 1e-9]},
                                                              {"x": 10, "y": 10, "in_handle": [0, 0]}]}]}),
                ("with an empty subpath (raises)", {"subpaths": _pen_subpaths(rng, 3, empty=True)}),
                ("2001 anchors (raises)", {"subpaths": [{"anchors": [{"x": i % 300, "y": 5} for i in range(2001)]}]}),
                # the document's bed (A2): anchors kept to one bed-size around 594 x 420
                ("A2 bed, far anchors", {"subpaths": [{"anchors": [{"x": 100.5, "y": 100.25}, {"x": 1150.5, "y": 830.75},
                                                                   {"x": -700.0, "y": 900.0}]}], "bed_width": 594.0, "bed_height": 420.0}),
                ("custom bed 1200 x 10", {"subpaths": _pen_subpaths(rng, 3), "bed_width": 1200.0, "bed_height": 10.0})]
    if mid == "venation":
        # the grid over several seeds (a seed setting in the grid overrides its base)
        return [(f"seed {s}", {"seed": s}) for s in (0, 1, 7, 42, 2026, 99999)]
    if mid == "text_fill":
        return [("a sentence", {"text": "The quick brown fox jumps over the lazy dog, 0123456789."}),
                ("lines + blank line", {"text": "first line\n\nthird: BOX @ & %"}),
                ("outside the font", {"text": "naïve café — ✓ 日本 \x7f end"}),
                ("whitespace only (empty)", {"text": " \n\t\u3000 "}),
                ("unknown font id falls back", {"text": "fallback", "font": "no-such-font"})]
    if mid == "text":
        # the grid (every font, both families) over texts; defaults alone are the empty layer
        return [("a sentence", {"text": "The quick brown fox jumps over the lazy dog, 0123456789."}),
                ("lines + blank line", {"text": "first line\n\nthird: BOX @ & %\n  indented"}),
                ("outside the fonts", {"text": "naïve café — ✓ 日本 \x7f\x1f end~"}),
                ("whitespace only (empty)", {"text": " \n\t\u3000 "}),
                ("one char", {"text": "o"}),
                ("long line", {"text": "abcdefghijklmnopqrstuvwxyz ABCDEFGHIJKLMNOPQRSTUVWXYZ " * 6})]
    if mid == "glyphgram":
        texts = [("a sentence", "the quick brown fox jumps over the lazy dog, twice over"),
                 ("lines + blank line", "first line\n\nthird line is a good deal longer than the block is wide"),
                 ("leading/trailing spaces", "   spaced   out\twords  "),
                 ("one long word", "antidisestablishmentarianism" * 3),
                 ("outside the font", "naïve café — ✓ 日本 \x7f\x1f end"),
                 ("only unrenderable (raises)", "日本語"),
                 ("whitespace runs", "a\x1c b\u3000c \u00a0 d")]
        out = []
        for label, t in texts:
            for font in ("futural", "japanese", "music"):
                out.append((f"{label} / {font}", {"text": t, "font": font, "width": rng.choice([40.0, 160.0, 280.0]),
                                                  "size": rng.choice([5.0, 18.0, 80.0]), "seed": rng.randrange(99999)}))
        return out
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
    if mid == "brush":
        def stroke(n, mode="paint"):
            pts = _walk(rng, n, rng.uniform(0, 300), rng.uniform(0, 218), 2.5, (-5, -5), (305, 223), with_t=True)
            return {"points": pts, "mode": mode, "radius": rng.choice([0.3, 1.0, 3.5, 12.0])}
        strokes = [stroke(rng.choice([1, 2, 8, 60]), rng.choice(["paint", "paint", "erase"])) for _ in range(25)]
        return [("25 strokes, paint + erase", {"strokes": strokes}),
                ("grow + no simplify", {"strokes": strokes, "grow": 1.5, "simplify": 0.0, "smooth": 3}),
                ("shrink", {"strokes": strokes, "grow": -2.0}),
                ("erase first, empty strokes", {"strokes": [stroke(10, "erase"), {"points": []}, stroke(5)]}),
                ("all erased", {"strokes": [stroke(1), {"points": [[150, 100, 0]], "mode": "erase", "radius": 50}]}),
                ("too dense (raises)", {"strokes": [{"points": [[1, 1, 0]] * 30_001}]}),
                ("bad radius (raises)", {"strokes": [{"points": [[1, 1, 0]], "radius": 0.1}]}),
                ("bad mode (raises)", {"strokes": [{"points": [[1, 1, 0]], "mode": "smear"}]}),
                ("A2 bed, the far corner", {"strokes": strokes + [{"points": [[580.5, 410.25, 0], [610.0, 440.0, 0.2]], "radius": 3.0}], "bed_width": 594.0, "bed_height": 420.0})]
    if mid == "shape":
        def bop(n, mode):
            return {"kind": "brush", "mode": mode, "radius": rng.choice([0.5, 2.0, 8.0]),
                    "points": _walk(rng, n, rng.uniform(0, 300), rng.uniform(0, 218), 3.0, with_t=True)}
        def pop(mode, k=None):
            sp = _pen_subpaths(rng, 1)[0]
            return {"kind": "pen", "mode": mode, "anchors": sp["anchors"][:k] if k else sp["anchors"],
                    "closed": rng.random() < 0.5}
        ops = [rng.choice([bop(rng.choice([1, 5, 40]), "add"), pop("add")]) for _ in range(8)]
        ops += [bop(20, "subtract"), pop("subtract"), bop(3, "add"), pop("add", 2), pop("add", 1)]
        return [("13 ops, add + subtract", {"ops": ops}),
                ("grow, fine curves", {"ops": ops, "grow": 2.0, "flatten_tol": 0.05, "simplify": 0.0}),
                ("subtract first", {"ops": [pop("subtract"), bop(4, "add")]}),
                ("empty brush op", {"ops": [{"kind": "brush", "points": []}, pop("add")]}),
                ("no kind (raises)", {"ops": [{"points": [[1, 1, 0]]}]}),
                ("bad kind (raises)", {"ops": [{"kind": "lasso"}]}),
                ("too dense pen (raises)", {"ops": [{"kind": "pen", "anchors": [{"x": i % 300, "y": 5}
                                                                                 for i in range(2001)]}]}),
                ("A2 bed, ops in the far corner", {"ops": ops + [{"kind": "brush", "points": [[580.5, 410.25, 0], [520.0, 300.0, 0.5]], "radius": 4.0},
                                                                 {"kind": "pen", "anchors": [{"x": 500, "y": 300}, {"x": 900, "y": 300}, {"x": 700, "y": 900}]}], "bed_width": 594.0, "bed_height": 420.0})]
    if mid == "magnetic_field":
        def scene(n, kinds=("bar", "north", "south"), w=240.0, h=170.0):
            return [_magnet(rng, rng.choice(kinds), w, h) for _ in range(n)]
        many = scene(16)
        poles = scene(5, ("north", "south"))
        bars = scene(4, ("bar",))
        preset = [dict(m, x=min(max(m["x"] + rng.uniform(-3, 3), 30.0), 210.0)) for m in bars]
        return [("16 mixed magnets", {"magnets": many}),
                ("5 poles", {"magnets": poles}),
                ("4 rotated bars, presets, mixing", {"magnets": bars, "presets": [bars, preset, bars, bars],
                                                     "mix_active": True, "mix_x": 0.3,
                                                     "preset_sizes": [{"length": m["length"], "thickness": m["thickness"]}
                                                                      for m in bars]}),
                ("one north pole", {"magnets": [{"kind": "north", "x": 120.0, "y": 85.0}]}),
                ("no magnets", {"magnets": []}),
                ("17 magnets (raises)", {"magnets": scene(17, ("north",))}),
                ("body outside (raises)", {"magnets": [{"kind": "bar", "x": 5.0, "y": 85.0}]}),
                ("extra magnet key (raises)", {"magnets": [{"kind": "north", "x": 50.0, "y": 50.0, "zz": 1}]}),
                ("mixing without presets (raises)", {"mix_active": True}),
                ("preset count (raises)", {"magnets": bars, "presets": [bars[:2], None, None, None]}),
                ("preset flip mismatch (raises)",
                 {"magnets": bars, "presets": [[dict(m, flipped=not m["flipped"]) for m in bars], None, None, None]}),
                ("scatter min > max (raises)", {"scatter_strength_min": 2.0, "scatter_strength_max": 1.0}),
                ("preset sizes count (raises)", {"preset_sizes": [{"length": 20.0, "thickness": 8.0}]})]
    if mid == "drawing":
        strokes = [_walk(rng, rng.randint(1, 300), rng.uniform(0, 300), rng.uniform(0, 218), 3.0, with_t=True)
                   for _ in range(20)] + [[]]
        return [("20 strokes", {"strokes": strokes}),
                ("tube", {"strokes": strokes, "render": "velocity_tube", "keep_centerline": True}),
                ("too dense (raises)", {"strokes": [[[1, 1, 0]] * 50_001]}),
                ("A2 bed, into the far corner", {"strokes": strokes + [[[10.5, 10.25, 0.0], [550.5, 400.25, 0.5], [620.0, 440.0, 0.75]]], "bed_width": 594.0, "bed_height": 420.0}),
                ("A2 tube", {"strokes": strokes + [[[300.5, 200.0, 0.0], [590.0, 415.0, 2.0]]], "render": "velocity_tube", "bed_width": 594.0, "bed_height": 420.0})]
    if mid == "second_reading":
        # the instrument's events: a stroke (Your turn), control changes, a branch (Try another)
        def stroke(turn, n, smoothing):
            x, y, h = rng.uniform(40, 200), rng.uniform(40, 150), rng.uniform(-3, 3)
            pts = []
            for _ in range(n):
                h += rng.gauss(0, .12)
                x = min(279.0, max(1.0, x + math.cos(h) + rng.gauss(0, .05)))
                y = min(197.0, max(1.0, y + math.sin(h) + rng.gauss(0, .05)))
                pts.append([x, y])
            return {"kind": "stroke", "turn": turn, "points": pts, "smoothing": smoothing}
        session = [{"kind": "controls", "turn": 2, "reach": .9}, stroke(3, 120, .6),
                   {"kind": "branch", "turn": 6, "seed": 4021}, {"kind": "controls", "turn": 6, "reading": "encounters"},
                   stroke(6, 300, 1.0), {"kind": "controls", "turn": 9, "attention": .1, "reading": "relations"},
                   stroke(11, 60, 0)]
        return [("no events", {}), ("bench session", {"events": session, "turns": 20}),
                ("unordered events (raises)", {"events": [session[2], session[0]]})]
    return []


# ---------------------------------------------------------------------------
# image generators: assets in a folder (synthetic, and copies of real projects)
# ---------------------------------------------------------------------------

#: sources that read image assets: their cases carry an assets folder
#: ports that are the same kind of drawing, not bit-identical (Ian's rule): parity.py checks
#: their schema, invalid params and that both sides raise on the same cases; the drawings are
#: judged on `rsgen_sheets.py MODULE` (contact sheet + distances), see RESULTS-rsgen.md
APPROXIMATE = {"text_fill"}

IMAGE_SOURCES = {"image_threshold", "linescan", "subline", "margins", "squiggle_lr", "longwave", "polyspiral",
                 "waves", "halftone", "dots", "linedraw", "misremembered", "lineart_edges", "lineart_hatch"}

#: effects that read image assets: their grid runs on each image base
IMAGE_EFFECTS = {"depth_displace"}

LIMITS["image_threshold"] = {"detail": (0.3, 5.0)}
LIMITS["depth_displace"] = {"step": (0.3, 20.0)}


def synthetic_assets() -> str:
    """A folder of small synthetic assets: RGBA with soft transparency, a grey
    PNG, an odd-sized 4:2:0 JPEG, a palette PNG, a 5-frame JPEG sequence, and a
    non-image file (a "font")."""
    from PIL import Image, ImageDraw
    d = common.SCRATCH / "image-assets"
    if (d / "done").exists():
        return str(d)
    d.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)

    def scene(w, h, seed):
        r = np.random.default_rng(seed)
        im = Image.new("RGB", (w, h), (235, 228, 210))
        dr = ImageDraw.Draw(im)
        for _ in range(9):
            x0, y0 = int(r.integers(0, w)), int(r.integers(0, h))
            x1, y1 = x0 + int(r.integers(5, w // 2)), y0 + int(r.integers(5, h // 2))
            col = tuple(int(c) for c in r.integers(0, 255, 3))
            (dr.ellipse if r.random() < 0.5 else dr.rectangle)([x0, y0, x1, y1], fill=col)
        a = np.asarray(im).astype(np.int16) + r.integers(-12, 12, (h, w, 3))
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")

    s = scene(120, 90, 1).convert("RGBA")
    a = np.asarray(s).copy()
    yy, xx = np.mgrid[0:90, 0:120]
    a[..., 3] = np.clip(255 - (np.hypot(xx - 60, yy - 45) - 30) * 8, 0, 255).astype(np.uint8)
    Image.fromarray(a, "RGBA").save(d / "shapes.png")
    scene(64, 48, 2).convert("L").save(d / "grey.png")
    scene(97, 61, 3).save(d / "photo.jpg", quality=82, subsampling=2)
    scene(80, 50, 4).quantize(16).save(d / "pal.png")
    for i in range(5):
        scene(72, 40, 10 + i).save(d / f"seq#{i:04d}.jpg", quality=75)
    (d / "font.ttf").write_bytes(b"\x00\x01\x00\x00 not an image")
    (d / "done").write_text("")
    return str(d)


def image_bases(mid: str) -> list[tuple[str, dict, str]]:
    d = synthetic_assets()
    bases = [("rgba png", {"image": "shapes.png"}, d),
             ("jpeg 4:2:0, rot 90", {"image": "photo.jpg", "rotate": 90}, d),
             ("grey png, rot 270", {"image": "grey.png", "rotate": 270}, d),
             ("sequence", {"image": "seq#", "frame": 0.6}, d)]
    # the plotterfun family always works on an 800 px canvas: two bases keep
    # the grid to minutes; the other two run as extras with defaults
    if mid == "depth_displace":
        # the map placed over the synthetic paths (bed 30..270 x 30..190)
        return [("rgba png map", {"image": "shapes.png", "x": 20.0, "y": 25.0, "width": 220.0}, d),
                ("jpeg map, rot 90, normal", {"image": "photo.jpg", "rotate": 90, "x": 60.0, "y": 10.0,
                                              "direction": "path normal"}, d)]
    return bases if mid == "image_threshold" else bases[:2]


def image_extras(mid: str) -> list[tuple[str, dict, str]]:
    """One-off cases: validators, errors, every channel, palettes."""
    d = synthetic_assets()
    out = []
    if mid == "depth_displace":
        out += [("grey map, crop outside", {"image": "grey.png", "x": 50.0, "y": 40.0, "width": 90.0,
                                            "crop": "outside map", "rotate": 270}, d),
                ("alpha crop", {"image": "shapes.png", "x": 20.0, "y": 25.0, "width": 220.0,
                                "crop": "outside + transparent", "direction": "path normal"}, d),
                ("transparent crop", {"image": "shapes.png", "x": 20.0, "y": 25.0, "width": 220.0,
                                      "crop": "transparent", "background": 0.4, "bias": 0.5}, d),
                ("paper anchor", {"image": "photo.jpg", "anchor": "paper", "x": 30.0, "y": 30.0}, d),
                ("amplitude 0 (pass-through)", {"image": "photo.jpg", "amplitude": 0.0}, d),
                ("sequence", {"image": "seq#", "frame": 0.3, "x": 30.0, "width": 240.0}, d),
                ("no smoothing", {"image": "photo.jpg", "smoothing": 0.0, "x": 30.0, "width": 240.0}, d),
                ("missing map (pass-through)", {"image": "nope.png"}, d),
                ("not an image (raises)", {"image": "font.ttf"}, d)]
        return out
    if mid == "image_threshold":
        out += [("legacy threshold", {"image": "shapes.png", "threshold": 0.3}, d),
                ("legacy + threshold_max", {"image": "shapes.png", "threshold": 0.3, "threshold_max": 0.7}, d),
                ("reversed band", {"image": "photo.jpg", "threshold_min": 0.7, "threshold_max": 0.2}, d),
                ("band to white", {"image": "photo.jpg", "threshold_min": 0.4, "threshold_max": 1.0}, d),
                ("palette png", {"image": "pal.png", "smoothing": 0.37}, d)]
    else:
        if mid == "misremembered":
            # the grid's random settings mostly flatten the tone (a legitimate raise);
            # these keep the tone and vary what the module itself does
            rr = random.Random(77)
            for k in range(10):
                prm = {"image": rr.choice(["photo.jpg", "shapes.png", "grey.png"]),
                       "budget": rr.choice([10, 40, 120, 400, 800]), "detail": round(rr.random(), 3),
                       "tone": rr.choice([0.0, 0.35, 0.8, 1.0]),
                       "mass_style": rr.choice(["scribble", "blob", "off"]), "seed": rr.randint(0, 99999)}
                out.append((f"misremembered mix {k}", prm, d))
        out += [("grey png, rot 270", {"image": "grey.png", "rotate": 270}, d),
                ("sequence", {"image": "seq#", "frame": 0.6}, d),
                ("palette png", {"image": "pal.png"}, d),
                ("tone window", {"image": "photo.jpg", "tone_from": 0.25, "tone_to": 0.6}, d),
                ("tone window rescaled", {"image": "photo.jpg", "tone_from": 0.6, "tone_to": 1.0,
                                          "tone_rescale": True}, d),
                ("invert + min/max", {"image": "shapes.png", "invert": True, "min_brightness": 40,
                                      "max_brightness": 200}, d)]
    out += [("rotate 90.0", {"image": "grey.png", "rotate": 90.0}, d),
           ("rotate '90' (raises)", {"image": "grey.png", "rotate": "90"}, d),
           ("no image (raises)", {}, d),
           ("missing asset (raises)", {"image": "nope.png"}, d),
           ("not an image (raises)", {"image": "font.ttf"}, d),
           ("sequence last", {"image": "seq#", "frame": 1.0, "smoothing": 0.0}, d)]
    for ch in ("c", "m", "y", "k", "r", "g", "b", "h", "s", "l"):
        for bg in ((0.0, 0.42) if ch in "cmyk" else (1.0,)):
            extra = {"threshold_max": 0.6} if mid == "image_threshold" else {}
            out.append((f"channel {ch} bg {bg}", {"image": "shapes.png", "channel": ch, "black_generation": bg,
                                                  **extra}, d))
    return out


def stored_image_params(mid: str) -> list[tuple[str, str, dict, str]]:
    """Stored params of real layers, each with a COPY of its project's assets,
    plus a few variations on the smaller real assets."""
    seen, out = set(), []
    for f in common.project_files():
        data = json.loads(f.read_text())
        for layer in data.get("layers", []):
            src = layer.get("source") or {}
            if src.get("type") == "generator" and src.get("generator") == mid:
                params = src.get("params") or {}
                key = (f.parent.name, json.dumps(params, sort_keys=True))
                if key in seen:
                    continue
                seen.add(key)
                adir = str(common.copy_project(f.parent) / "assets")
                out.append((f"{f.parent.name} (stored)", "stored", params, adir))
                big = f.parent.name in ("stone",)  # a 12 MP photo: Python's per-pixel plates take minutes
                if not big and len([o for o in out if o[0].startswith(f.parent.name)]) == 1:
                    for sname, var in (("frame 1, s plate", {"frame": 1.0, "channel": "s", "smoothing": 2.5}),
                                       ("rot 0, invert, tone", {"rotate": 0, "invert": True, "gamma": 1.7,
                                                                "contrast": 30, "brightness": -12})):
                        out.append((f"{f.parent.name} (stored)", sname, {**params, **var}, adir))
    return out
