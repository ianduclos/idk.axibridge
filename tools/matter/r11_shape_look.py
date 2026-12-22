from r11_shape_lib import *
src = [("hand", h, k) for h, k in (("marden", 3), ("matisse", 7), ("river_oxbow", 5), ("dance_thrusting", 9), ("mime_mantis", 4), ("hokusai", 11), ("ingres", 8), ("aaron", 6), ("marden", 21), ("mime_mantis", 17), ("aaron", 23), ("dance_thrusting", 31))] + [("old", n, 0) for n in POOL + MECH]
ims = []
for kind, n, k in src:
    t0 = time.time()
    try:
        q = hand(n, k, 4., (15, 15, 370, 370)) if kind == "hand" else fit(old(n), (15, 15, 370, 370)); q = [res(smooth(res(x, .8), 2), .8) for x in q if len(x) > 3]; q = q[:: max(1, len(q) // 60)]; p = chain(q); L, nx, c = one_line(p, 1, 4); g = whole(slack(L[0], (25,))[0])
    except Exception as e: print(n, "failed", repr(e)[:90]); continue
    im = Image.new("L", (400, 400), 255); d = ImageDraw.Draw(im)
    for x in getattr(g, "geoms", [g]):
        d.polygon(list(x.exterior.coords), fill=0)
        for h in x.interiors: d.polygon(list(h.coords), fill=255)
    print(len(ims), n, k, "strokes", len(q), "crossings", nx, "loops", len(L), round(time.time() - t0, 1), "s"); d.text((5, 5), str(len(ims)), fill=0); ims.append(im)
o = Image.new("L", (2400, 400 * ((len(ims) + 5) // 6)), 255)
for i, m in enumerate(ims): o.paste(m, (i % 6 * 400, i // 6 * 400))
o.save(OUT / T / "work/bodies.jpg")
