"""e16. Crossing: a few big areas that share every edge, found the way of skin's waxed sheets (lines that run until they meet another), with my skin growing in from the edge in one area and plain or mixed long marks in the others.
python r22_cover_3.py film first | try | keep"""
import r21_skin_div as V, r20_skin_pic as SP
import sys
from pathlib import Path
WK = Path("/Users/ianduclos/_SecondBrain/02_Areas/_Coding/idk.axibridge/.local/matter/out/r22-cover/work")
def film_page(a, n=30):
    from PIL import Image, ImageDraw
    import shapely
    k = .33; Z = Image.new("RGB", (6 * 204, 5 * 204), "#888"); pal = ("#3F7F55", "#EBD88C", "#2A2533", "#C9694A", "#B7C3E6", "#FFFCF0", "#7E4E98", "#999999")
    for q in range(n):
        s = a + q; z = V.LY if s % 2 else (420., 594.); C = V.film(s, z, 5 + s % 5); im = Image.new("RGB", (int(z[0] * k), int(z[1] * k)), "#FFFCF0"); d = ImageDraw.Draw(im); pa = shapely.box(9, 9, z[0] - 9, z[1] - 9); o = sorted(range(len(C)), key=lambda i: -C[i].intersection(pa).area)
        for r, i in enumerate(o):
            for p in shapely.get_parts(C[i].intersection(pa)):
                if p.geom_type == "Polygon" and p.area > 5: d.polygon([(x * k, y * k) for x, y in p.exterior.coords], fill=pal[r % 8]); e = p.representative_point(); d.text((e.x * k - 3, e.y * k - 5), str(i), fill="red")
        d.text((3, 3), str(s), fill="magenta"); Z.paste(im, (q % 6 * 204, q // 6 * 204))
    Z.save(WK / f"3-film-{a}.png")
if __name__ == "__main__" and sys.argv[1] == "film": film_page(int(sys.argv[2]))
def areas(seed, order, show_=False):
    from r21_skin_bath import merge
    z = V.LY if seed % 2 else (420., 594.); C = V.film(seed, z, 5 + seed % 5); P = merge(C, {i: k for k, i in enumerate(order)}, z, (5., 10., 10.)); return z, [(g.buffer(-.4, join_style=2, mitre_limit=4), s) for g, s in P]
def cross(ink=("#CBD5D3", "#E0A440", "#4A62A6", "#2A2134")):
    from r22_cover_1 import grown, Mat, long_, crop, H
    from scipy.ndimage import distance_transform_edt as edt, gaussian_filter as gf
    import numpy as np, shapely
    z, P = areas(305, [0, 1, 5, 3, 2, 4]); z = tuple(int(v) for v in z); print([(s, round(g.area)) for g, s in P]); by = {s: [g for g, t in P if t == s] for s in range(7)}; M = Mat(z, 10.)
    S, _ = grown(z, by[0], ink, fast=.3, lean=.6, uneven=.45, deep=58., sd=31, at=(.44, .3, .12), long=((8, 36), (6, 26), (5, 20), (4, 15)))
    # area -> [(pen, amount, direction)]: 1 plain, 5 dark and thin, 3 two inks over each other, 4 plain light, 2 bare
    W = (1.5, 1., 1., .7); lay_ = {1: [(1, .86, .62)], 2: [(2, .7, 1.95), (3, .95, 2.05)], 3: [(2, .82, -.35), (3, .5, -.12)], 5: [(0, .84, .22)], 4: []}; mid, big = M.fract(34, 5, 3), M.fract(130, 6, 2)
    for s, L_ in lay_.items():
        for g in by[s]:
            shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y); d = edt(np.pad(on, 20, mode="edge"))[20:-20, 20:-20] * H; rim = np.arctan2(*np.gradient(gf(np.minimum(d, 12), 2))) + np.pi / 2
            for k, am, an in L_:
                w = W[k]; t = am * (1 + .10 * mid + (.22 * big if len(L_) > 1 and k == 3 else 0)); S += long_(np.where(on & (d > .5 * w), t, 0).clip(0, 1.08) * M.on, np.where(d < 1.1 * w, rim, an + .14 * M.noise(90, 9 + k)), w, ink[k], 500000, (16, 100), .05, 40 + 7 * s + k, 1.9 if w > .8 else 1.4)
    return crop(S, (10, 10, z[0] - 20, z[1] - 20)), z
if __name__ == "__main__" and sys.argv[1] in ("try", "keep"):
    import r18_lib as L18
    from r22_cover_1 import look12, T12
    S, z = cross()
    if sys.argv[1] == "try": look12("e16", S, z, [(250, 120)])
    else: L18.save("e16-one-area-grown", S, "Six areas that share every edge, found by lines that ran until they met another. In the largest a skin grew in from the edges and left the middle bare; the others are plain, dark, mixed or paper.", T12, z)
