"""r11 pen: what only a pen can do. Shared helpers."""
import sys
from between import *
from PIL import Image
T = "r11-pen"; WORK = OUT / T / "work"
def put(name, strokes, size, why, **k):
    save(name, strokes, size, params=dict(why=why, **k), thread=T); print(name, ink_time(strokes)); look(name)
def look(name, *boxes, px=1100):
    "Whole at reading size, and crops given in mm (x, y, w)."
    f = OUT / T / "all" / f"{name}.jpg"; im = Image.open(f); size = json.loads(f.with_suffix(".json").read_text())["size"]; k = im.width / size[0]
    v = im.copy(); v.thumbnail((1500, 1500)); v.save(WORK / f"{name}-whole.jpg")
    for i, (x, y, w) in enumerate(boxes): im.crop([int(a * k) for a in (x, y, x + w, y + w * .7)]).resize((px, int(px * .7)), Image.LANCZOS).save(WORK / f"{name}-c{i}.jpg")
def arc(p): return np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
def yarn(p, runs, w=.4, start=0., tail=.0):
    """One line cut into colours by the distance the pen has travelled. runs: [(colour, mm), ...] repeated for ever."""
    L = arc(p); P = sum(r[1] for r in runs); ed = np.cumsum([0] + [r[1] for r in runs]); u = L + start; cyc = np.floor(u / P); idx = cyc * len(runs) + np.searchsorted(ed, u - cyc * P, side="right") - 1
    cut = np.r_[0, np.flatnonzero(np.diff(idx)) + 1, len(p)]
    return [dict(p=p[a:min(b + 1, len(p))], w=w, c=runs[int(idx[a]) % len(runs)][0]) for a, b in zip(cut[:-1], cut[1:]) if b - a > 0 and min(b + 1, len(p)) - a > 1]
