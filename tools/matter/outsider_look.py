"""scratch montage for my own looking (not a result): python outsider_look.py out.jpg name1 name2 ..."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw
A = Path(__file__).resolve().parents[2] / ".local/matter/out/outsider/all"
out, names = sys.argv[1], sys.argv[2:]
cols = 2 if len(names) <= 4 else 3; cell = 900 if cols == 2 else 640
rows = -(-len(names) // cols)
im = Image.new("RGB", (cols * cell, rows * cell * 3 // 4), "#E6E4D9"); d = ImageDraw.Draw(im)
for i, n in enumerate(names):
    t = Image.open(A / f"{n}.jpg"); t.thumbnail((cell - 8, cell * 3 // 4 - 8))
    x, y = (i % cols) * cell + 4, (i // cols) * cell * 3 // 4 + 4
    im.paste(t, (x, y)); d.text((x + 4, y + 4), n, fill="#AF3029")
im.save(out, quality=85)
