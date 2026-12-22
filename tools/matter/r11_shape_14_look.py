from r11_shape_8 import *
ids = [int(x) for x in sys.argv[1].split(",")]; im = Image.new("RGB", (450 * 3, 450 * len(ids)), "white"); d = ImageDraw.Draw(im)
for r_, i in enumerate(ids):
    n, k = src[i]; p = tangle(n, 420., 0., k)
    for c_, (K, sd) in enumerate(((2, 1), (3, 2), (4, 5))):
        for l, c in zip(sorted(few_lines(p, K, sd, 4), key=area, reverse=True), (INK, RED, BLUE, YELLOW)): d.polygon([(x + c_ * 450 + 10, y + r_ * 450 + 10) for x, y in slack(l, (14,))[0]], fill=c)
im.save(OUT / T / f"work/few{sys.argv[2]}.png")
