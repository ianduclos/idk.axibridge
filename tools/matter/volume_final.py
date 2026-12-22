"""finals, run sheets, contact sheets"""
import shutil, sys, json
from volume_gen import generate as thrown; from volume_laid_gen import generate as laid
import numpy as np, ink
from PIL import Image, ImageDraw
O = ink.ROOT/"volume"; F = O/"final"; F.mkdir(exist_ok=True)
for i, n in enumerate("laid-209 h06-queue g06-projected-on-furniture g07-touched-chair g04-writing-round-a-throw c08-thrown-and-shadow laid-203 f04-case-and-wake".split(), 1): shutil.copy(O/"all"/f"{n}.jpg", F/f"volume-{i}.jpg")
def run(names, f):
    im = Image.new("RGB", (4*610, 3*610), "#E6E4D9"); d = ImageDraw.Draw(im)
    for i, n in enumerate(names):
        t = Image.open(O/"all"/f"{n}.jpg"); t.thumbnail((590, 590)); im.paste(t, (i % 4*610+10, i//4*610+10)); d.text((i % 4*610+12, i//4*610+596), n, fill=ink.INK)
    im.save(F/f, quality=88)
run([f"laid-{s}" for s in range(201, 213)], "volume-run.jpg"); run([f"thrown-{s}" for s in range(101, 113)], "volume-run-thrown.jpg")
ink.sheet("volume")
for g, pre, ss in ((thrown, "thrown", range(101, 113)), (laid, "laid", range(201, 213))):
    for s in ss:
        J = json.loads((O/"all"/f"{pre}-{s}.json").read_text())["strokes"]; S = [q for q in g(s)[0] if len(q["p"]) > 1]
        same = len(S) == len(J) and all(np.shape(a["p"]) == np.shape(b["p"]) and np.abs(np.array(a["p"])-b["p"]).max() < .002 for a, b in zip(S, J)); print(pre, s, "same" if same else "DIFFERENT")
