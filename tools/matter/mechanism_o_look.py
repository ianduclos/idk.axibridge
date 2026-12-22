"""Two images on one sheet, large, for looking only (not kept)."""
import sys; from PIL import Image
from pathlib import Path
D = Path(__file__).resolve().parents[2] / ".local/matter/out/mechanism/all"; f = sys.argv[2:]; n = len(f); c = 2; r = (n + 1) // 2
W, H = 1000, 727; im = Image.new("RGB", (W * c + 10, (H + 10) * r), "#888")
for i, x in enumerate(f): t = Image.open(D / f"{x}.jpg"); t.thumbnail((W, H)); im.paste(t, (i % c * (W + 10), i // c * (H + 10)))
im.save(sys.argv[1])
