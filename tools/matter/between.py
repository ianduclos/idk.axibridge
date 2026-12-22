"""BETWEEN: several pens draw the same sheet; hidden things move some of them. What you see is where the pens disagree.

One shared kit for the thread, so that what Ian keeps stays usable. Three parts:
  a sheet   any strokes: rows of a mark (`rows`), a Gesture Studies hand (`hand`), an old Matter drawing (`old`)
  a thing   what is hidden: `Shape` (closed, signed distance) or `Wire` (any strokes, distance, direction and side)
  a pen     colour, width, and a function xy -> offset in mm that says how the thing moves it
Colours are multiplied where they cross, as with real ink. save() keeps image and strokes like ink.save.
Run with the research interpreter: .local/gesture/.venv/bin/python
"""
import json, sys, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageDraw
from scipy.spatial import cKDTree
import shapely
from shapely.geometry import Polygon
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; OUT = ROOT / ".local/matter/out"
sys.path[:0] = [str(HERE), str(ROOT / "tools/gesture")]
A = np.array
INK, RED, BLUE, GREEN, YELLOW, CYAN, MAGENTA, ORANGE = "#100F0F", "#D14D41", "#4385BE", "#879A39", "#D0A215", "#3AA99F", "#CE5D97", "#DA702C"
MARKS = dict(key=[[0, 0], [0, -1], [.55, -1], [.55, 0], [1, 0]], step=[[0, 0], [.15, -1], [.5, -1], [.3, -.45], [.75, -.45], [.75, 0], [1, 0]],
    crook=[[0, 0], [.1, -.9], [.6, -1.05], [.7, -.5], [.2, -.4], [.35, .3], [.8, .25], [1, 0]], flat=[[0, 0], [1, 0]], tooth=[[0, 0], [.5, -1], [1, 0]],
    latch=[[0, 0], [.5, 0], [.5, -.8], [.1, -.8], [.1, -.35], [.85, -.35], [.85, -1.1], [1, -1.1], [1, 0]])
MARKS = {k: A(v, float) for k, v in MARKS.items()}

def res(p, d=.35):
    p = A(p, float); s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; keep = np.r_[True, np.diff(s) > 1e-9]; p, s = p[keep], s[keep]
    if len(p) < 2: return p
    t = np.linspace(0, s[-1], max(2, int(s[-1] / d) + 1)); return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]

def ease(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)

def rows(mark, W, H, cw, ch, rowh=None, x0=6, x1=None, y0=9, y1=None, span=None, d=.35):
    """Rows of a mark, each one line. mark: name, points, or f(i, j, u, v) -> points. span(j, y) -> (xa, xb) to cut a row short."""
    x1, y1, rowh = x1 or W - 6, y1 or H - 5, rowh or ch * 1.17; m = MARKS.get(mark) if isinstance(mark, str) else mark; out = []
    for j, y in enumerate(np.arange(y0, y1, rowh)):
        a, b = span(j, y) if span else (x0, x1); xs = np.arange(x0, x1 - cw * .6, cw); xs = xs[(xs >= a) & (xs <= b - cw * .6)]
        if len(xs): out.append(res(np.vstack([(m(i, j, x / W, y / H) if callable(m) else m) * [cw, ch] + [x, y] for i, x in enumerate(xs)]), d))
    return out

def hand(name, seed=1, length=4., box=(20, 20, 260, 180), joins="smooth"):
    """A line by one of the Gesture Studies hands, fitted into box (x, y, w, h)."""
    from gesture import kit
    s = kit.run(dict(kit=1, frame=[300., 200.], seed=seed, margin=5., parts=[dict(voice=dict(id="hand", hand=name, length=length, joins=joins), modulators=[])]))
    return fit([A(m.points, float) for m in s.marks], box)

def old(name, box=None, wide=None):
    """Strokes of an earlier drawing, 'thread/name'. wide=mm keeps only lines at least that wide."""
    t, n = name.split("/"); d = json.loads(next((OUT / t).rglob(n + ".json")).read_text()); q = [A(s["p"], float) for s in d["strokes"] if len(s["p"]) > 1 and (not wide or s["w"] >= wide)]
    return fit(q, box) if box else q

def fit(q, box, turn=0.):
    c, s = np.cos(turn), np.sin(turn); q = [p @ A([[c, s], [-s, c]]) for p in q]; a = np.vstack(q); lo, hi = a.min(0), a.max(0); k = min(box[2] / max(1e-6, hi[0] - lo[0]), box[3] / max(1e-6, hi[1] - lo[1]))
    return [(p - (lo + hi) / 2) * k + [box[0] + box[2] / 2, box[1] + box[3] / 2] for p in q]

class Shape:
    """A closed thing. d(xy): mm inside (+) or outside (-)."""
    def __init__(s, g): s.g = g if hasattr(g, "area") else Polygon(g).buffer(0); shapely.prepare(s.g); s.b = s.g.boundary; s.c = A(s.g.centroid.coords[0])
    def d(s, q): p = shapely.points(q); return shapely.distance(s.b, p) * np.where(shapely.contains(s.g, p), 1, -1)
    def inside(s, q, soft=6.): return ease(s.d(q) / soft)

class Wire:
    """Open lines. near(xy) -> distance, unit direction, unit normal, signed side, position along (0..1)."""
    def __init__(s, q, step=.4):
        q = [res(p, step) for p in q if len(p) > 1]; q = [p for p in q if len(p) > 2]; s.q = q; s.p = np.vstack(q); t = np.vstack([np.gradient(p, axis=0) for p in q]); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]
        s.t = t; s.u = np.concatenate([np.linspace(0, 1, len(p)) for p in q]); s.k = cKDTree(s.p)
    def near(s, q): d, i = s.k.query(q); t = s.t[i]; n = np.c_[-t[:, 1], t[:, 0]]; return d, t, n, np.sign(((q - s.p[i]) * n).sum(1)), s.u[i]
    def band(s, q, r): return ease(1 - s.near(q)[0] / r)

def turn(q, c, a): c0, s0 = np.cos(a), np.sin(a); v = q - c; return np.c_[v[:, 0] * c0 - v[:, 1] * s0, v[:, 0] * s0 + v[:, 1] * c0] - v

def pen(sheet, colour=INK, w=.4, move=None):
    """w: mm, or a function xy -> mm read on the unmoved sheet, for a line whose weight changes (0 or less lifts the pen)."""
    n = np.cumsum([len(p) for p in sheet])[:-1]
    if callable(w):
        q = np.vstack(sheet); v = np.split(w(q), n); m = np.split(q + move(q) if move else q, n); out = []
        for p, x in zip(m, v):
            e = np.flatnonzero(np.diff(np.r_[0, (x > .05).astype(int), 0])); out += [dict(p=p[a:b], w=float(x[a:b].mean()), v=x[a:b], c=colour) for a, b in zip(e[::2], e[1::2]) if b - a > 2]
        return out
    if move is None: return [dict(p=p, w=w, c=colour) for p in sheet]
    q = np.vstack(sheet); return [dict(p=p, w=w, c=colour) for p in np.split(q + move(q), n)]

def keep(strokes, where, least=1.):
    """Cut strokes to where(xy) is true."""
    out = []
    for s in strokes:
        m = where(s["p"]); e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); out += [{**s, "p": s["p"][a:b], **({"v": s["v"][a:b]} if "v" in s else {})} for a, b in zip(e[::2], e[1::2]) if b - a > 2 and (b - a) * .35 > least]
    return out

def ribbon(d, p, w, c):
    t = np.gradient(p, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; n = np.c_[-t[:, 1], t[:, 0]] * (np.maximum(w, 1.) / 2)[:, None]; a, b = p + n, p - n
    for i in range(0, len(p) - 1, 40): j = min(len(p), i + 41); d.polygon([tuple(v) for v in a[i:j]] + [tuple(v) for v in b[i:j][::-1]], fill=c)

def draw(strokes, size, px=2400, ss=2, bg="#FFFCF0"):
    k = px * ss / max(size); dim = (round(size[0] * k), round(size[1] * k)); im = None
    for c in dict.fromkeys(s["c"] for s in strokes):
        l = Image.new("RGB", dim, "white"); d = ImageDraw.Draw(l)
        for s in strokes:
            if s["c"] == c and "v" in s: ribbon(d, s["p"] * k, s["v"] * k, c)
            elif s["c"] == c and len(s["p"]) > 1: d.line([tuple(v) for v in s["p"] * k], fill=c, width=max(1, round(s["w"] * k)), joint="curve")
        im = l if im is None else ImageChops.multiply(im, l)
    im = ImageChops.multiply(im, Image.new("RGB", dim, bg)); return im.resize((dim[0] // ss, dim[1] // ss), Image.LANCZOS)

def save(name, strokes, size, seed=None, params=None, thread="between", px=None):
    o = OUT / thread / "all"; o.mkdir(parents=True, exist_ok=True); f = o / f"{name}.jpg"
    if f.exists(): raise FileExistsError(f)
    draw(strokes, size, px or (2400 if max(size) < 500 else 3600)).save(f, quality=90)
    f.with_suffix(".json").write_text(json.dumps(dict(thread=thread, name=name, seed=seed, size=size, params=params, t=time.time(), strokes=[dict(p=np.round(s["p"], 2).tolist(), w=s["w"], c=s["c"], **({"v": np.round(s["v"], 2).tolist()} if "v" in s else {})) for s in strokes])))

def main(space, thread="between"):
    """Run every probe function named like a01_... ; arguments pick some of them."""
    for k, f in list(space.items()):
        if len(k) > 3 and k[1:3].isdigit() and k[3] == "_" and getattr(f, "__module__", "") == "__main__" and (len(sys.argv) < 2 or k[:3] in sys.argv[1:]):
            if (OUT / thread / "all" / f"{k.replace('_', '-')}.jpg").exists(): continue
            t = time.time()
            try: s, size = f(); save(k.replace("_", "-"), s, size, params=dict(why=f.__doc__), thread=thread); print(k, len(s), round(time.time() - t, 1), "s", flush=True)
            except Exception as e: import traceback; traceback.print_exc(); print(k, "FAILED", e)

def snips(name, seed=1, n=60, length=12, long=(.015, .05), tall=1.5):
    """Pieces cut from one long line by a Gesture hand, each turned to run from (0,0) to (1,0), so that they chain into rows."""
    p = res(hand(name, seed, length, (0, 0, 1000, 1000))[0], 1.); r = np.random.default_rng(seed); out = []
    for _ in range(6000):
        k = int(len(p) * r.uniform(*long)); a = r.integers(0, len(p) - k); q = p[a:a + k]; c = q[-1] - q[0]; L = np.hypot(*c)
        if L < .28 * k: continue
        q = (q - q[0]) @ A([[c[0], -c[1]], [c[1], c[0]]]) / L ** 2; q = q * [1, -1] if q[:, 1].max() > -q[:, 1].min() else q
        if .35 < np.ptp(q[:, 1]) < tall and np.ptp(q[:, 0]) < 1.9: out.append(res(q, .02))
        if len(out) == n: break
    return out

from scipy import ndimage as nd
class Grid:
    """Any picture laid over the sheet: an array sampled in mm. at(xy) reads it, slope(xy) reads its gradient per mm."""
    def __init__(s, a, W, H, blur=0.):
        s.k = A([a.shape[1] / W, a.shape[0] / H]); s.a = nd.gaussian_filter(a.astype(float), blur * s.k[0]) if blur else a.astype(float); s.g = np.gradient(s.a)
    def _r(s, a, q, o=1): return nd.map_coordinates(a, [q[:, 1] * s.k[1] - .5, q[:, 0] * s.k[0] - .5], order=o, mode="nearest")
    def at(s, q, o=1): return s._r(s.a, q, o)
    def slope(s, q): return np.c_[s._r(s.g[1], q) * s.k[0], s._r(s.g[0], q) * s.k[1]]

def faces(strokes, W, H, gap=3., step=.5, least=60.):
    """The areas a line drawing closes, small gaps bridged. Returns a Grid of labels (0 = outside) and how many there are."""
    im = Image.new("L", (int(W / step), int(H / step)), 0); d = ImageDraw.Draw(im)
    for p in strokes: d.line([tuple(v) for v in p / step], fill=255, width=2)
    d0 = nd.distance_transform_edt(np.array(im) == 0) * step; lab, n = nd.label(d0 > gap / 2); i = nd.distance_transform_edt(lab == 0, return_distances=False, return_indices=True); full = lab[tuple(i)]
    edge = set(np.unique(np.r_[full[0], full[-1], full[:, 0], full[:, -1]])); size = nd.sum(full > 0, full, range(n + 1)) * step * step; new = np.zeros(n + 1, int); c = 0
    for j in range(1, n + 1):
        if j not in edge and size[j] > least: c += 1; new[j] = c
    return Grid(new[full], W, H), c

def solid_depth(f, W, H, n=700, turn=(.5, .6), zoom=1.):
    """Depth picture (1 near, 0 nothing) of a distance function f(x, y, z), seen along z. Rays march through a box of side 2."""
    m = max(W, H); x, y = np.meshgrid((np.arange(int(n * W / m)) + .5) / n * 2 - W / m, (np.arange(int(n * H / m)) + .5) / n * 2 - H / m); x, y = x / zoom, y / zoom; z = np.full(x.shape, -1.5); a, b = turn
    for _ in range(70):
        u, v = x * np.cos(a) + z * np.sin(a), -x * np.sin(a) + z * np.cos(a); y2, v2 = y * np.cos(b) - v * np.sin(b), y * np.sin(b) + v * np.cos(b); z = np.minimum(z + f(u, y2, v2) * .8, 1.6)
    return np.where(z < 1.55, (1.5 - z) / 3, 0.)

def nibs(strokes, nib=.3, seed=0):
    """What a plotter can really draw. Every line gets the one width of its pen. Where a stroke asked for more, the pen goes over it again
    side by side; where it asked for less, the line breaks into dashes, denser or sparser, until it stops."""
    out = []; r = np.random.default_rng(seed)
    for s in strokes:
        p = s["p"]; v = s["v"] if "v" in s else np.full(len(p), float(s["w"]))
        if len(p) < 3: continue
        t = np.gradient(p, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; n = np.c_[-t[:, 1], t[:, 0]]; L = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; k = max(1, int(np.ceil(v.max() / nib - .35))); u = (L / 7 + r.random()) % 1
        for j in range(k):
            on = v > nib * (j + .35) if j else (v > nib * .92) | (u < np.clip(v / nib, 0, 1) ** 1.3); on &= v > .05; side_ = 0 if k == 1 else (j - (np.clip(np.round(v / nib), 1, k) - 1) / 2); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
            q = p + n * np.reshape(side_ * nib * .85, (-1, 1)) if k > 1 else p; out += [dict(p=q[a:b], w=nib, c=s["c"]) for a, b in zip(e[::2], e[1::2]) if b - a > 1]
    return out
def ink_time(strokes, speed=40., lift=.45):
    "Metres drawn, pen lifts, and hours, at `speed` mm/s with `lift` s for each lift. A rough guess, not a planner."
    m = sum(np.hypot(*np.diff(s["p"], axis=0).T).sum() for s in strokes); return dict(metres=round(m / 1000, 1), lifts=len(strokes), hours=round((m / speed + lift * len(strokes)) / 3600, 1))
