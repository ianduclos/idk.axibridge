"""Plain silhouettes: which way does it stand, and where does the paper cut it."""
from r17_rib_ground import *
from PIL import Image, ImageDraw
Z = Image.new("RGB", (8 * 230, 3 * 310), "#888"); D = ImageDraw.Draw(Z)
for row, sd in enumerate((124, 117, 129)):
    g = ground(sd)
    for i, a in enumerate(range(0, 360, 45)):
        q = affinity.rotate(g, a, origin="centroid"); x0, y0, x1, y1 = q.bounds; k = 1.16 * min(420 / (x1 - x0), 594 / (y1 - y0)); im = Image.new("RGB", (210, 297), "#FFFCF0"); ImageDraw.Draw(im).polygon([tuple((p - [(x0 + x1) / 2, (y0 + y1) / 2]) * k * .5 + [105, 148]) for p in shapely.get_coordinates(q.exterior)], fill="#181414"); Z.paste(im, (i * 230 + 10, row * 310 + 6)); D.text((i * 230 + 14, row * 310 + 8), f"{sd} {a}", fill="#C03E35")
Z.save(L.OUT / T / "work/stand.png")
