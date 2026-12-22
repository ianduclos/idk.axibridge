"""python exceptions_look.py OUT.jpg COLS glob...: a quick wall of saved sheets."""
import sys, glob
from pathlib import Path
from PIL import Image, ImageDraw
import ink
fs = sorted(f for g in sys.argv[3:] for f in glob.glob(str(ink.ROOT / "exceptions/all" / (g + ".jpg"))))
c = int(sys.argv[2]); w = 2000 // c; h = int(w * .75)
im = Image.new("RGB", (2000, h * -(-len(fs) // c)), "#888"); d = ImageDraw.Draw(im)
for i, f in enumerate(fs):
    t = Image.open(f); t.thumbnail((w - 8, h - 20)); x, y = i % c * w, i // c * h
    im.paste(t, (x, y)); d.text((x + 4, y + h - 16), Path(f).stem, fill="white")
im.save(sys.argv[1])
