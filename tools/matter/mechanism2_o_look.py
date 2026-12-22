"""View images side by side: context_look.py OUT.jpg COLUMNS PREFIX [PREFIX ...]   (every image whose name starts so)"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw
c = int(sys.argv[2]); n = sorted({f for p in sys.argv[3:] for f in Path(".local/matter/out/mechanism2/all").glob(p + "*.jpg")}); w = 2000 // c; h = int(w * .8)
im = Image.new("RGB", (2000, h * -(-len(n) // c)), "grey"); d = ImageDraw.Draw(im)
for i, f in enumerate(n):
    a = Image.open(f); a.thumbnail((w - 10, h - 24)); im.paste(a, (i % c * w, i // c * h)); d.text((i % c * w + 6, i // c * h + h - 18), f.stem, fill="white")
im.save(sys.argv[1])
