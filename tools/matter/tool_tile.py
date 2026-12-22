"""tile images on one sheet: tool_tile.py out.jpg cols cell files..."""
import sys; from PIL import Image
o, c, w = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); ims = []
for f in sys.argv[4:]: t = Image.open(f); t.thumbnail((w - 20, w - 20)); ims.append(t)
rows = [ims[i:i + c] for i in range(0, len(ims), c)]; hs = [max(t.height for t in r) + 20 for r in rows]
S = Image.new("RGB", (c * w, sum(hs)), "#E6E4D9"); y = 0
for r, h in zip(rows, hs):
    for i, t in enumerate(r): S.paste(t, (i * w + (w - t.width) // 2, y + (h - t.height) // 2))
    y += h
S.save(o, quality=88)
