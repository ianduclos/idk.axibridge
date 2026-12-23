"""Synthesis: small proofs for REMAKES.md. Each one tests a single idea on a loved sheet and renders it with real_pen
into .local/matter/out/synthesis/remake/. Proofs, not finished sheets.
usage: synthesis_remakes.py weight <thread/name> | slits | all"""
import json, sys, time
from pathlib import Path
import numpy as np
from scipy import ndimage as nd
HERE = Path(__file__).resolve().parent; R = HERE.parents[1]; OUT = R / ".local/matter/out"; DST = OUT / "synthesis/remake"
sys.path.insert(0, str(HERE)); import real_pen as rp

def scaled(name):
    "Strokes of an old sheet, already at A2 size (width `v` scaled too), and that size."
    t, n = name.split("/"); d = json.loads(next((OUT / t).rglob(n + ".json")).read_text()); W, H = d["size"]; sw, sh = rp.A2
    if (W > H) != (sw > sh): sw, sh = sh, sw
    k = min((sw - 2 * rp.MARGIN) / W, (sh - 2 * rp.MARGIN) / H)
    return [dict(p=np.asarray(s["p"], float) * k, w=s["w"] * k, c=s["c"], **({"v": np.asarray(s["v"], float) * k} if "v" in s else {})) for s in d["strokes"] if len(s["p"]) > 2], (W * k, H * k)

def runs(i, least):
    "Smooth a row of labels so that no run is shorter than `least` points, then return (start, end, label)."
    i = nd.median_filter(i, size=max(3, least | 1), mode="nearest"); e = np.flatnonzero(np.diff(i)) + 1; a = np.r_[0, e]; b = np.r_[e, len(i)]
    return [(x, y, int(i[x])) for x, y in zip(a, b)]

def weight_as_pens(S, pens=(.2, .4, .8), gone=.12, least=5.):
    """A line whose weight changes becomes pieces drawn by two or three pens of the same colour: thin, middle, thick.
    Where the weight falls under `gone` the pen is lifted. No piece is shorter than `least` mm, so nothing turns into dots."""
    o = []; cut = np.sqrt(np.array(pens[:-1]) * np.array(pens[1:]))
    for s in S:
        if "v" not in s: o.append(dict(s, w=rp.real_width(s["w"]))); continue
        p, v = s["p"], s["v"]; step = max(1e-6, np.hypot(*np.diff(p, axis=0).T).mean()); lab = np.where(v < gone, -1, np.searchsorted(cut, v))
        for a, b, k in runs(lab, int(least / step)):
            if k >= 0 and (b - a) * step >= least: o.append(dict(p=p[max(0, a - 1):b + 1], w=pens[k], c=s["c"]))
    return o

def weight_as_lanes(S, nib=.3, gone=.12, least=6.):
    """One pen per colour. Weight becomes the NUMBER of lines side by side (1, 2 or 3 lanes, a nib apart) and the pen lifts where the line is gone.
    Lanes start and stop at different places, so a fade is a staggered edge of whole lines and never dashes."""
    o = []
    for s in S:
        if "v" not in s: o.append(dict(s, w=rp.real_width(s["w"]))); continue
        p, v = s["p"], s["v"]; step = max(1e-6, np.hypot(*np.diff(p, axis=0).T).mean()); t = np.gradient(p, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; n = np.c_[-t[:, 1], t[:, 0]]
        lanes = np.where(v < gone, 0, np.clip(np.round(v / nib), 1, 3)).astype(int)
        for j, off in ((1, 0.), (2, 1.), (3, -1.)):
            for a, b, k in runs((lanes >= j).astype(int), int(least / step)):
                if k and (b - a) * step >= least: o.append(dict(p=p[a:b] + n[a:b] * off * nib * 1.05, w=nib, c=s["c"]))
    return o

def weight(name):
    S, size = scaled(name); tag = name.replace("/", "__"); DST.mkdir(parents=True, exist_ok=True); out = {}
    for how, f in (("dashes", lambda q: rp.one_nib(q)), ("pens", weight_as_pens), ("lanes", weight_as_lanes)):
        q, sz, info = rp.to_a2(f(S), size, keep="pen"); rep = rp.report(q, sz); out[how] = dict(rep, pens=[(e["c"], e["w"], e["metres"], e["lifts"]) for e in info["pens"]])
        rp.picture(q, sz, px=2200).save(DST / f"{tag}-{how}.jpg", quality=88); x, y = sz[0] * .42, sz[1] * .42; rp.picture(q, sz, box=(x, y, 90, 60), ppmm=12).save(DST / f"{tag}-{how}-close.jpg", quality=88); print(tag, how, rep, flush=True)
    (DST / f"{tag}-weight.json").write_text(json.dumps(out, indent=1)); return out

def slits(seed=9):
    """r12 c02 again, designed at A2 with pens that exist. Black: a 0.7 mm felt tip, rows 4.4 mm apart. Colour: 0.3 mm pens.
    Two changes: every colour has its own lanes inside a slit (they sit side by side and mix in the eye, they are not stacked into brown),
    and a slit is never narrower than 0.6 mm where it is meant to be open, so spread cannot shut it."""
    import r12_lib as L; from r12_meet import roads; import r12_meet as M
    k = 564 / 860; W, H = 564., 390.; legs = M.roads(seed, 420, 4., gap=170, n=14); g = {}
    for c, t, q in legs:
        a = g.setdefault(c, np.zeros((int(H) // 2 + 1, int(W) // 2 + 1))); u = np.round(q * k / 2).astype(int); u = u[(u >= 0).all(1) & (u[:, 0] < a.shape[1]) & (u[:, 1] < a.shape[0])]; np.add.at(a, (u[:, 1], u[:, 0]), 1)
    g = {c: L.Grid(np.clip(nd.gaussian_filter(a, 7 * k) / (1.5 / k), 0, 1), W, H) for c, a in g.items()}; al = L.Grid(np.clip(sum(x.a for x in g.values()), 0, 1), W, H)
    p = 4.4; nib = .7; pen = .3; w = L.noise(W, H, 130 * k, 15); rows = L.rows_of(W, H, p, lambda q: np.c_[0 * q[:, 0], 6.5 * w.at(q)]); slit = lambda q: np.where(al.at(q) > .08, .6 + 2.6 * al.at(q), 0.)
    S = L.black(rows, p, slit, nib=nib); r = np.random.default_rng(5); cols = list(g)
    for q0 in rows:                       # lanes: 0.36 mm apart across the slit, handed to the colours in turn
        q = L.shift(q0, p / 2); s = slit(q0); n = int(np.floor((s.max() - .2) / .36))
        for i in range(max(0, n)):
            c = cols[i % len(cols)]; a = (i - (n - 1) / 2) * .36; on = (np.abs(a) < (s - .5) / 2) & (g[c].at(q) > .15 + .5 * r.random()); z = L.shift(q, a); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
            S += [dict(p=z[x:y], w=pen, c=c) for x, y in zip(e[::2], e[1::2]) if (y - x) * 1.5 > 6]
    S = [s for s in L.trim(S, W, H, 4) if len(s["p"]) > 1]; q, sz, info = rp.to_a2(S, (W, H), keep="pen"); rep = rp.report(q, sz); DST.mkdir(parents=True, exist_ok=True)
    rp.picture(q, sz, px=2200).save(DST / "c02-lanes.jpg", quality=88); rp.picture(q, sz, box=(220, 150, 90, 60), ppmm=12).save(DST / "c02-lanes-close.jpg", quality=88)
    (DST / "c02-lanes.json").write_text(json.dumps(dict(rep, pens=[(e["c"], e["w"], e["metres"], e["lifts"]) for e in info["pens"]]), indent=1)); print("slits", rep); return rep

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "weight": weight(a[1])
    elif a[0] == "slits": slits()
    else:
        for n in ("under/seed-005", "under3/seed-012", "between-f/f01-melting-rope"): weight(n)
        slits()
