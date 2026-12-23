"""Round 18, free: contours by number (tightening arcs, r17_free_taut) and layouts."""
import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent))
import r18_lib as R
from r17_free_taut import *
from shapely import Polygon, LineString, Point
T = "r18-free"
def con(seed, W, at, deg=0., flip=False):
    "Contour `seed`: longest side W, its middle at `at`, turned. Returns the area."
    p = good(np.random.default_rng(seed)).copy(); p[:, 0] *= -1 if flip else 1; a = np.radians(deg); p = p @ A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); lo, hi = p.min(0), p.max(0)
    return shapely.make_valid(Polygon((p - (lo + hi) / 2) * W / (hi - lo).max() + A(at, float))).buffer(0)
def whole(g): return max(shapely.get_parts(g), key=lambda q: q.area)
def move(g, at, deg=0., k=1.):
    "The same area somewhere else: its middle at `at`, turned, k times as large."
    c = A(g.centroid.coords[0]); a = np.radians(deg); M = k * A([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]); return shapely.transform(g, lambda q: (q - c) @ M.T + A(at, float))
def paper(g, size=L.A2, m=10.): return g & shapely.box(m, m, size[0] - m, size[1] - m)
def board(fs, out, cols=3, w=620):
    from PIL import Image, ImageDraw
    I = [Image.open(f).convert("RGB") for f in fs]; h = 0; X = []; x = y = 8
    for i in I:
        i.thumbnail((w, 460)); 
    rows_ = [I[k:k + cols] for k in range(0, len(I), cols)]; Z = Image.new("RGB", (max(sum(i.width + 10 for i in r) for r in rows_) + 8, sum(max(i.height for i in r) + 26 for r in rows_) + 8), "#8a8a8a"); d = ImageDraw.Draw(Z); n = 0
    for r in rows_:
        x = 8
        for i in r: Z.paste(i, (x, y)); d.text((x, y + i.height + 4), Path(fs[n]).stem.replace("plain-", ""), fill="white"); x += i.width + 10; n += 1
        y += max(i.height for i in r) + 26
    Z.save(out)
if __name__ == "__main__":
    from PIL import Image, ImageDraw
    from multiprocessing import Pool
    Z = Image.new("RGB", (2500, 1900), "#FFFCF0"); d = ImageDraw.Draw(Z); n = 0; seed = int(sys.argv[1])
    while n < 48:
        p = good(np.random.default_rng(seed)); seed += 1
        if p is None: continue
        ox, oy = n % 8 * 310 + 12, n // 8 * 312 + 24
        for g in shapely.get_parts(shapely.make_valid(Polygon(p))):
            if g.geom_type == "Polygon": d.polygon([tuple(v) for v in shapely.get_coordinates(g.exterior) * .55 + [ox, oy]], fill="#1C1A17")
        d.text((ox, oy - 14), str(seed - 1), fill="#A00"); n += 1
    print(seed); Z.save(SC + "lib.png")
