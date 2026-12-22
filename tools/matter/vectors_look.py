"""Tile images for looking: vectors_look.py out.jpg cols cell thread/name ..."""
import sys, math
from PIL import Image, ImageDraw
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from ink import ROOT
def tile(names, out, cols=6, cell=400, caps=None):
    rows = math.ceil(len(names)/cols); im = Image.new("RGB", (cols*cell, rows*(cell+14)), "#ddd"); d = ImageDraw.Draw(im)
    for i, n in enumerate(names):
        t = Image.open(ROOT / n.split("/")[0] / "all" / (n.split("/")[1] + ".jpg")); t.thumbnail((cell-6, cell-6), Image.LANCZOS)
        x, y = i % cols*cell, i//cols*(cell+14); im.paste(t, (x+3, y+3)); d.text((x+4, y+cell-1), (caps[i] if caps else n), fill="black")
    im.save(out, quality=88)
if __name__ == "__main__":
    tile(sys.argv[4:], sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
