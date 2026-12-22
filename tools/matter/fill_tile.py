"""Tile saved images: fill_tile.py out.jpg cols cell name name ..."""
import sys; from PIL import Image; from pathlib import Path
o, c, k, *n = sys.argv[1:]; c, k = int(c), int(k); R = Path(__file__).resolve().parents[2] / ".local/matter/out/fill/all"; r = -(-len(n) // c); im = Image.new("RGB", (c * k, r * k), "#E6E4D9")
for i, f in enumerate(n): t = Image.open(R / f"{f}.jpg"); t.thumbnail((k - 14, k - 14), Image.LANCZOS); im.paste(t, (i % c * k + (k - t.width) // 2, i // c * k + (k - t.height) // 2))
im.save(o, quality=90)
