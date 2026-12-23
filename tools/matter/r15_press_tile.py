"""Several quick pictures on one page, to look at them side by side: tile.py out a b c d"""
import sys
from PIL import Image
from pathlib import Path
W = Path(__file__).resolve().parents[2] / ".local/matter/out/r15-press/work"
if __name__ == "__main__":
    I = []
    for n in sys.argv[2:]: i = Image.open(W / f"{n}.jpg"); i.thumbnail((1000, 1000), Image.LANCZOS); I.append(i)
    w, h = max(i.width for i in I), max(i.height for i in I); o = Image.new("RGB", (2 * w, (len(I) + 1) // 2 * h), "white")
    for k, i in enumerate(I): o.paste(i, (k % 2 * w, k // 2 * h))
    o.save(W / f"{sys.argv[1]}.jpg", quality=88)
