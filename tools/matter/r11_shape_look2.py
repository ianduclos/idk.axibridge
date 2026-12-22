from r11_shape_8 import *
im = Image.new("L", (2700, 1940), 255); d = ImageDraw.Draw(im); r = np.random.default_rng(1)
for k, (i, z, a, x, y) in enumerate([(12, 1500, 0, 330, 240), (15, 1300, 90, 380, 330), (16, 1300, 60, 560, 330), (19, 1300, 0, 330, 380), (20, 1300, 25, 330, 420), (21, 1300, -35, 420, 300), (24, 1200, 100, 560, 330), (15, 1500, 0, 500, 200), (22, 1300, 120, 430, 330)]):
    g = aff.translate(bodyno(i, z, turn=a), x, y).intersection(sbox(0, 0, 900, 640)); ox, oy = k % 3 * 900, k // 3 * 650
    for q in getattr(g, "geoms", [g]):
        d.polygon([(a + ox, b + oy) for a, b in q.exterior.coords], fill=0)
        for h in q.interiors: d.polygon([(a + ox, b + oy) for a, b in h.coords], fill=255)
    d.rectangle((ox, oy, ox + 899, oy + 640), outline=128)
im.save(OUT / T / "work/big.png")
