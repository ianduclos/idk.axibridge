"Put tries side by side: r20_skin_side.py out name name name"
import sys
from PIL import Image
D = "/Users/ianduclos/_SecondBrain/02_Areas/_Coding/idk.axibridge/.local/matter/out/r20-skin/work/"; ims = [Image.open(D + n + "-all.jpg") for n in sys.argv[2:]]; Z = Image.new("RGB", (sum(i.width + 10 for i in ims), max(i.height for i in ims))); x = 0
for i in ims: Z.paste(i, (x, 0)); x += i.width + 10
Z.thumbnail((3400, 3400)); Z.save(D + sys.argv[1] + ".jpg", quality=92)
