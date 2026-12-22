from r11_shape_8 import *
W, H, F = 940, 660, 636; c = 2.; plans = [[(24, 560, 180, 300), (19, 560, 60, 520), (16, 420, 200, 330)], [(21, 520, 90, 260), (15, 600, 120, 560), (20, 330, 40, 420)], [(19, 600, 150, 330), (21, 520, 250, 600), (24, 380, 0, 500)]]
im = Image.new("RGB", (W * 3, H), "white"); d = ImageDraw.Draw(im); keep_ = []
for k, pl in enumerate(plans):
    occ = np.zeros((int(H / c), int(W / c)), bool); L = []
    for (i, z, a, x), col in zip(pl, (INK, RED, BLUE)):
        g = aff.translate(bodyno(i, z, 16, turn=a), x, -z * .3); g, ct, ok = settle(g, occ, W, H, F, c); occ |= mask(g, W, H, c); L.append(g); print(k, i, ok, len(ct), [round(v) for v in g.bounds])
        d.polygon([(p + k * W, q) for p, q in g.exterior.coords], fill=col); [d.ellipse((p + k * W - 4, q - 4, p + k * W + 4, q + 4), fill="orange") for p, q in ct]
    keep_.append(L)
(OUT / T / "work/poses.pkl").write_bytes(pickle.dumps(keep_)); im.save(OUT / T / "work/poses.png")
