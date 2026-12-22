"""Contact view for looking (not kept): out.jpg cols path..."""
import sys; from PIL import Image, ImageDraw
c = int(sys.argv[2]); f = sys.argv[3:]; W, H = 1980 // c, 1440 // c; r = -(-len(f) // c); im = Image.new("RGB", (W * c, (H + 16) * r), "#888"); d = ImageDraw.Draw(im)
for i, x in enumerate(f): t = Image.open(x); t.thumbnail((W - 6, H)); im.paste(t, (i % c * W, i // c * (H + 16))); d.text((i % c * W + 4, i // c * (H + 16) + H + 1), x.split("/")[-1][:-4], fill="#fff")
im.save(sys.argv[1])
