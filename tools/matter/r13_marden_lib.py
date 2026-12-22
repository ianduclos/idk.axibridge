"""Round 13, marden. Instruments made from procedures, not from looks.
Tone    the paper as a pen leaves it: which 1/8 mm is inked, and how dark each millimetre is, kept up to date while drawing
cover   PAINTING OUT WITH INK: strokes that go down only where the paper is lighter than it should be. It erases a line by raising its surroundings
Run from the repo root with .local/gesture/.venv/bin/python"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, numba as nb
from scipy import ndimage as nd
from between import *
from between import save as _save
ME = "r13-marden"; WORK = OUT / ME / "work"; A = np.array
F = 8          # fine pixels per mm

def out(name, strokes, size, why, final=False, px=5000):
    t = ink_time(strokes); print(name, len(strokes), "strokes", t, flush=True)
    if final: _save(name, strokes, size, params=dict(why=why, ink=t), thread=ME, px=px)
    else: draw(strokes, size, 1800).save(WORK / f"{name}.jpg", quality=90)

@nb.njit(cache=True)
def _stamp(fine, coarse, x, y, r):
    "Ink one round dot. coarse counts inked fine pixels per mm cell."
    h, w = fine.shape; cx, cy, R = x * 8, y * 8, r * 8; a = int(np.floor(cx - R)); b = int(np.ceil(cx + R)); c = int(np.floor(cy - R)); d = int(np.ceil(cy + R))
    for j in range(max(0, c), min(h, d + 1)):
        for i in range(max(0, a), min(w, b + 1)):
            if not fine[j, i] and (i + .5 - cx) ** 2 + (j + .5 - cy) ** 2 <= R * R: fine[j, i] = 1; coarse[j >> 3, i >> 3] += 1

@nb.njit(cache=True)
def _tone(coarse, x, y, k):
    "Share of ink in the (2k+1) mm square round a point."
    h, w = coarse.shape; i0, j0 = int(x), int(y); s = 0; n = 0
    for j in range(max(0, j0 - k), min(h, j0 + k + 1)):
        for i in range(max(0, i0 - k), min(w, i0 + k + 1)): s += coarse[j, i]; n += 1
    return s / (64. * n) if n else 1.

@nb.njit(cache=True)
def _cover(fine, coarse, P, ids, want, r, k, least, slack):
    """P: points (.25 mm apart) of many strokes one after another, ids: which stroke. want: tone wished per mm cell. Returns the pen's state at each point."""
    n = len(P); on = np.zeros(n, np.uint8); h, w = coarse.shape; down = False; since = 0
    for q in range(n):
        x, y = P[q, 0], P[q, 1]
        if q and ids[q] != ids[q - 1]: down = False; since = 999
        if x < 0 or y < 0 or x >= w or y >= h: down = False; continue
        g = want[int(y), int(x)] - _tone(coarse, x, y, k); since += 1
        if down:
            if g < -slack and since >= least: down = False; since = 0
        elif g > slack and since >= 2: down = True; since = 0
        if g < -.5: down = False
        if down: on[q] = 1; _stamp(fine, coarse, x, y, r)
    return on

class Tone:
    def __init__(s, W, H): s.W, s.H = W, H; s.fine = np.zeros((int(H * F), int(W * F)), np.uint8); s.coarse = np.zeros((int(H), int(W)), np.int32)
    def ink(s, strokes):
        for t in strokes:
            for x, y in res(t["p"], .12): _stamp(s.fine, s.coarse, x, y, t["w"] / 2)
        return s
    def look(s, sig=1.5): return nd.gaussian_filter(s.fine[::2, ::2].astype(float), sig * F / 2)   # quarter-mm picture of tone
    def cover(s, lines, want, w=.5, c=INK, k=1, least=6, slack=.02):
        "Lay these lines, but only where the sheet is still lighter than `want` (array per mm, or a number)."
        want = np.broadcast_to(np.asarray(want, float), s.coarse.shape).copy(); q = [res(p, .25) for p in lines]; q = [p for p in q if len(p) > 3]
        P = np.vstack(q); ids = np.repeat(np.arange(len(q)), [len(p) for p in q]); on = _cover(s.fine, s.coarse, P, ids, want, w / 2, k, least, slack); o = []; i = 0
        for p in q:
            m = on[i:i + len(p)]; i += len(p); e = np.flatnonzero(np.diff(np.r_[0, m, 0].astype(int))); o += [dict(p=p[a:b], w=w, c=c) for a, b in zip(e[::2], e[1::2]) if b - a > 1]
        return o

def arm(W, H, gap, rng, sway=3., long=(80, 260), turn=0., lean=.05, box=None):
    "Strokes of an arm: long, roughly parallel, started and stopped anywhere, each a little curved. turn: their direction, or f(x, y)."
    x0, y0, x1, y1 = box or (0, 0, W, H); n = int((x1 - x0) * (y1 - y0) / (gap * np.mean(long))); o = []
    for _ in range(n):
        L = rng.uniform(*long); c = A([rng.uniform(x0, x1), rng.uniform(y0 - L * .3, y1 + L * .3)]); a = (turn(*c) if callable(turn) else turn) + np.pi / 2 + rng.normal(0, lean); t = np.linspace(-.5, .5, int(L / 2))
        d = A([np.cos(a), np.sin(a)]); m = A([-d[1], d[0]]); b = rng.normal(0, 1, 2) * sway; o.append(c + np.outer(t * L, d) + np.outer(b[0] * (t * t * 4 - .5) + b[1] * np.sin(t * 5), m))
    return o
def seen(tone, line, sig=1.5, off=3.):
    "How far a line stands out: tone on it minus tone `off` mm to either side, as an eye at reading distance would average it."
    g = tone.look(sig); p = res(line, 1.); t = np.gradient(p, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; n = np.c_[-t[:, 1], t[:, 0]]; f = lambda q: nd.map_coordinates(g, [q[:, 1] * F / 2, q[:, 0] * F / 2], order=1, mode="nearest"); return float(np.mean(f(p) - (f(p + n * off) + f(p - n * off)) / 2))
def run(space):
    "python r13_marden_x.py [save] names..."
    a = sys.argv[1:]; final = "save" in a
    for k, f in list(space.items()):
        if callable(f) and k[:3] in a:
            t = time.time(); s, size = f(); out(k.replace("_", "-"), s, size, f.__doc__, final); print(round(time.time() - t, 1), "s", flush=True)

# ---- material that has nothing to do with him
import csv
def birds(which="stork", least=400):
    "Flights: lists of (x, y) in km, north up, one per animal; split where the tag was silent for long."
    f = next((ROOT / ".local/gesture/corpus/animal").rglob(which + "-gps.csv")); d = {}
    for r in csv.DictReader(open(f)):
        if r["location-long"]: d.setdefault(r["individual-local-identifier"], []).append((np.datetime64(r["timestamp"].replace(" ", "T")).astype("datetime64[s]").astype(int), float(r["location-long"]), float(r["location-lat"])))
    o = []
    for v in d.values():
        v = A(sorted(v)); g = np.flatnonzero(np.diff(v[:, 0]) > 3600 * (3 if which != 'stork' else 60))
        for q in np.split(v, g + 1):
            if len(q) >= least: o.append(np.c_[(q[:, 1] - q[0, 1]) * 111.3 * np.cos(np.radians(q[:, 2].mean())), -(q[:, 2] - q[0, 2]) * 111.3])
    return o
def smooth(p, s): return np.c_[nd.gaussian_filter1d(p[:, 0], s, mode="nearest"), nd.gaussian_filter1d(p[:, 1], s, mode="nearest")]
def passes(strokes, W, H, cell=.5):
    "How often the pen goes over the worst spots: the 99.9th percentile and the maximum of strokes per half millimetre."
    n = np.zeros((int(H / cell) + 1, int(W / cell) + 1), np.int32)
    for s in strokes:
        p = res(s["p"], cell * .8); i = np.unique(np.clip((p / cell).astype(int), 0, [n.shape[1] - 1, n.shape[0] - 1]), axis=0); np.add.at(n, (i[:, 1], i[:, 0]), max(1, 1))
    return dict(p999=int(np.percentile(n, 99.9)), most=int(n.max()))
def limit(strokes, W, H, most=5, cell=.5):
    "Lift the pen where the paper has already taken `most` passes."
    n = np.zeros((int(H / cell) + 1, int(W / cell) + 1), np.int32); o = []
    for s in strokes:
        p = res(s["p"], cell * .8); i = np.clip((p / cell).astype(int), 0, [n.shape[1] - 1, n.shape[0] - 1]); ok = n[i[:, 1], i[:, 0]] < most; e = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0])); u = np.unique(i[ok], axis=0); n[u[:, 1], u[:, 0]] += 1
        o += [{**s, "p": p[a:b]} for a, b in zip(e[::2], e[1::2]) if b - a > 3]
    return o
