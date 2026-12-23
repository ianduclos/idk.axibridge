"Look at pieces of cracked film (r17_cover_crack) to choose stiff partners from."
from r18_skin_group import *
import r17_cover_crack as CR
def cells(seed, size=L.A2, n=8): return [c for c in CR.film(seed, size[0], size[1], n)[0] if c.area > 500]
if __name__ == "__main__":
    from PIL import Image, ImageDraw
    ims = []; a = int(sys.argv[1])
    for s in range(a, a + 12):
        z = L.A2 if s % 2 else (420., 594.); C = cells(s, z); im = Image.new("RGB", (int(z[0] * .8), int(z[1] * .8)), "#FFFCF0"); d = ImageDraw.Draw(im)
        for k, c in enumerate(C):
            q = [(x * .8, y * .8) for x, y in c.exterior.coords]; d.polygon(q, fill=("#343331", "#878580", "#B7B5AC", "#575653")[k % 4], outline="white"); p = c.intersection(shapely.box(0, 0, *z)); 
            if not p.is_empty: o = p.representative_point(); d.text((o.x * .8, o.y * .8), str(k), fill="red")
        d.text((4, 4), f"seed {s}", fill="blue"); ims.append(im)
    W, H_ = 480, 480; Z = Image.new("RGB", (4 * W, 3 * H_), "#fff")
    for k, i in enumerate(ims): Z.paste(i, (k % 4 * W, k // 4 * H_))
    o = L8.OUT / T8 / "work" / f"cells-{a}.png"; Z.save(o); print(o)
