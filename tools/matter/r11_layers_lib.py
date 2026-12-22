"""LAYERS, round 11: sheets that only exist for each other. Shared bits."""
from between_f import *
from between import *
import between as B
T = "r11-layers"; WORK = B.OUT / T / "work"
PAPER = "#FFFCF0"
def poisson(W, H, r, seed, m=8.):
    "Even random scatter: a jittered start pushed apart until no two points are nearer than about r."
    g = np.random.default_rng(seed); n = int((W - 2 * m) * (H - 2 * m) / (r * r * .95)); p = g.uniform([m, m], [W - m, H - m], (n, 2))
    for _ in range(25):
        d, i = cKDTree(p).query(p, 5); v = p[:, None] - p[i[:, 1:]]; f = np.clip(r * 1.05 - d[:, 1:], 0, None) / np.maximum(d[:, 1:], 1e-6)
        p = np.clip(p + .35 * (v * f[..., None]).sum(1), [m, m], [W - m, H - m])
    return p
def noise(W, H, scale, seed):
    "Smooth random picture, mean 0, spread 1."
    a = nd.gaussian_filter(np.random.default_rng(seed).normal(size=(int(H / 2) + 1, int(W / 2) + 1)), scale / 2, mode="reflect"); return Grid((a - a.mean()) / a.std(), W, H)
def look(name, strokes, size, box=None, px=1500):
    "Quick look, whole or a crop in mm (x, y, w, h), into work/."
    if box:
        o = A(box[:2], float); hi = o + box[2:]; s = [{**q, "p": q["p"] - o} for q in strokes if (q["p"].max(0) > o).all() and (q["p"].min(0) < hi).all()]; size = box[2:]; strokes = s
    im = draw(strokes, size, px); im.save(WORK / f"{name}.jpg", quality=88)
def put(name, strokes, size, why, crop=None, **params):
    save(name, strokes, size, params=dict(why=why, **params), thread=T); print(name, len(strokes), ink_time(strokes), flush=True)
    if crop: look(name + "-crop", strokes, size, crop)
