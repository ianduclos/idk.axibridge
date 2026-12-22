"""r13 photo: a photograph goes in, and a drawing comes out that has to obey something other than the photograph."""
import sys, time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from between import A, INK, RED, BLUE, GREEN, YELLOW, CYAN, MAGENTA, ORANGE, ROOT, OUT, res, ease, draw, save, ink_time
Image.MAX_IMAGE_PIXELS = None
T = "r13-photo"; WORK = OUT / T / "work"; EARTH = ROOT / ".local/gesture/corpus/earth"
def photo(name, box=None, long=1600, rgb=False):
    "A photograph as numbers 0..1. box: the part to use, as fractions x0 y0 x1 y1."
    im = Image.open(next(p for p in sorted((EARTH / name).rglob("*")) if p.suffix.lower() in (".jpg", ".png", ".tif"))); im = im.convert("RGB")
    if box: w, h = im.size; im = im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)))
    k = long / max(im.size); im = im.resize((round(im.size[0] * k), round(im.size[1] * k)), Image.LANCZOS); a = np.asarray(im, float) / 255
    return a if rgb else a @ [.3, .59, .11]
def lay(a, W, H, step=.5):
    "Resample a picture to the sheet, one number per `step` mm."
    ny, nx = int(H / step), int(W / step); y, x = np.mgrid[:ny, :nx]; b = nd.gaussian_filter(a, .5 * max(a.shape[0] / ny, a.shape[1] / nx)); return nd.map_coordinates(b, [(y + .5) * a.shape[0] / ny - .5, (x + .5) * a.shape[1] / nx - .5], order=1, mode="nearest")
def traffic(m, n, step=.5, floor=.05, slow=2., ends=None):
    """THE CONSERVED LINES. m[y, x] >= 0: how much each place wants a line. n lines cross the sheet from left to right; none may start, stop or cross another.
    So every column holds exactly n lines, whatever the picture says, and all it can do is pull them together or let them go: line i sits where i/n of the column's want lies above it.
    floor: what empty paper is worth (0 empties it completely). slow: mm along x over which a line may take its time. ends: want at the edges, for lines that come in ruled."""
    q = m / max(1e-9, m.mean()) + floor; q = nd.gaussian_filter1d(q, slow / step, axis=1, mode="nearest"); c = np.cumsum(q, 0); c = np.vstack([np.zeros(q.shape[1]), c]); c /= c[-1]; u = (np.arange(n) + .5) / n; Y = np.arange(q.shape[0] + 1) * step
    y = np.stack([np.interp(u, c[:, j], Y) for j in range(q.shape[1])], 1); x = (np.arange(q.shape[1]) + .5) * step; return [np.c_[x, r] for r in y]
def ink(q, w=.3, c=INK): return [dict(p=p, w=w, c=c) for p in q]
def lines_in(q, W, H, step):
    "How many lines pass each cell (for checking an instrument against what it was told)."
    o = np.zeros((int(H / step), int(W / step)))
    for p in q:
        p = res(p, step / 4); i = np.clip((p / step).astype(int), 0, [o.shape[1] - 1, o.shape[0] - 1]); o[i[:, 1], i[:, 0]] += .25
    return o
def flip(q): return [p[:, ::-1] for p in q]
def crop(name, box, px=1400):
    "Close look at a saved sheet: box in fractions."
    im = Image.open(OUT / T / "all" / f"{name}.jpg"); w, h = im.size; im = im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h))); im.thumbnail((px, px)); im.save(WORK / f"crop-{name}.jpg", quality=88)
def spare(q, w=.3, over=1.6):
    """Paper has a limit. Lines that never cross (as traffic makes them) are thinned where they crowd: at most about `over` layers of ink. Every 2nd, then every 4th line rests there, and goes on after."""
    P = np.stack(q); n = len(P); g = np.gradient(P, axis=1); g /= np.maximum(1e-9, np.hypot(g[..., 0], g[..., 1]))[..., None]; d = np.diff(P, axis=0); gap = np.abs(-d[..., 0] * g[:-1, :, 1] + d[..., 1] * g[:-1, :, 0]); gap = nd.uniform_filter(gap, (9, 3), mode="nearest"); gap = np.vstack([gap, gap[-1:]])
    k = np.clip(np.ceil(np.log2(np.maximum(1e-9, w / over / np.maximum(gap, 1e-4)))), 0, 8).astype(int); rank = A([8 if i == 0 else (i & -i).bit_length() - 1 for i in range(n)]); on = rank[:, None] >= k; o = []
    for p, m in zip(P, on):
        m = nd.binary_closing(m, iterations=2) | m; e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); o += [p[a:min(b + 1, len(p))] for a, b in zip(e[::2], e[1::2]) if b - a > 2]
    return o
def layers(s, size, cell=1.):
    "Most ink on one spot: layers of ink per cell, 99.9th centile and maximum."
    cell = max(cell, 1.1 * max(a["w"] for a in s)); o = np.zeros((int(size[1] / cell) + 1, int(size[0] / cell) + 1))
    for a in s:
        p = res(a["p"], .25); i = (p / cell).astype(int); k = (i >= 0).all(1) & (i[:, 0] < o.shape[1]) & (i[:, 1] < o.shape[0]); np.add.at(o, (i[k, 1], i[k, 0]), .25 * a["w"] / cell ** 2)
    return round(float(np.percentile(o, 99.9)), 1), round(float(o.max()), 1)

import numba
@numba.njit(cache=True)
def _full(P, n, w, lim, g, k):
    on = np.ones(len(P), numba.boolean); a = 0
    for m in n:
        lay = [(0, 0)]; lay.clear(); done = 0
        for i in range(a, a + m):
            while len(lay) - done > 12: y, x = lay[done]; g[y, x] += w * .2 / (k * k); done += 1
            x, y = int(P[i, 0] / k), int(P[i, 1] / k)
            if x < 1 or y < 1 or x >= g.shape[1] - 1 or y >= g.shape[0] - 1: on[i] = False; continue
            v = (g[y, x] * 2 + g[y, x - 1] + g[y, x + 1] + g[y - 1, x] + g[y + 1, x]) / 6
            if v > lim: on[i] = False
            else: lay.append((y, x))
        for y, x in lay[done:]: g[y, x] += w * .2 / (k * k)
        a += m
    return on
def full(s, size, lim=2.2, k=.6, least=1.2, close=1):
    "For any strokes at all: a pen may not go where the paper has had its fill, and comes back when there is room. Also cuts at the sheet's edge."
    o = []; g = np.zeros((int(size[1] / k) + 1, int(size[0] / k) + 1))
    for w in dict.fromkeys(a["w"] for a in s):
        t = [a for a in s if a["w"] == w]; q = [res(a["p"], .2) for a in t]; on = _full(np.vstack(q), np.array([len(p) for p in q]), w, lim, g, k)
        for a, p, m in zip(t, q, np.split(on, np.cumsum([len(p) for p in q])[:-1])):
            m = nd.binary_closing(np.pad(m, close), iterations=close)[close:-close] | m; e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0]))
            for i, j in zip(e[::2], e[1::2]):
                if (j - i) * .2 >= least: b = p[i:j]; o.append({**a, "p": np.vstack([b[:-1:4], b[-1:]])})
    return o
def run(space):
    "python r13_photo_x.py [save] name name ...   Without save: a quick look in work/."
    a = sys.argv[1:]; final = "save" in a
    for k, f in list(space.items()):
        if k.split("_")[0] in a and callable(f) and k[1:3].isdigit():
            t = time.time(); s, size = f(); i = ink_time(s); i["layers"] = layers(s, size); n = k.replace("_", "-"); print(n, len(s), i, round(time.time() - t, 1), "s", flush=True); why = " ".join(f.__doc__.split())
            save(n, s, size, params=dict(why=why, ink={k: (float(v) if not isinstance(v, tuple) else v) for k, v in i.items()}), thread=T, px=5000) if final else draw(s, size, 1500).save(WORK / f"{n}.jpg", quality=88)
