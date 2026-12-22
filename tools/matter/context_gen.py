"""context: rows of one material, each copied from the row above. Somewhere under the sheet lies a thing that is never drawn.
Over it the copying goes wrong, towards another material; what went wrong is handed down, and may heal. Every row is one unbroken line.

    .local/gesture/.venv/bin/python tools/matter/context_gen.py --seed 3 --count 4 --set memory=0.9 --set leak=hand
"""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from context_o_lib import *

STUFF = ["stitch", "telling", "act", "scrap", "ruled"]
PARAMS = {
    "ground": dict(default="any", choices=["any"] + STUFF, help="What the rows are made of: heavy stitches, one accident told again and again, an invented act, a scrap of some other drawing, or plain ruled lines (only if asked for)."),
    "guest": dict(default="any", choices=["any"] + STUFF[:-1], help="What they turn into."),
    "hidden": dict(default="any", choices=["any", "machine", "bag", "thrown", "signs", "path"], help="The thing under the sheet that sets it off; it is never drawn."),
    "leak": dict(default="any", choices=["any", "all", "hand"], help="What gets through: everything, so rows are pulled off their course, or only the handwriting, on an undisturbed course."),
    "memory": dict(default=-1., min=-1, max=1, help="0: rows change only right over the thing. 1: what went wrong is never put right again, and runs to the bottom (below 0: the seed decides)."),
    "speed": dict(default=-1., min=-1, max=1, help="How fast a copy goes wrong over the thing: slowly by degrees, or at once with a hard shore (below 0: the seed decides)."),
    "slide": dict(default=-9., min=-9, max=5, help="How far the damage moves sideways from row to row, mm (-9: the seed decides)."),
    "rows": dict(default=0, min=0, max=64, help="Number of rows (0: the seed decides): few are huge and loud, many become cloth."),
    "meet": dict(default="any", choices=["any", "place", "count"], help="Two rows are blended where they stand at the same place, or where they are the same share of the way through; the second makes strangers in between."),
    "format": dict(default="any", choices=["any", "wide", "tall", "columns", "square"], help="The sheet; columns turns the rows upright."),
}

def lines_of(gen, seed, W, H, **p):
    z = [q for q in mat(gen, seed, **p)[0] if len(q) > 3]; z = fit(z, (8, 8, W - 8, H - 8), True); w = .55 * W
    z = sorted([res(q, .2) for q in z if np.ptp(q[:, 0]) > w], key=lambda q: np.median(q[:, 1])); return z

def scrap(r, W, N):
    """One stroke of a foreign drawing, joined end to end, a little smoother or rougher from row to row."""
    g = str(r.choice(["vectors_gen", "volume_gen", "xray_gen", "liquid_gen", "contraption_gen"])); S = [p for p in mat(g, int(r.integers(1, 400)))[0] if len(p) > 8]
    L = A([arc(p)[-1] for p in S]); p = S[int(r.choice(np.argsort(-L)[:6]))]; p = res(p, arc(p)[-1] / 1500); d = p[-1] - p[0]; a = np.arctan2(d[1], d[0]) if np.hypot(*d) > .15 * np.ptp(p, axis=0).max() else 0.
    p = turn([p], -a)[0]; p = p - p.min(0); k = int(r.integers(4, 15)); w = (W - 16) / k; p = p * (w * r.uniform(1., 1.5) / max(np.ptp(p[:, 0]), np.ptp(p[:, 1]) * .8)); out = []; s0, s1 = r.permutation([0., r.uniform(4, 45)])
    for j in range(N):
        u = j / max(1, N - 1); q = gf(p, .1 + s0 + (s1 - s0) * u, axis=0, mode="nearest"); out.append(res(np.vstack([q + [8 + i * w, 0] for i in range(k)]), .2))
    return out

def stuff(kind, r, W, H, N):
    s = int(r.integers(1, 2000))
    if kind == "ruled": return [A([[8., 0], [W - 8., 0]])] * 2
    if kind == "scrap": return scrap(r, W, N)
    for t in range(6):
        if kind == "stitch": z = lines_of("fill_silt_gen", s + t, W, H, settle=0, dropped=0, second="no")
        elif kind == "act": z = lines_of("fill_gen", s + t, W, H, nibs=1, silence=0, buried=0, across=int(r.integers(9, 30)))
        else: z = lines_of("liquid_drift_gen", s + t, W, H, joined="yes")
        if len(z) >= 3: return z
    return scrap(r, W, N)

def thing(kind, r, W, H, upper):
    """Distance to the hidden thing, mm; negative on it."""
    g = dict(machine="contraption_gen", bag="xray_gen", thrown="volume_gen", signs="contraption_signs_gen", path="vectors_gen")[kind]; S = mat(g, int(r.integers(1, 2000)))[0]
    w, h = W * r.uniform(.45, .95), H * (r.uniform(.3, .6) if upper else r.uniform(.6, .95)); x = r.uniform(0, W - w); y = r.uniform(.03, .15) * H if upper else r.uniform(.02, .98) * (H - h)
    g = raster(fit(S, (x, y, x + w, y + h), True), W, H, .5); D = edt(~g) * .5; want = r.uniform(.12, .3) * W * H * 4; fat = np.sort(D.ravel())[int(min(want, D.size - 1))]; return D - np.clip(fat, .6, 9.)

def spread(D, N, m, W, H, rate, heal, wide, slide):
    X = np.arange(0, W, .5); v = np.zeros(len(X)); out = []
    for y in np.linspace(m, H - m, N):
        on = look(D, np.c_[X, np.full(len(X), y)], .5) < 0; v = gf(np.interp(X - slide, X, v), wide, mode="nearest"); v = np.clip(v + on * rate * (1.15 - v) - heal * v * ~on, 0, 1); out.append(v.copy())
    return X, A(out)

def choose(seed, given):
    bad = set(given) - set(PARAMS)
    if bad: raise ValueError(f"unknown parameter {sorted(bad)}; known: {list(PARAMS)}")
    q = {k: rg([seed, 41, i]) for i, k in enumerate(PARAMS)}
    v = dict(ground=str(q["ground"].choice(STUFF, p=[.3, .27, .18, .25, 0.])), hidden=str(q["hidden"].choice(PARAMS["hidden"]["choices"][1:])), leak=str(q["leak"].choice(["all", "hand"], p=[.7, .3])),
             memory=float(q["memory"].choice([0., q["memory"].uniform(.3, .95), 1.], p=[.25, .55, .2])), speed=float(q["speed"].uniform(0, 1)), slide=float(q["slide"].choice([0., q["slide"].normal(0, 1.8)])),
             rows=int(q["rows"].choice([q["rows"].integers(7, 14), q["rows"].integers(20, 36), q["rows"].integers(36, 60)], p=[.22, .4, .38])), meet=str(q["meet"].choice(["place", "count"], p=[.65, .35])), format=str(q["format"].choice(["wide", "tall", "columns", "square"], p=[.4, .25, .2, .15])))
    left = [s for s in STUFF[:-1] if s != v["ground"]]; v["guest"] = str(q["guest"].choice(left))
    for k, x in given.items():
        d = PARAMS[k]; x = type(d["default"])(x)
        if "choices" in d and x not in d["choices"] or "min" in d and not d["min"] <= x <= d["max"]: raise ValueError(f"{k}={x}: {d.get('choices') or (d['min'], d['max'])}")
        if x != d["default"]: v[k] = x
    if v["ground"] == "ruled": v["meet"] = "place"   # a ruled line has no steps to count
    return v

def generate(seed, **params):
    v = choose(seed, params); r = [rg([seed, 7, i]) for i in range(6)]; W, H = dict(wide=(300, 218), tall=(218, 300), columns=(300, 218), square=(240, 240))[v["format"]]
    N = v["rows"]; m = 12 + 90 / N; gap = (H - 2 * m) / (N - 1); a, b = stuff(v["ground"], r[0], W, H, N), stuff(v["guest"], r[1], W, H, N); mem = v["memory"]
    D = thing(v["hidden"], r[2], W, H, mem > .25 and v["leak"] == "all"); rate = .05 * 20 ** v["speed"] * (40 / N) ** .5; rate = max(rate, .6) if mem == 0 else min(rate, 1.)
    heal = 1. if mem == 0 else .3 * (1 - mem) ** 2 * 40 / N; X, M = spread(D, N, m, W, H, rate, heal, r[3].uniform(.8, 5), v["slide"] if mem else 0.)
    if v["leak"] == "hand": M = gaussian_filter(M, (.8 + N / 30, 20))   # (f4) the hand changes with no shore at all: the body is blurred 10 mm sideways and a row or two down
    n = 12000; idx = np.arange(n); s = lambda z: np.c_[np.interp(np.linspace(0, len(z) - 1, n), np.arange(len(z)), z[:, 0]), np.interp(np.linspace(0, len(z) - 1, n), np.arange(len(z)), z[:, 1])]; lr = lambda z: z if z[0, 0] < z[-1, 0] else z[::-1]
    tall = lambda Z: np.median([np.ptp(gf(z[:, 1], 3)) for z in Z]); f = r[4]; ka, kb = (np.clip(gap * f.uniform(*u) / max(tall(Z), .3), .25, 5) if tall(Z) > .3 else 1. for Z, u in ((a, (1.1, 2.4)), (b, (1.6, 4.5) if v["leak"] == "all" else (.9, 1.7)))); out = []; run = 0.
    for k in range(N):
        y = m + k * gap; p, q = s(lr(a[k * len(a) // N])), s(lr(b[k * len(b) // N])); p[:, 1] = (p[:, 1] - p[:, 1].mean()) * ka; q[:, 1] = (q[:, 1] - q[:, 1].mean()) * kb; at = lambda z, i: np.c_[np.interp(i, idx, z[:, 0]), np.interp(i, idx, z[:, 1])]
        xs = lambda z: np.maximum.accumulate(gf(z[:, 0], 60)) + idx * 1e-7
        if v["meet"] == "place" and v["leak"] == "all": ip, iq = (np.interp(np.linspace(9, W - 9, n), xs(z), idx) for z in (p, q))
        else: ip = iq = idx.astype(float)
        g = np.interp(np.interp(ip, idx, xs(p)), X, M[k]); g = (g * g * (3 - 2 * g))[:, None]
        if v["leak"] == "all": z = at(p, ip) * (1 - g) + at(q, iq) * g
        else:   # (f4: sig 700 / frame 200, a course slow enough that its frame does not spin with the stitches) the course is kept; only the fast part of the line is exchanged, in the line's own frame
            sig = 700; P, Q = (gf(z, sig, axis=0, mode="nearest") for z in (p, q)); T, U = frame(P, 200); T2, U2 = frame(Q, 200); dq = q - Q; ia = np.interp((arc(p) * 1. + run) % (2 * arc(q)[-1]), np.r_[arc(q), 2 * arc(q)[-1] - arc(q)[::-1][1:]], np.r_[idx, idx[::-1][1:]]); run += 37.
            e = np.c_[(dq * T2).sum(1), (dq * U2).sum(1)]; e = at(e, ia); z = p * (1 - g) + g * (P + T * e[:, :1] + U * e[:, 1:])
        z = z + [0, y]; out.append(z[np.r_[True, np.hypot(*np.diff(z, axis=0).T) > .02]])
    out = crop(out, W, H, 3)
    if v["format"] == "columns": out = [np.c_[H - p[:, 1], p[:, 0]] for p in out]; W, H = H, W
    return [dict(p=p, w=.3 if N > 16 else .4) for p in out if arc(p)[-1] > 1], (W, H)

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, epilog="\n".join(f"  {k:8} {d['help']}" for k, d in PARAMS.items()))
    a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[], metavar="name=value"); a.add_argument("--name", default="gen"); o = a.parse_args(); given = dict(q.split("=", 1) for q in o.set)
    for i in range(o.seed, o.seed + o.count):
        import time; t = time.time(); S, size = generate(i, **given); n = "-".join([o.name, f"s{i}"] + [f"{k}_{v}" for k, v in given.items()]); v = choose(i, given)
        try: ink.save("context", n, S, size=size, seed=i, params=v); print(n, round(time.time() - t, 1), "s", {k: round(x, 2) if isinstance(x, float) else x for k, x in v.items()}, flush=True)
        except FileExistsError: print("exists", n)

if __name__ == "__main__": main()
