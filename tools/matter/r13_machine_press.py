"""Matter r13, machine. THE PRESS: a sheet of paper that remembers what happened to it, in order.
between.draw knows only which colours lie at a place. Here every stroke is laid down at a moment, by a pen that is wet, on paper that may still be wet.
WHAT IS TAKEN FROM THE MACHINE  speeds and accelerations of an AxiDraw V3 at its default settings (its own configuration file, plan()).
WHAT IS ASSUMED, NOT MEASURED   everything about ink: transparent inks add up their absorbance pass by pass (Beer-Lambert); wet ink loses its mobility as exp(-age/dry);
  a pen crossing it takes a share `lift` of what is still mobile and carries it `carry` mm further; opaque paint hides what is under it. Test on real paper before believing a number.
Pen: dict(c=hex, w=mm, cover=0 transparent .. 1 opaque, wet=how mobile its ink is while fresh 0..1, lift=how greedily the nib takes up wet ink, load=absorbance of one pass, 1 = the hex colour)."""
import sys, time, json
from pathlib import Path
import numpy as np
import numba as nb
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent))
import between as B
from between import A, res, ease, Shape, Wire, Grid, hand, old, fit, rows, INK, RED, BLUE, GREEN, YELLOW, CYAN, MAGENTA, ORANGE
from scipy import ndimage as nd
nb.set_num_threads(2)
T = "r13-machine"; WORK = B.OUT / T / "work"; PAPER = "#FFFCF0"
rgb = lambda h: A([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255.

@nb.njit(cache=True)
def _plan(d, turn, vmax, acc, junction):
    "Speeds at the points of one stroke: brake for corners, never exceed acc. Two passes, as in a real look-ahead planner."
    n = len(d) + 1; v = np.empty(n); v[0] = 0.; v[-1] = 0.
    for i in range(1, n - 1): v[i] = min(vmax, np.sqrt(acc * junction / max(1e-6, turn[i - 1])))
    for i in range(1, n): v[i] = min(v[i], np.sqrt(v[i - 1] ** 2 + 2 * acc * d[i - 1]))
    for i in range(n - 2, -1, -1): v[i] = min(v[i], np.sqrt(v[i + 1] ** 2 + 2 * acc * d[i]))
    return v

def plan(strokes, vmax=55., acc=762., up=165., updown=.35, junction=.4, start=0., pause=None):
    """Clock for every point of every stroke, in seconds. pause: {index: s} waits before a stroke. Defaults: 25 % pen down, 75 % up."""
    t = start; at = A([0., 0.]); out = []
    for i, s in enumerate(strokes):
        p = A(s["p"], float); d = np.maximum(1e-6, np.hypot(*np.diff(p, axis=0).T)); a = np.arctan2(*np.diff(p, axis=0).T[::-1]); turn = 1 - np.cos((np.diff(a) + np.pi) % (2 * np.pi) - np.pi)
        v = _plan(d, turn, vmax, acc, junction); gap = np.hypot(*(p[0] - at)); t += (gap / up + updown if gap > .15 else 0.) + (pause or {}).get(i, 0.)
        dt = 2 * d / np.maximum(1e-3, v[1:] + v[:-1]); out.append(t + np.r_[0, np.cumsum(dt)]); t = out[-1][-1]; at = p[-1]
    return out

@nb.njit(cache=True)
def _lay(D, last, wetA, xy, tm, w, ink, cover, colour, wet, lift, dry, carry, step, regap):
    """Lay one stroke. D: absorbance rgb. last: when a pixel was last inked. wetA: how mobile that ink was. Pixels touched again within regap s count as the same pass."""
    H, W, _ = D.shape; r = w / 2; C = np.zeros(3); n = len(xy); fade = np.exp(-step / carry); got = np.zeros(3)
    for i in range(n):
        x, y = xy[i]; t = tm[i]; x0 = max(0, int(x - r - 1)); x1 = min(W - 1, int(x + r + 1)); y0 = max(0, int(y - r - 1)); y1 = min(H - 1, int(y + r + 1)); m = 0; got[:] = 0.
        for v in range(y0, y1 + 1):
            for u in range(x0, x1 + 1):
                if (u - x) ** 2 + (v - y) ** 2 > r * r: continue
                if t - last[v, u] < regap and last[v, u] <= t: last[v, u] = t; continue
                free = wetA[v, u] * np.exp(-(t - last[v, u]) / dry) * lift; m += 1
                for k in range(3):
                    old_ = D[v, u, k]; take = old_ * free; got[k] += take
                    D[v, u, k] = (old_ - take * .6) * (1 - cover) + ink[k] * (1 - cover) + cover * colour[k] + C[k]
                last[v, u] = t; wetA[v, u] = wet + free * .5
        if m:
            for k in range(3): C[k] = C[k] * fade + (got[k] / m) * (1 - fade) * 1.6
        else:
            for k in range(3): C[k] *= fade

def press(strokes, pens, size, px=2400, ss=2, dry=25., carry=14., clock=None, regap=1.2, paper=PAPER, most=7.):
    """strokes in drawing order, each with p and pen (a key of pens). Returns the picture. `regap`: a pass over its own ink sooner than this is one pass."""
    k = px * ss / max(size); H, W = round(size[1] * k), round(size[0] * k); D = np.zeros((H, W, 3), np.float32); last = np.full((H, W), -1e9, np.float32); wet = np.zeros((H, W), np.float32); 
    if clock is None: strokes = [{**s, "p": res(s["p"], .8)} for s in strokes]; strokes = [s for s in strokes if len(s["p"]) > 1]; clock = plan(strokes)
    for s, tm in zip(strokes, clock):
        P = pens[s["pen"]]; p = A(s["p"], float); L = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        if L[-1] < 1e-6: continue
        st = .3 / k * max(1., P["w"] * k / 6); u = np.linspace(0, L[-1], max(2, int(L[-1] / st) + 1)); xy = np.c_[np.interp(u, L, p[:, 0]), np.interp(u, L, p[:, 1])] * k; a = -np.log(np.clip(rgb(P["c"]), .012, 1))
        _lay(D, last, wet, xy, np.interp(u, L, tm), P["w"] * k, a * P.get("load", 1.), float(P.get("cover", 0.)), a, float(P.get("wet", .5)), float(P.get("lift", 0.)), dry, carry, st, regap)
    D = most * (1 - np.exp(-D / most)) / (1 - np.exp(-1 / most) + 1e-9) / most if most else D   # paper holds only so much
    im = np.exp(-D) * rgb(paper); im = im[:H // ss * ss, :W // ss * ss].reshape(H // ss, ss, W // ss, ss, 3).mean((1, 3)); return Image.fromarray((im * 255).clip(0, 255).astype(np.uint8))

def show(name, strokes, pens, size, why="", px=5000, final=None, **kw):
    """Quick look, or with `save` on the command line the real one through between.save, the picture made by the press."""
    final = ("save" in sys.argv) if final is None else final; plain = [dict(p=A(s["p"], float), w=pens[s["pen"]]["w"], c=pens[s["pen"]]["c"]) for s in strokes]; tk = B.ink_time(plain); print(name, tk, "pens", len(pens), flush=True)
    im = press(strokes, pens, size, px=px if final else 1500, ss=1 if final else 2, **kw)
    if not final: im.save(WORK / f"{name}.jpg", quality=90); return
    keep = B.draw; B.draw = lambda *a, **k: im
    try: B.save(name, plain, size, params=dict(why=why, ink=tk, pens={str(k): v for k, v in pens.items()}, picture="r13_machine_press.press: ink laid in drawing order", **{k: v for k, v in kw.items() if isinstance(v, (int, float, str))}), thread=T, px=px)
    finally: B.draw = keep

def run(space):
    for k, f in list(space.items()):
        if k[:3] in sys.argv[1:] and callable(f): t = time.time(); f(); print(k, round(time.time() - t, 1), "s", flush=True)
