"""Swatch charts of what stacks of the pens give: a tool, never a sheet. python r14_mixing_chart.py 200|300|400"""
from r14_mixing_lib import *
from PIL import ImageDraw
import re
F = {}
for h, t, c in re.findall(r"--(?:flexoki-)?(red|orange|yellow|green|cyan|blue|purple|magenta)-(\d+):\s*(#[0-9A-Fa-f]{6})", (ROOT / "axibridge/static/css/flexoki.css").read_text()): F[h[0] + t if h != "magenta" else "m" + t] = c.upper()
HUES = "roygcbpm"
def pairs(f, tone, dy=None):
    ks = [h + tone for h in HUES]; im = Image.new("RGB", (900, 900), RP.PAPER); d = ImageDraw.Draw(im)
    for i, a in enumerate(ks):
        for j, b in enumerate(ks):
            x, y = 20 + j * 108, 20 + i * 108
            v = stack(F[a]) if i == j else stack(F[a], F[b]); d.rectangle([x, y, x + 100, y + 100], fill=hexa(v))
            if i == j: d.rectangle([x + 50, y, x + 100, y + 50], fill=hexa(stack((F[a], 2)))); d.rectangle([x + 50, y + 50, x + 100, y + 100], fill=hexa(stack((F[a], 4))))
            elif i > j:
                c = next(k for k in (["y", "c", "m"] if True else []) if k + tone not in (a, b)); d.rectangle([x, y, x + 100, y + 100], fill=hexa(stack(F[a], F[b], F[c + tone])))
    im.save(f)
if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True); ims = []
    for t in sys.argv[1:]: pairs(WORK / f"chart-{t}.png", t); ims.append(Image.open(WORK / f"chart-{t}.png"))
    o = Image.new("RGB", (900 * len(ims), 900)); [o.paste(i, (900 * k, 0)) for k, i in enumerate(ims)]; o.save(WORK / "chart.png")
