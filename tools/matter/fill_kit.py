"""Shared by the three fill generators: parameters, invented acts, invented hidden things, the command line."""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from fill_core import *
from fill_honey import coil
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, minimum_filter1d
from shapely import affinity
from shapely.geometry import Point, box as sbox
from shapely.ops import unary_union

def resolve(seed, PARAMS, given):
    """What isn't given is drawn from the seed, between the default and anywhere in range, as far as `wander` lets it."""
    bad = set(given) - set(PARAMS)
    if bad: raise ValueError(f"unknown parameter {sorted(bad)}; known: {', '.join(PARAMS)}")
    r = rg([seed, 77]); w = float(given.get("wander", PARAMS["wander"]["default"])); out = {}
    for k, d in PARAMS.items():
        u, v = r.random(2)
        if "choices" in d:
            x = d["choices"][int(u * len(d["choices"]))] if v < w else d["default"]
            if k in given: x = type(d["default"])(given[k])
            if x not in d["choices"]: raise ValueError(f"{k} must be one of {d['choices']}")
        else:
            x = d["default"]
            if k != "wander": q = u ** d.get("lean", 1.); t = d["min"] * (d["max"] / d["min"]) ** q if d.get("log") else d["min"] + (d["max"] - d["min"]) * q; x = float(x + w * (t - x))
            if k in given: x = float(given[k])
            if not d["min"] <= x <= d["max"]: raise ValueError(f"{k} must be {d['min']}..{d['max']}")
            if isinstance(d["default"], int): x = int(round(x))
        out[k] = x
    return out

def invent(r, n):
    """An act nobody chose: n corners, mostly square turns, from (0,0) to (1,0)."""
    for _ in range(200):
        x, y = 0., 0.; P = [(0., 0.)]; up = True
        for i in range(n):
            if r.random() < .22: x, y = r.choice([0, .2, .45, .7, .95]), r.choice([-1.1, -.8, -.45, 0, .25])
            elif up: y = r.choice([-1.1, -.9, -.45, 0, .25])
            else: x = r.choice([0, .15, .4, .65, .9])
            up = not up; P.append((float(x), float(y)))
        P = A(P + [(P[-1][0], 0.), (1., 0.)]); d = np.hypot(*np.diff(P, axis=0).T); P = P[np.r_[True, d > 1e-6]]; L = d.sum()
        if np.ptp(P[:, 1]) > .8 and np.ptp(P[:, 0]) > .6 and 2.6 < L < 1.4 + n: return P
    return ACTS["key"]

def thing(r, size):
    """Something: two to four bars, plates or discs joined askew, sometimes with a hole."""
    q = []
    for _ in range(r.integers(1, 4)):
        w, h = size * r.uniform(.25, 1), size * r.uniform(.1, .5); g = Point(0, 0).buffer(size * r.uniform(.15, .38)) if r.random() < .25 else sbox(-w / 2, -h / 2, w / 2, h / 2)
        q.append(affinity.translate(affinity.rotate(g, r.choice([0, 0, 90, r.uniform(-60, 60)])), *(r.uniform(-.28, .28, 2) * size)))
    g = unary_union(q); g = max(g.geoms, key=lambda a: a.area) if g.geom_type != "Polygon" else g; c = g.representative_point()
    if r.random() < .5: g = g.difference(affinity.rotate(sbox(-size * .16, -size * .09, size * .16, size * .09), r.uniform(0, 90)).buffer(0) if r.random() < .5 else c.buffer(size * .1))
    g = max(g.geoms, key=lambda a: a.area) if g.geom_type != "Polygon" else g
    return affinity.rotate(g, r.uniform(-40, 40))

def scatter(r, k, W, H, lo=.28, hi=.62):
    return [affinity.translate(thing(r, min(W, H) * r.uniform(lo, hi)), r.uniform(.22, .78) * W, r.uniform(.2, .8) * H) for _ in range(k)]

def mask(polys, W, H, step=.5):
    """Signed distance (mm, negative inside) to a set of things, on a grid."""
    from PIL import Image, ImageDraw
    from scipy.ndimage import distance_transform_edt as edt
    n = (int(W / step) + 1, int(H / step) + 1); im = Image.new("L", n, 0); d = ImageDraw.Draw(im)
    for g in polys:
        d.polygon([(x / step, y / step) for x, y in g.exterior.coords], fill=1)
        for i in g.interiors: d.polygon([(x / step, y / step) for x, y in i.coords], fill=0)
    m = np.asarray(im) > 0
    return (edt(~m) - edt(m)) * step if m.any() else np.full(m.shape, 1e3)

def finish(s, W, H, e=.03, m=3.):
    """Keep everything on the sheet, as pen-down pieces."""
    out = []
    for d in s:
        p = np.asarray(d["p"], float)
        if len(p) < 2: continue
        on = (p[:, 0] > m) & (p[:, 0] < W - m) & (p[:, 1] > m) & (p[:, 1] < H - m)
        c = np.flatnonzero(np.diff(on.astype(int))) + 1
        out += [{**d, "p": clean(q, e)} for q, a in zip(np.split(p, c), np.split(on, c)) if a[0] and len(q) > 2]
    return out

def cli(generate, PARAMS, tag, doc):
    a = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter, epilog="\n".join(f"  {k:10} {d['default']!s:>6}  {d.get('choices') or (d['min'], d['max'])}  {d['say']}" for k, d in PARAMS.items()))
    a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[], metavar="name=value"); a.add_argument("--name", default=tag)
    o = a.parse_args(); given = dict(q.split("=", 1) for q in o.set)
    for i in range(o.seed, o.seed + o.count):
        s, size = generate(i, **given); n = "-".join([o.name, f"s{i:03d}"] + [f"{k}_{v}" for k, v in given.items()])
        try: save(T, n, s, size=size, seed=i, params={"generator": tag, **resolve(i, PARAMS, given)}); print(n, len(s), "lines")
        except FileExistsError: print("exists", n)
