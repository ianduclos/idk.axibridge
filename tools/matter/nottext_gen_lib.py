"""shared by the two nottext generators: fast covering, fitting to the sheet, parameters, command line."""
from nottext_h import *
import argparse
def lines(S): return np.array([LineString(q) for q in S if len(q) > 1 and np.ptp(q, axis=0).max() > 1e-6], dtype=object)
def pieces(q, G, inside=False, step=.35):
    """the parts of one line outside (or inside) G, in drawing order. a line that crosses itself stays one line."""
    d = np.hypot(*np.diff(q, axis=0).T); m = np.maximum(1, np.ceil(d/step)).astype(int); i = np.repeat(np.arange(len(d)), m); o = np.arange(len(i))-np.repeat(np.r_[0, np.cumsum(m)[:-1]], m)
    p = np.r_[q[i]+(q[i+1]-q[i])*(o/m[i])[:, None], q[-1:]]; ok = shapely.contains_xy(G, p[:, 0], p[:, 1]) == inside; e = np.flatnonzero(ok[1:] != ok[:-1])
    a, b = np.where(ok[e, None], p[e], p[e+1]), np.where(ok[e, None], p[e+1], p[e])   # a is kept, b is not: close in on the edge
    for _ in range(6): c = (a+b)/2; k = shapely.contains_xy(G, c[:, 0], c[:, 1]) == inside; a, b = np.where(k[:, None], c, a), np.where(k[:, None], b, c)
    out = []; cuts = np.r_[-1, e, len(p)-1]
    for j in range(len(cuts)-1):
        s, t_ = cuts[j]+1, cuts[j+1]
        if ok[s]: z = [p[s:t_+1]]; z = ([a[j-1:j]] if j > 0 else [])+z+([a[j:j+1]] if j < len(e) else []); out.append(np.concatenate(z))
    return out
class Sheet:
    """what is on the paper. laying something down removes whatever is under it."""
    def __init__(s): s.L = np.array([], dtype=object)
    def lay(s, S, ground=None):
        if ground is not None and len(s.L):
            shapely.prepare(ground); hit = shapely.intersects(s.L, ground); cut = lines([z for g in s.L[hit] for z in pieces(np.array(g.coords), ground)]); s.L = np.r_[s.L[~hit], cut]
        s.L = np.r_[s.L, lines(S)]
    def frame(s, G): s.L = lines([z for g in s.L for z in pieces(np.array(g.coords), G, True)])
    def strokes(s, least): return [np.array(g.coords) for g in s.L if g.geom_type == "LineString" and g.length > least]
def fit(S, size, margin=8., grow=False):
    if not S: return S
    a = np.min([q.min(0) for q in S], 0); b = np.max([q.max(0) for q in S], 0); W = np.array(size)-2*margin; k = min(W/(b-a)); k = k if grow else min(1, k)
    c = (a+b)/2; o = np.clip(c, margin+k*(b-a)/2, np.array(size)-margin-k*(b-a)/2); return [(q-c)*k+o for q in S]
def settle(PARAMS, r, given):
    """defaults, then the seed wanders around them by `vary`; what the caller sets is kept exactly"""
    bad = set(given)-set(PARAMS); 
    if bad: raise ValueError(f"unknown parameter {sorted(bad)}")
    v = float(given.get("vary", PARAMS["vary"]["default"])); out = {}
    for k, p in PARAMS.items():
        if "choices" in p:
            d = given.get(k, p["default"])
            if d not in p["choices"]: raise ValueError(f"{k}: one of {p['choices']}")
            j = int(r.integers(len(p["choices"])-1)); out[k] = [c for c in p["choices"] if c != "any"][j] if d == "any" else d; continue
        z = r.normal(); d = p["default"]
        if k in given: x = float(given[k])
        elif k == "vary": x = v
        elif p["min"] <= 0: x = d+z*v*.3*(p["max"]-p["min"])
        else: x = d*math.exp(z*v*.6)
        x = min(p["max"], max(p["min"], x)); out[k] = int(round(x)) if p.get("int") else x
    return out
def cli(PARAMS, generate, tag):
    a = argparse.ArgumentParser(); a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[], metavar="name=value"); a.add_argument("--name", default=tag); o = a.parse_args(); kw = {}
    for s in o.set:
        k, v = s.split("=", 1)
        if k not in PARAMS: a.error(f"no parameter {k}; there are {', '.join(PARAMS)}")
        kw[k] = v if "choices" in PARAMS[k] else float(v)
    for s in range(o.seed, o.seed+o.count):
        t = time.time(); S, size = generate(s, **kw); f = ink.save(PY, f"{o.name}-{s:04d}", S, size, seed=s, params={"generator": tag, **kw}, pen=.2); print(f.name, len(S), f"{time.time()-t:.1f}s", flush=True)
