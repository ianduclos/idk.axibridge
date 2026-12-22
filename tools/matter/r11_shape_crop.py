"python r11_shape_crop.py name x y w : a close look, w mm wide, drawn anew from the strokes"
from r11_shape_lib import *
n, x, y, w = sys.argv[1], *map(float, sys.argv[2:5]); d = json.loads((OUT / T / f"all/{n}.json").read_text()); b = sbox(x, y, x + w, y + w)
s = cut([dict(p=A(k["p"]), w=k["w"], c=k["c"]) for k in d["strokes"]], b, least=.1); s = [{**k, "p": k["p"] - [x, y]} for k in s]
draw(s, (w, w), 1100).save(OUT / T / "work/crop.png")
