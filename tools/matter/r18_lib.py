"""Round 18: as r14_lib (look, save, crop, check), with at most FOUR pens on a sheet, a pen being one colour in one width.
    import r18_lib as L;  L.look(...), L.save(...), L.plain(name, [areas or lists of areas], thread)   plain black silhouettes, for judging a layout
"""
import r14_lib as _l
from r14_lib import *
_l.PENS = 4; PENS = 4
def plain(name, shapes, thread, size=A2, grey=("#100F0F", "#575653", "#878580", "#343331", "#B7B5AC")):
    "work/plain-<name>.png: flat shapes only, one grey each, overlaps darker. Not a sheet; only for judging outlines and where things sit."
    from PIL import Image, ImageDraw, ImageChops
    k = 2; im = Image.new("RGB", (int(size[0] * k), int(size[1] * k)), "#FFFCF0")
    for i, g in enumerate(shapes):
        l = Image.new("RGB", im.size, "white"); d = ImageDraw.Draw(l)
        for p in getattr(g, "geoms", [g]):
            if p.geom_type != "Polygon" or p.is_empty: continue
            d.polygon([(x * k, y * k) for x, y in p.exterior.coords], fill=grey[i % len(grey)])
            for r in p.interiors: d.polygon([(x * k, y * k) for x, y in r.coords], fill="white")
        im = ImageChops.multiply(im, l)
    f = OUT / thread / "work" / f"plain-{name}.png"; f.parent.mkdir(parents=True, exist_ok=True); im.save(f); return f
