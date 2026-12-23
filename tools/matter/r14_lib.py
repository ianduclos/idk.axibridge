"""Round 14, the one way to look at a sheet and the one way to save it. Nothing in this round is drawn by another renderer.

    from r14_lib import *
    look("try", S, thread="r14-built")                   a quick picture in work/, same rules, same pens
    look("try", S, thread="r14-built", box=(200, 150, 100, 70))    a close-up, box in mm
    save("a01-short-name", S, "one plain sentence", thread="r14-built")

Strokes are dicts(p = N x 2 points in mm on the A2 sheet, w = a pen one can buy, c = "#rrggbb"). Both refuse a sheet unless
  - it is A2, lying (594 x 420) or standing (size=(420, 594)), with no ink closer than EDGE mm to the paper's edge (crop() cuts to a window);
  - every w is in real_pen.REAL: .2 .3 .4 .5 .7 1 1.5 2 3 5, and no stroke carries `v` (a width that changes);
  - it needs at most PENS pens, a pen being one colour in one width.
Pens are put light to dark in the file, the order they would be drawn in. The report also says what is only worth knowing:
hours, passes on one spot, share of the line made of visible straight pieces (`faceted`), share of strokes that print as dots.
"""
import json, sys, time
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent))
import real_pen as RP
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / ".local/matter/out"
A2 = (594, 420); EDGE = 8.; PENS = 8; PPMM = 8

def crop(strokes, box):
    "Cut strokes to a window (x, y, w, h) in mm, exactly at its edge."
    import shapely
    b = shapely.box(box[0], box[1], box[0] + box[2], box[1] + box[3]); shapely.prepare(b); out = []
    for s in strokes:
        p = np.asarray(s["p"], float); lo, hi = p.min(0), p.max(0)
        if lo[0] >= box[0] and lo[1] >= box[1] and hi[0] <= box[0] + box[2] and hi[1] <= box[1] + box[3]: out.append(s); continue
        # piece by piece, so that a line which crosses itself is not cut at its crossings
        a, d = p[:-1], np.diff(p, axis=0); t0, t1 = np.zeros(len(a)), np.ones(len(a))
        for k in (0, 1):
            with np.errstate(divide="ignore", invalid="ignore"): u, v = (box[k] - a[:, k]) / d[:, k], (box[k] + box[k + 2] - a[:, k]) / d[:, k]
            flat = d[:, k] == 0; ok = (a[:, k] >= box[k]) & (a[:, k] <= box[k] + box[k + 2])
            t0 = np.maximum(t0, np.where(flat, np.where(ok, 0, 2), np.fmin(u, v))); t1 = np.minimum(t1, np.where(flat, np.where(ok, 1, -1), np.fmax(u, v)))
        run = []
        for i in range(len(a)):
            if t1[i] <= t0[i]:
                if len(run) > 1: out.append({**s, "p": np.array(run)})
                run = []; continue
            if not run: run = [a[i] + t0[i] * d[i]]
            run.append(a[i] + t1[i] * d[i])
            if t1[i] < 1: out.append({**s, "p": np.array(run)}); run = []
        if len(run) > 1: out.append({**s, "p": np.array(run)})
    return out

def check(strokes, size=A2):
    "The strokes, cleaned and put light to dark. Raises with every reason a pen could not draw them."
    bad = []; size = tuple(float(x) for x in size)
    if size not in ((594., 420.), (420., 594.)): bad.append(f"the sheet is {size}, not A2")
    if any("v" in s for s in strokes): bad.append("some strokes change width along the line (v)")
    w = {float(s["w"]) for s in strokes} - set(RP.REAL)
    if w: bad.append(f"no such pens: {sorted(w)[:8]}; there are {RP.REAL}")
    S = [dict(p=np.asarray(s["p"], float).reshape(-1, 2), w=float(s["w"]), c=s["c"].upper()) for s in strokes]; S = [s for s in S if len(s["p"]) > 1]
    if not S: raise ValueError("no strokes")
    P = np.vstack([s["p"] for s in S])
    if not np.isfinite(P).all(): bad.append("points that are not numbers")
    elif (P < EDGE - .01).any() or (P > np.array(size) - EDGE + .01).any(): bad.append(f"ink closer than {EDGE:g} mm to the paper's edge: {P.min(0).round(1)} to {P.max(0).round(1)}; use crop()")
    pens = {(s["c"], s["w"]) for s in S}
    if len(pens) > PENS: bad.append(f"{len(pens)} pens, at most {PENS}")
    if bad: raise ValueError("; ".join(bad))
    return sorted(S, key=lambda s: (-RP.rgb(s["c"]).sum(), s["c"], s["w"])), size

def faults(S):
    "faceted: share of the length in curves drawn with straight pieces over 1.2 mm (deliberate many-sided shapes count too)."
    tot = fac = 0.
    for s in S:
        v = np.diff(s["p"], axis=0); L = np.hypot(*v.T); v = v[L > 1e-6]; L = L[L > 1e-6]; tot += L.sum()
        if len(L) < 4: continue
        a = np.arctan2(v[:, 1], v[:, 0]); t = np.abs((np.diff(a) + np.pi) % (2 * np.pi) - np.pi); g = (t > np.radians(6)) & (t < np.radians(40)) & (np.minimum(L[1:], L[:-1]) > 1.2)
        g[1:] &= g[:-1].copy(); fac += L[1:][g].sum()
    return round(fac / max(tot, 1e-9), 3)

def paint(S, size, ppmm=PPMM, box=None):
    "real_pen.picture, in strips so that a full sheet does not fill the memory."
    if box: return RP.picture(S, size, box=box, ppmm=ppmm)
    im = Image.new("RGB", (int(size[0] * ppmm), int(size[1] * ppmm))); h = size[1] / 6; lo = np.array([s["p"][:, 1].min() for s in S]); hi = np.array([s["p"][:, 1].max() for s in S])
    for i in range(6): im.paste(RP.picture([s for s, a, b in zip(S, lo, hi) if b > i * h - 6 and a < i * h + h + 6], size, box=(0, i * h, size[0], h), ppmm=ppmm), (0, int(i * h * ppmm)))
    return im

def look(name, strokes, thread, size=A2, box=None):
    "A quick picture in work/. Whole sheet at 4 pixels per mm, or a close-up at 20."
    S, size = check(strokes, size); f = OUT / thread / "work" / f"{name}.jpg"; f.parent.mkdir(parents=True, exist_ok=True)
    paint(S, size, 20 if box else 4, box).save(f, quality=88); print(f.relative_to(ROOT), dict(RP.report(S, size, ppmm=4), faceted=faults(S)), flush=True); return f

def save(name, strokes, why, thread, size=A2, params=None):
    "A sheet to keep: picture and strokes in all/. Never overwrites."
    S, size = check(strokes, size); o = OUT / thread / "all"; o.mkdir(parents=True, exist_ok=True); f = o / f"{name}.jpg"
    if f.exists(): raise FileExistsError(f)
    pens = {}
    for s in S: pens[(s["c"], s["w"])] = pens.get((s["c"], s["w"]), 0) + float(np.hypot(*np.diff(s["p"], axis=0).T).sum()) / 1000
    r = dict(RP.report(S, size), faceted=faults(S), pens=[dict(c=c, w=w, metres=round(m, 1)) for (c, w), m in pens.items()])
    paint(S, size).save(f, quality=90)
    f.with_suffix(".json").write_text(json.dumps(dict(thread=thread, name=name, size=size, params=dict(params or {}, why=why), renderer="real_pen", report=r, t=time.time(), strokes=[dict(p=np.round(s["p"], 2).tolist(), w=s["w"], c=s["c"]) for s in S])))
    print(f.relative_to(ROOT), r, flush=True); return f
