"""Evidence for a generator whose Rust drawing parts from Python's (Ian's rule: the same kind of
drawing is acceptable where exactness is expensive): eight settings drawn by Python and by Rust
side by side, and the numbers that say how far they part.

    .venv/bin/python native/engine/parity/rsgen_sheets.py MODULE [NAME] [--cases JSON] [--assets DIR]

Without --cases the module's eight settings come from CASES below. Writes
`parity/sheets-rsgen/NAME.png` (rows = settings; Python left, Rust right, one shared frame per
row; filled rings shaded even-odd, every line drawn thin) and `NAME.md`: per row the path and
vertex counts, ink length, the bounding boxes, the Hausdorff distance between the two drawings'
linework (mm), and for filled output the even-odd area that only one side covers, as a share
of Python's area.
"""
from __future__ import annotations

import json
import sys

import common  # noqa: F401  (before any axibridge import)
import numpy as np
import parity
from PIL import Image, ImageChops, ImageDraw

OUT = common.ENGINE / "parity" / "sheets-rsgen"
PAPER = (0xFF, 0xFC, 0xF0)   # Flexoki paper
INK = (0x10, 0x0F, 0x0F)     # Flexoki black
FILL = (0xE6, 0xE4, 0xD9)    # Flexoki base-100
CELL = 520                   # px per drawing, the longer side

_SENTENCE = "Sphinx of black quartz,\njudge my vow."
CASES: dict[str, list[dict]] = {
    "text_fill": [
        {"text": _SENTENCE},
        {"text": "Bold & heavy 0123", "weight": 1000.0},
        {"text": "light italic slant", "weight": 300.0, "slant": -15.0},
        {"text": "casual mono {a@b}", "mono": 1.0, "casual": 1.0},
        {"text": "goggle oO8%", "size": 40.0, "weight": 800.0, "casual": 0.5},
        {"text": "coarse curves Sg", "size": 30.0, "flatten_tol": 1.0},
        {"text": "fine curves Sg", "size": 30.0, "flatten_tol": 0.02, "weight": 650.0},
        {"text": "naïve café — ✓ äöü ÆØ", "tracking_mm": 1.5, "line_spacing": 2.0, "slant": -7.0},
    ],
}


def _paths(doc):
    layers = doc[0]
    return [(np.asarray(pts, dtype=float).reshape(-1, 2), bool(f)) for _l in layers for pts, f in _l[3]]


def _stats(paths):
    n = len(paths)
    v = sum(len(p) for p, _ in paths)
    ink = sum(float(np.hypot(*np.diff(p, axis=0).T).sum()) for p, _ in paths if len(p) > 1)
    pts = np.concatenate([p for p, _ in paths]) if paths else np.zeros((0, 2))
    bbox = (pts.min(0).tolist() + pts.max(0).tolist()) if len(pts) else None
    return {"paths": n, "vertices": v, "ink_mm": ink, "bbox": bbox}


def _evenodd(paths):
    from shapely.geometry import Polygon
    region = None
    for p, filled in paths:
        if not filled or len(p) < 4:
            continue
        poly = Polygon(p).buffer(0)
        region = poly if region is None else region.symmetric_difference(poly)
    return region


def _compare(py, rs):
    from shapely.geometry import MultiLineString
    out = {}
    lp = [p for p, _ in py if len(p) > 1]
    lr = [p for p, _ in rs if len(p) > 1]
    if lp and lr:
        out["hausdorff_mm"] = MultiLineString(lp).hausdorff_distance(MultiLineString(lr))
    a, b = _evenodd(py), _evenodd(rs)
    if a is not None and b is not None and a.area > 0:
        out["xor_area_share"] = a.symmetric_difference(b).area / a.area
    return out


def _draw(paths, frame, scale, size):
    x0, y0 = frame
    img = Image.new("RGB", size, PAPER)
    tf = lambda p: [((x - x0) * scale + 10, (y - y0) * scale + 10) for x, y in p]  # noqa: E731
    mask = Image.new("1", size, 0)
    for p, filled in paths:
        if filled and len(p) >= 3:
            tmp = Image.new("1", size, 0)
            ImageDraw.Draw(tmp).polygon(tf(p), fill=1)
            mask = ImageChops.logical_xor(mask, tmp)
    img.paste(Image.new("RGB", size, FILL), mask=mask)
    d = ImageDraw.Draw(img)
    for p, _ in paths:
        if len(p) > 1:
            d.line(tf(p), fill=INK, width=1)
    return img


def main(argv) -> int:
    args = [a for a in argv if not a.startswith("--")]
    mid = args[0]
    name = args[1] if len(args) > 1 else mid
    cases = json.loads(argv[argv.index("--cases") + 1]) if "--cases" in argv else CASES[mid]
    assets = argv[argv.index("--assets") + 1] if "--assets" in argv else ""
    parity.build()
    common.load_modules()
    inst = parity.py_module("source", mid)
    rows, lines = [], [f"# {name}: Python (left) vs Rust (right)\n",
                        "| # | params | identical | paths py/rs | vertices py/rs | ink mm py/rs | "
                        "Hausdorff mm | xor area |", "|---|---|---|---|---|---|---|---|"]
    for i, params in enumerate(cases):
        st_py, py = parity.run_python("source", inst, params, assets=assets)
        st_rs, rs, _ = parity.run_rust("source", mid, params, assets=assets)
        if st_py != "ok" or st_rs != "ok":
            lines.append(f"| {i + 1} | `{json.dumps(params)}` | python {st_py}, rust {st_rs} | | | | | |")
            continue
        same = parity.compare(py, rs)["ok"]
        pp, rp = _paths(py), _paths(rs)
        sp, sr, c = _stats(pp), _stats(rp), _compare(pp, rp)
        lines.append(f"| {i + 1} | `{json.dumps(params, ensure_ascii=False)}` | {'yes' if same else 'no'} | "
                     f"{sp['paths']}/{sr['paths']} | {sp['vertices']}/{sr['vertices']} | "
                     f"{sp['ink_mm']:.1f}/{sr['ink_mm']:.1f} | {c.get('hausdorff_mm', float('nan')):.4f} | "
                     f"{c['xor_area_share'] * 100:.3f}% |" if "xor_area_share" in c else
                     f"| {i + 1} | `{json.dumps(params, ensure_ascii=False)}` | {'yes' if same else 'no'} | "
                     f"{sp['paths']}/{sr['paths']} | {sp['vertices']}/{sr['vertices']} | "
                     f"{sp['ink_mm']:.1f}/{sr['ink_mm']:.1f} | {c.get('hausdorff_mm', float('nan')):.4f} | - |")
        boxes = [s["bbox"] for s in (sp, sr) if s["bbox"]]
        if not boxes:
            continue
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        scale = (CELL - 20) / max(x1 - x0, y1 - y0, 1e-9)
        size = (int((x1 - x0) * scale) + 20, int((y1 - y0) * scale) + 20)
        rows.append((i + 1, _draw(pp, (x0, y0), scale, size), _draw(rp, (x0, y0), scale, size), same))
    OUT.mkdir(parents=True, exist_ok=True)
    if rows:
        w = max(a.width for _, a, _, _ in rows)
        h = sum(a.height + 8 for _, a, _, _ in rows)
        sheet = Image.new("RGB", (2 * w + 40, h + 8), (0xCE, 0xCD, 0xC3))
        y = 8
        for k, a, b, same in rows:
            sheet.paste(a, (8, y))
            sheet.paste(b, (w + 32, y))
            d = ImageDraw.Draw(sheet)
            d.text((12, y + 2), f"{k} python", fill=INK)
            d.text((w + 36, y + 2), f"{k} rust" + (" (identical)" if same else ""), fill=INK)
            y += a.height + 8
        sheet.save(OUT / f"{name}.png")
    (OUT / f"{name}.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
