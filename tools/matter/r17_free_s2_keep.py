from r17_free_s2 import *
import pickle
f = Path(SC + "s2.pkl")
if f.exists(): S = pickle.loads(f.read_bytes())
else: S = make(); f.write_bytes(pickle.dumps(S))
Q, wh = turned(S, 180, (290, 210))
if "save" in sys.argv: save("t02-two-that-grip", Q, "two pulled contours of my own; crystals grow inward from each skin, and only the shared body has all three inks; the skin is missing in two places", T)
else:
    from PIL import Image
    a = [L.paint([s for s in Q if (s["p"].max(0) > [x - 4, y - 4]).all() and (s["p"].min(0) < [x + 64, y + 49]).all()], L.A2, 16, (x, y, 60, 45)) for x, y in ((190, 80), (420, 60), (260, 150))]; Z = Image.new("RGB", (a[0].width * 3 + 20, a[0].height), "#888"); [Z.paste(i, (n * (i.width + 10), 0)) for n, i in enumerate(a)]; Z.thumbnail((2300, 900)); Z.save(SC + "c.jpg")
