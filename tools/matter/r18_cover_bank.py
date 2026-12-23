"Round 18, cover: a bank of broken pieces to compose with (r17_cover_crack, new seeds). python r18_cover_bank.py first last"
import sys, pickle
from r17_cover_crack import *
import r18_lib as L18
from PIL import Image, ImageDraw
F = L18.OUT / "r18-cover/work/bank.pkl"
def grow(a, b):
    B = []
    for sd in range(a, b):
        c, l, st = film(sd); s, g = pick(c, sd, lo=.1, hi=.6)
        if g is not None and s > 1.3: B.append((round(s, 2), sd, shapely.to_wkb(g), st))
    return sorted(B, key=lambda t: -t[0])
def sheet_(B, name, n=48, cols=8, k=230):
    Z = Image.new("RGB", (cols * k, -(-n // cols) * k), "#FFFCF0"); d = ImageDraw.Draw(Z)
    for i, (s, sd, w, st) in enumerate(B[:n]):
        g = shapely.from_wkb(w); x0, y0, x1, y1 = g.bounds; q = (k - 34) / max(x1 - x0, y1 - y0); d.polygon([(i % cols * k + 14 + (x - x0) * q, i // cols * k + 18 + (y - y0) * q) for x, y in g.exterior.coords], fill="#100F0F"); d.text((i % cols * k + 3, i // cols * k + 2), str(sd), fill="#AF3029")
    f = F.with_name(name + ".png"); Z.save(f); print(f)
if __name__ == "__main__":
    B = grow(int(sys.argv[1]), int(sys.argv[2])); F.write_bytes(pickle.dumps(B)); print(len(B)); sheet_(B, "bank")
