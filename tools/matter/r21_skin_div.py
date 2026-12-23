"Divisions of a cloth, flat, to choose from. film(seed): the round 18 way (a line runs until it meets another). hand: drawn lines."
from r20_skin_pic import *
import r17_cover_crack as CR
T21 = "r21-skin"; LY = (594., 420.)
def film(seed, size, n): return [c for c in CR.film(seed, int(size[0]), int(size[1]), n)[0] if c.area > 250]
def flat(items, out, cols=6, k=.36, pal=("#FFFCF0", "#EBD88C", "#3F7F55", "#2A2533", "#3F7F55", "#EBD88C", "#2A2533")):
    from PIL import Image, ImageDraw
    W, H_ = 594 * k + 6, 594 * k + 6; Z = Image.new("RGB", (int(cols * W), int(H_ * ((len(items) + cols - 1) // cols))), "#888")
    for q, (nm, C, size, st) in enumerate(items):
        im = Image.new("RGB", (int(size[0] * k), int(size[1] * k)), "#FFFCF0"); d = ImageDraw.Draw(im); pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); o = sorted(range(len(C)), key=lambda i: -C[i].intersection(pa).area)
        for r, i in enumerate(o):
            c = pal[st[i]] if st else pal[(r * 3 + 3) % 4 if r < 4 else (r + 1) % 4]
            for p in shapely.get_parts(C[i].intersection(pa).buffer(-.8)):
                if p.geom_type == "Polygon" and not p.is_empty: d.polygon([(a * k, b * k) for a, b in p.exterior.coords], fill=c); e = p.representative_point(); d.text((e.x * k - 4, e.y * k - 5), str(i), fill="red") if p.area > 300 else None
        d.text((6, 6), nm, fill="magenta"); Z.paste(im, (int(q % cols * W), int(q // cols * H_)))
    f = L8.OUT / T21 / "work" / f"{out}.png"; Z.save(f); print(f)
if __name__ == "__main__" and sys.argv[1] == "film":
    a = int(sys.argv[2]); it = []
    for s in range(a, a + 24):
        z = LY if s % 2 else ST; n = 5 + s % 5; it.append((f"{s}/{n}", film(s, z, n), z, None))
    flat(it, f"film-{a}", 8)
CAND = [("117", {0: 3, 7: 1, 1: 2, 2: 0, 4: 3, 6: 2, 5: 1}), ("117", {0: 2, 7: 0, 1: 3, 2: 1, 4: 3, 6: 3, 5: 0}), ("148", {0: 0, 8: 3, 7: 2, 1: 2, 6: 1, 5: 1, 4: 3, 2: 0, 3: 1}), ("148", {0: 1, 8: 3, 7: 0, 1: 0, 6: 3, 5: 3, 4: 2, 2: 1, 3: 3}), ("183", {4: 3, 5: 1, 6: 1, 1: 2, 7: 0, 8: 0, 3: 2, 0: 2}), ("202", {5: 0, 4: 2, 0: 3, 7: 1, 2: 1, 3: 0}), ("202", {5: 3, 4: 2, 0: 1, 7: 0, 2: 1, 3: 2}), ("206", {6: 1, 4: 0, 5: 3, 0: 2}), ("206", {6: 2, 4: 1, 5: 0, 0: 3}), ("223", {4: 0, 6: 2, 7: 1, 3: 3}), ("179", {0: 0, 8: 1, 6: 3, 5: 3, 1: 2, 2: 2}), ("172", {0: 3, 1: 3, 6: 2, 7: 0, 2: 1, 5: 0, 4: 2, 3: 2}), ("149", {0: 0, 3: 3, 7: 1, 1: 1, 2: 2}), ("152", {0: 1, 2: 3, 7: 2, 6: 0, 4: 0, 3: 2}), ("133", {0: 1, 6: 3, 7: 0, 8: 2, 1: 2, 5: 3}), ("167", {6: 2, 0: 3, 1: 1, 2: 0, 3: 0})]
if __name__ == "__main__" and sys.argv[1] == "cand":
    it = []
    for nm, st in CAND: s = int(nm); z = LY if s % 2 else ST; C = film(s, z, 5 + s % 5); it.append((nm, C, z, [st.get(i, 0) for i in range(len(C))])); print(nm, len(C))
    flat(it, "cand", 6, .55)
