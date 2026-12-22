"""vectors: a line retold to a listener who remembers.

A line invents its own habits, then its path is told again and again. The listener keeps a
table of what usually follows what. Each telling skips what the listener could have guessed (the pen
goes straight to the next thing) and enlarges what it could not. It may only use so much ink. So two
wishes disagree in every row: say what is unexpected, and be brief. Nothing aims at a score.

    from vectors_gen import generate, PARAMS
    strokes, size = generate(7, place="rows", ink=.8)
    vectors_gen.py --seed 1 --count 12 [--set place=object --set tellings=9] [--name run]

A parameter left out is chosen by the seed. cut(strokes, size) does one telling of ANY drawing.
"""
import argparse, os, sys
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"): os.environ.setdefault(_v, "1")
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import numpy as np
from scipy.ndimage import gaussian_filter1d as G, uniform_filter1d as U
from vectors_bored import bored
from vectors_retell import hear, resample, level, EDGE

PARAMS = {
 "place": dict(default="rows", choices=["rows", "object", "walk", "page"], say="Where each telling goes: under the last one, on top of it, somewhere beside it, or next along a line, like writing."),
 "tellings": dict(default=20, min=2, max=120, say="How many times the line is told."),
 "habit": dict(default=.45, min=0, max=1, say="Character of the first line: 0 square and patient, 1 crumbling and curly."),
 "registers": dict(default=2, min=1, max=5, say="How many different manners the first line passes through."),
 "ink": dict(default=.9, min=.3, max=2.5, say="Ink allowed for the last telling, against the first: low empties the drawing, high clogs it."),
 "exaggerate": dict(default=.6, min=0, max=2, say="How much larger the unexpected is told."),
 "memory": dict(default=.985, min=.85, max=.999, say="How long the listener remembers; short memory finds everything surprising again."),
 "scope": dict(default=10, min=3, max=40, say="Size of the things that get exaggerated: small ticks or whole limbs."),
 "patience": dict(default=.4, min=0, max=1, say="How long the teller accepts repeating itself before it shouts: 0 never lets the drawing settle, 1 lets it repeat for ever."),
 "lean": dict(default=0., min=-1, max=1, say="One side of the sheet is told to a more forgiving listener than the other."),
 "stiff": dict(default=.5, min=0, max=1, say="1 keeps the straight shortcuts as they are, 0 lets each telling soften them."),
}

def ration(p, most):
    """A line that has gone straight for a while gets shorter and shorter steps."""
    d = np.diff(p, axis=0); a = np.arctan2(d[:, 1], d[:, 0]); t = np.abs((np.diff(a) + np.pi) % (2 * np.pi) - np.pi); run = np.zeros(len(d))
    for i in range(1, len(d)): run[i] = run[i - 1] + np.hypot(*d[i]) if t[i - 1] < .08 else 0
    return np.vstack([p[:1], p[0] + np.cumsum(d / (1 + (run / most) ** 2)[:, None], 0)])

def first_line(r, habit, registers, length):
    """The bored line of vectors_bored, passing through several manners."""
    P = []; x = y = 400.; a = 0.
    for _ in range(registers):
        h = np.clip(habit + r.normal(0, .3 if registers > 1 else 0), 0, 1); A = r.choice([1.5708, 1.5708, 2.2, .8, 2.9]) if h > .25 else 1.5708
        T = np.array([-A, -.7 * h, -.18 * h - .01, 0, .18 * h + .01, .7 * h, A]); big = np.exp(r.uniform(0, 1.9)) * (1.3 - h); S = np.array([1, 1.1, 1.4, 1 + 2.2 * big, 1.4, 1.1, 1]) * np.exp(r.normal(0, .3)) * 1.3
        n = max(12, int(length / registers / S.mean() * r.uniform(.6, 1.4)))
        o = bored(n, 800, 800, x, y, a, r.uniform(.3, 1.7), r.uniform(1, 6), float(r.uniform(20, 160)), .97, .1, .3, 5, T, S, r.random((n, 7)), 1.6, 0., 8.)
        P.append(o[:, :2]); x, y = o[-1, :2]; a = float(np.arctan2(*(o[-1, :2] - o[-2, :2])[::-1])) + r.normal(0, .5)
    return ration(np.vstack(P), length / registers * r.uniform(.02, .16))

def retell(p, c, ink, exaggerate, memory, scope, lean, stiff, ds=.5):
    q = resample(p, ds); d = np.diff(q, axis=0); a = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    b = U(np.r_[0, hear(np.searchsorted(EDGE, np.diff(a)), c, memory, .12), 0], 7); x = q[:, 0]; b = b * (1 + .9 * lean * (2 * (x - x.min()) / np.ptp(x) - 1)); u = np.argsort(np.argsort(b, kind="stable"), kind="stable") / len(b)
    base = G(q, scope, axis=0, mode="nearest"); q = base + (q - base) * (1 + exaggerate * G(np.clip(u - .4, 0, 1) ** 2 * 2.8, 3))[:, None]
    lo, hi = 0., .97
    for _ in range(9):                                         # be brief: skip until the ink fits
        m = (lo + hi) / 2; k = u >= m; k[[0, -1]] = 1; L = np.hypot(*np.diff(q[k], axis=0).T).sum(); lo, hi = (m, hi) if L > ink else (lo, m)
    k = u >= hi; k[[0, -1]] = 1; q = resample(q[k], ds)
    return (G(q, 4 * (1 - stiff) ** 2, axis=0, mode="nearest") if stiff < .98 else q), float(b.mean())

def pick(seed, given):
    r = np.random.default_rng([seed, 77]); v = dict(place=str(r.choice(["rows", "object", "walk", "page"], p=[.32, .14, .28, .26])), habit=r.uniform(0, .8), registers=int(r.integers(1, 5)), ink=np.exp(r.uniform(-.8, .4)), exaggerate=r.uniform(.2, 1.1), memory=1 - np.exp(r.uniform(-6, -2.5)), scope=np.exp(r.uniform(1.4, 3.3)), lean=float(r.choice([0, 0, r.uniform(-1, 1)])), stiff=r.uniform(.05, 1), patience=r.uniform(0, .9))
    v["tellings"] = int(dict(rows=r.integers(9, 34), object=r.integers(2, 7), walk=r.integers(4, 11), page=r.integers(8, 90))[v["place"]]); given = {k: g for k, g in given.items() if g is not None}
    if "place" in given and "tellings" not in given: v["tellings"] = dict(rows=20, object=4, walk=6, page=35)[given["place"]]
    for k in given:
        if k not in PARAMS: raise KeyError(k)
    v.update(given); return v

def generate(seed, **params):
    v = pick(seed, params); r = np.random.default_rng([seed, 1]); n = int(v["tellings"]); size = [(300, 218), (218, 300), (260, 260)][r.integers(3)]; W, H = size; m = 22; how = v["place"]; R = np.array([W - 2 * m, H - 2 * m], float)
    p = first_line(r, v["habit"], int(v["registers"]), dict(rows=r.uniform(600, 1700), object=r.uniform(900, 2200), walk=r.uniform(350, 900), page=r.uniform(120, 420))[how]); c = np.zeros((7, 7, 7)); T = []; B = []
    if how == "page":                                          # figures in lines, each joined to the next
        cols = int(np.clip(round(np.sqrt(n * R[0] / R[1] * r.uniform(.45, 1.3))), 1, n)); lines = -(-n // cols); cell = R / [cols, lines]; box = cell * [r.uniform(.7, 1.05), r.uniform(.75, 1.25)]
    else: box = dict(rows=R * [1, r.uniform(1.2, 2.6) / max(3, n)], object=R, walk=R * [.5, .55])[how]
    if how == "rows":                                          # unroll the first line until it is as long as a row
        p = level(p, np.ptp(p[:, 0])); p[:, 0] += np.linspace(0, 1, len(p)) * max(0, np.ptp(p[:, 1]) * box[0] / box[1] - np.ptp(p[:, 0]))
    def fit(p):
        o = p - p.min(0); o = o * min(box / np.maximum(np.ptp(o, 0), 1e-6))
        return o - [0, np.median(o[:, 1])] if how == "rows" else o
    p = fit(p); L0 = np.hypot(*np.diff(p, axis=0).T).sum(); T.append(p); B.append(0); ds = .5 if how != "page" else min(.5, L0 / 260); scope = v["scope"] * (.5 if how == "page" else 1)
    narrow = r.uniform(.15, .95); shout = 1.; half = lambda p: resample(p, np.hypot(*np.diff(p, axis=0).T).sum() / 121)[:120]
    for i in range(1, n):
        was = half(p); p, b = retell(p, c, L0 * v["ink"] ** (i / max(1, n - 1)) * shout ** .4, v["exaggerate"] * shout, v["memory"], scope, v["lean"], v["stiff"], ds)
        o = p - p.min(0); k = min(1, *(box * [1, 1.6 if how == "rows" else 1] / np.maximum(np.ptp(o, 0), 1e-6))); p = p.mean(0) + (p - p.mean(0)) * k if how == "rows" else fit(p)
        if how == "rows" and (wide := np.ptp(p[:, 0])) < narrow * box[0]: p[:, 0] += np.linspace(-.5, .5, len(p)) * (narrow * box[0] - wide) * (1 if p[-1, 0] > p[0, 0] else -1)      # too thin: unroll again
        if how == "rows": p = p + [max(0, 10 - m - p[:, 0].min()) - max(0, p[:, 0].max() - (W - m - 10)), 0]      # lean on the edge, not over it
        T.append(p); B.append(b)
        now = half(p); m_ = min(len(now), len(was)); same = np.hypot(*(now[:m_] - was[:m_]).T).mean() / np.hypot(*np.ptp(p, 0))      # too much like the last telling?
        shout = min(4., shout * 1.3) if same < .05 * (1 - v["patience"]) else 1 + (shout - 1) * .6
    S = []; loud = set(np.argsort(B)[::-1][:max(1, n // 9)]) if n > 2 else set(); path = np.cumsum(r.normal(0, 1, (n, 2)), 0); path = (path - path.min(0)) / np.ptp(path, 0) if n > 1 else path * 0
    for i, p in enumerate(T):
        if how == "rows": q = p + [m, m + box[1] / 3 + (R[1] - box[1] / 2) * i / max(1, n - 1)]
        elif how == "object": q = p + (np.array([W, H]) - np.ptp(p, 0)) / 2
        elif how == "walk": q = p + m + path[i] * (R - np.ptp(p, 0))
        else: q = p + m + cell * [i % cols, i // cols] + (cell - np.ptp(p, 0)) / 2
        w = .3 if how != "object" else [.25, .25, .8, .35, .25, .5][(n - 1 - i) % 6]
        S.append(dict(p=q, w=.7 if i in loud and how != "object" else w))
    if how == "page":
        J = []
        for k in range(0, n, cols):                            # one pen-down line per line of the page
            J.append(dict(p=np.vstack([s["p"] for s in S[k:k + cols]]), w=.3))
        S = J + [dict(p=s["p"], w=.6) for i, s in enumerate(S) if i in loud]
    A = np.vstack([s["p"] for s in S]); lo, hi = A.min(0), A.max(0); full = np.array([W, H]) - 16.; k = min(1, *(full / np.maximum(hi - lo, 1e-6)))
    off = np.clip((lo + hi) / 2, 8 + (hi - lo) * k / 2, 8 + full - (hi - lo) * k / 2) - (lo + hi) / 2 * k
    return [dict(s, p=s["p"] * k + off) for s in S], size

def cut(strokes, size, skip=.6, flip=False, look=2, smooth=9):
    """One telling of any drawing: straight lines wherever each line only kept its habit."""
    from vectors import felt
    F = felt(strokes, size, k=look, smooth=smooth); lim = np.quantile(np.concatenate([b for *_, b in F]), skip); out = []
    for p, w, b in F:
        k = (b < lim) if flip else (b >= lim); k[[0, -1]] = 1; out.append(dict(p=p[k], w=w))
    return out

if __name__ == "__main__":
    from ink import save
    ap = argparse.ArgumentParser(); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--count", type=int, default=1); ap.add_argument("--set", action="append", default=[]); ap.add_argument("--name", default="gen"); z = ap.parse_args(); kw = {}
    for s in z.set:
        k, g = s.split("=", 1)
        if k not in PARAMS: ap.error(f"no parameter {k}; there are {', '.join(PARAMS)}")
        q = PARAMS[k]
        if "choices" in q:
            if g not in q["choices"]: ap.error(f"{k} is one of {q['choices']}")
            kw[k] = g
        else: kw[k] = type(q["default"])(float(g)); assert q["min"] <= kw[k] <= q["max"], f"{k} runs from {q['min']} to {q['max']}"
    for s in range(z.seed, z.seed + z.count):
        S, size = generate(s, **kw); print(save("vectors", f"{z.name}-{s}", S, size=size, seed=s, params=pick(s, kw)))
