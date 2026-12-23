"Tries side by side, and small."
import sys
from PIL import Image
D = "/Users/ianduclos/_SecondBrain/02_Areas/_Coding/idk.axibridge/.local/matter/out/r22-skin/work/"; ims = [Image.open(D + n + ".jpg") for n in sys.argv[3:]]; h = int(sys.argv[2])
for i in ims: i.thumbnail((h, h), Image.LANCZOS)
Z = Image.new("RGB", (sum(i.width + 14 for i in ims), max(i.height for i in ims)), "#888"); x = 0
for i in ims: Z.paste(i, (x, 0)); x += i.width + 14
Z.save(D + sys.argv[1] + ".jpg", quality=93)
