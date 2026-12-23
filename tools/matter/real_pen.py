"""REAL PEN: an honest preview of a Matter sheet, as ordinary pens would leave it on A2 paper.

Made for the synthesis (2026-12-23) because `between.draw` and `ink.draw` flatter: square ends, no darkening where a
colour crosses itself, no spread, and any width a stroke asks for. Use this one before showing a sheet to Ian.

    from real_pen import to_a2, picture, report
    s2, size2, pens = to_a2(strokes, size)          # fit the sheet on A2; every stroke gets a pen that exists
    picture(s2, size2).save("sheet.jpg")            # the whole sheet
    picture(s2, size2, box=(200, 150, 120, 85), ppmm=20)   # a close-up, box in mm
    report(s2, size2)                               # metres, lifts, hours, how often ink lands on one spot

    python real_pen.py <stroke.json> [out.jpg] [--box x,y,w,h] [--keep pen|look] [--nib mm]

WHAT IT DOES THAT THE OLD RENDERER DID NOT
  1. Round tip. A stroke is a disc dragged along its path, so ends are round and half a width longer at each end.
  2. One width per pen. A pen is (colour, width). Widths come from REAL, a list of tips one can buy; nothing between.
     A stroke that asks for a changing width (`v`) is first turned into side-by-side passes and dashes of one nib
     (`between.nibs`), then drawn like everything else.
  3. A2. Geometry is scaled to fit 594 x 420 mm less a margin. Pens do not scale: `keep="look"` picks the real pen
     nearest to the scaled width (the sheet keeps its tone if such a pen exists), `keep="pen"` keeps the pen the
     sheet was designed with (the sheet gets denser when it shrinks).
  4. Overlaps darken, the pen's own colour too. Ink is counted pass by pass at every spot and each pass absorbs light.
  5. Spread. A line on paper is a little wider than the tip.
  6. A small extra dose of ink where the pen lands.

EVERYTHING BELOW IS ASSUMED. NOTHING HAS BEEN MEASURED ON PAPER. Change the numbers after the first test sheet.
  REAL     the tips that exist: fineliners 0.2 to 0.7, felt tips 1 to 2, bullet markers 3 and 5 (line width on paper, mm).
  SPREAD   a line is 0.06 mm + 4 % wider than its tip.
  BLOT     landing adds 0.4 of a pass under the tip.
  INK      one pass gives the pen's stated colour. Further passes add absorbance (Beer-Lambert) but tire: the
           effect of n passes is SOAK * (1 - exp(-n / SOAK)), with SOAK = 3, so the fourth pass adds little.
  REGAP    a line that comes back over its own ink counts as a new pass only after it has travelled two widths + 1 mm.
  LIMIT    paper is assumed to take 4 passes in one spot before it pills or bleeds through. Felt tip on thin paper
           will take fewer, a fineliner on heavy paper more.
  CLOCK    40 mm/s with the pen down, 0.45 s for each lift, 120 s for each pen change. Pen-up travel is not counted.
           The UUNA TEK's real acceleration is unknown (docs/research/uunatek-3-a2-2026-11-23.md).
NOT MODELLED: a dark pen dragging wet ink into a light one, ink running dry, paper tooth, a tip wearing wider,
  bleeding along fibres, the order of pens (transparent inks multiply the same in any order here; on paper, go light to dark).
"""
import json, sys
from pathlib import Path
import numpy as np
import numba as nb
from PIL import Image

A2 = (594., 420.); MARGIN = 15.
REAL = (.2, .3, .4, .5, .7, 1., 1.5, 2., 3., 5.)
SPREAD = (.06, .04); BLOT = .4; SOAK = 3.; LIMIT = 4; PAPER = "#FFFCF0"
SPEED, LIFT, CHANGE = 40., .45, 120.
rgb = lambda h: np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255.

def real_width(w, widths=REAL):
    "The tip one can buy that is nearest to w (compared as ratios)."
    return min(widths, key=lambda x: abs(np.log(x / max(w, 1e-3))))

def one_nib(strokes, nib=None):
    "Strokes whose width changes along the line (`v`) become passes and dashes of one nib. Others pass through."
    if not any("v" in s for s in strokes): return strokes
    sys.path.insert(0, str(Path(__file__).resolve().parent)); import between
    out = []
    for c in dict.fromkeys(s["c"] for s in strokes):
        q = [s for s in strokes if s["c"] == c]; v = [s for s in q if "v" in s]
        if not v: out += q; continue
        n = nib or real_width(float(np.median(np.concatenate([np.asarray(s["v"], float) for s in v]))))
        out += between.nibs([dict(s, p=np.asarray(s["p"], float), **({"v": np.asarray(s["v"], float)} if "v" in s else {})) for s in q], n)
    return out

def to_a2(strokes, size, sheet=A2, margin=MARGIN, keep="look", widths=REAL, nib=None, turn="auto"):
    """Fit a sheet on A2. Returns strokes (p in mm on the A2 sheet, w a real pen), the sheet size, and the pens:
    a list of dicts(c, w, asked=[widths the drawing wanted, already scaled], metres, lifts)."""
    W, H = float(size[0]), float(size[1]); sw, sh = sheet
    if turn == "auto" and (W > H) != (sw > sh): sw, sh = sh, sw
    k = min((sw - 2 * margin) / W, (sh - 2 * margin) / H); off = np.array([(sw - W * k) / 2, (sh - H * k) / 2])
    S = []
    for s in strokes:
        p = np.asarray(s["p"], float).reshape(-1, 2)
        if len(p) < 2: continue
        d = dict(p=p * k + off, w=float(s.get("w", .4)) * k, c=s.get("c", "#100F0F"))
        if "v" in s: d["v"] = np.asarray(s["v"], float) * k
        S.append(d)
    if any("v" in s for s in S): S = one_nib(S, nib)
    pens = {}
    for s in S:
        asked = s["w"] if keep == "look" else s["w"] / k
        s["asked"] = asked; s["w"] = real_width(asked, widths); e = pens.setdefault((s["c"], s["w"]), dict(c=s["c"], w=s["w"], asked=set(), metres=0., lifts=0))
        e["asked"].add(round(asked, 2)); e["metres"] += float(np.hypot(*np.diff(s["p"], axis=0).T).sum()) / 1000; e["lifts"] += 1
    P = sorted(pens.values(), key=lambda e: -rgb(e["c"]).sum())      # light pens first
    for e in P: e["asked"] = sorted(e["asked"]); e["metres"] = round(e["metres"], 1)
    return S, (sw, sh), dict(scale=round(k, 3), pens=P)

@nb.njit(cache=True)
def _lay(cnt, sid, pos, xy, along, r, i, regap, blot):
    "Drag a disc of radius r (px) along xy. A pixel gets one pass each time the line arrives, not one per sample."
    H, W = cnt.shape; r2 = r * r
    for j in range(len(xy)):
        x, y = xy[j]; u0 = max(0, int(x - r)); u1 = min(W - 1, int(x + r) + 1); v0 = max(0, int(y - r)); v1 = min(H - 1, int(y + r) + 1)
        for v in range(v0, v1 + 1):
            for u in range(u0, u1 + 1):
                if (u + .5 - x) ** 2 + (v + .5 - y) ** 2 > r2: continue
                if sid[v, u] == i and along[j] - pos[v, u] < regap: pos[v, u] = along[j]; continue
                cnt[v, u] += 1. + (blot if j == 0 else 0.); sid[v, u] = i; pos[v, u] = along[j]

def passes(strokes, size, ppmm=10., box=None, spread=SPREAD, blot=BLOT):
    """How many times each pen passes over each spot. Returns {(colour, width): float array}, at ppmm pixels per mm.
    box = (x, y, w, h) in mm draws only that part."""
    x0, y0, bw, bh = box or (0, 0, size[0], size[1]); Wp, Hp = int(round(bw * ppmm)), int(round(bh * ppmm)); out = {}
    for c, w in dict.fromkeys((s["c"], s["w"]) for s in strokes):
        cnt = np.zeros((Hp, Wp), np.float32); sid = np.full((Hp, Wp), -1, np.int32); pos = np.zeros((Hp, Wp), np.float32)
        r = (w + spread[0] + spread[1] * w) / 2 * ppmm; step = max(.5, r / 4)
        for i, s in enumerate(strokes):
            if s["c"] != c or s["w"] != w: continue
            p = (np.asarray(s["p"], float) - [x0, y0]) * ppmm
            if p[:, 0].max() < -r or p[:, 1].max() < -r or p[:, 0].min() > Wp + r or p[:, 1].min() > Hp + r: continue
            L = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; t = np.linspace(0, L[-1], max(2, int(L[-1] / step) + 1))
            _lay(cnt, sid, pos, np.c_[np.interp(t, L, p[:, 0]), np.interp(t, L, p[:, 1])], t.astype(np.float64), r, i, 2 * (2 * r) + ppmm, blot)
        out[(c, w)] = cnt
    return out

def tired(n, soak=SOAK): return soak * (1 - np.exp(-n / soak)) / (soak * (1 - np.exp(-1 / soak)))

def picture(strokes, size, px=3000, box=None, ppmm=None, ss=None, paper=PAPER, counts=None):
    """The sheet as real pens would leave it. px: longest side of the picture; or give ppmm (pixels per mm) for a close-up.
    Ink is laid at 12 pixels per mm or finer and then reduced: coarser, fine even rows beat against the pixels and show bands that no paper has."""
    bw, bh = (box[2], box[3]) if box else size; ppmm = ppmm or px / max(bw, bh); ss = ss or max(2, int(np.ceil(12 / ppmm))); n = counts or passes(strokes, size, ppmm * ss, box)
    D = np.zeros(next(iter(n.values())).shape + (3,), np.float32) if n else np.zeros((int(bh * ppmm * ss), int(bw * ppmm * ss), 3), np.float32)
    for (c, w), a in n.items(): D += tired(a)[..., None] * (-np.log(np.maximum(rgb(c), .02))).astype(np.float32)
    im = np.exp(-D) * rgb(paper); H, W = im.shape[0] // ss * ss, im.shape[1] // ss * ss
    im = im[:H, :W].reshape(H // ss, ss, W // ss, ss, 3).mean((1, 3)); return Image.fromarray((im * 255).round().astype(np.uint8))

def report(strokes, size, pens=None, ppmm=5., limit=LIMIT):
    """What the sheet costs. inked: share of the sheet with any ink. passes_p95, passes_max: ink arrivals on one spot,
    all pens added. over_limit: share of the INKED area with more than `limit` passes. dots: share of strokes no longer
    than two widths of their pen (they print as dots, not lines)."""
    n = passes(strokes, size, ppmm, blot=0.); tot = sum(n.values()) if n else np.zeros((1, 1)); ink = tot > 0
    m = sum(float(np.hypot(*np.diff(s["p"], axis=0).T).sum()) for s in strokes) / 1000; lifts = len(strokes)
    short = sum(float(np.hypot(*np.diff(s["p"], axis=0).T).sum()) <= 2 * s["w"] for s in strokes); npen = len(n)
    return dict(n_pens=npen, metres=round(m, 1), lifts=lifts, hours=round((m * 1000 / SPEED + LIFT * lifts + CHANGE * npen) / 3600, 1),
        inked=round(float(ink.mean()), 3), passes_p95=round(float(np.percentile(tot[ink], 95)), 1) if ink.any() else 0, passes_max=round(float(tot.max()), 1),
        over_limit=round(float((tot[ink] > limit).mean()), 4) if ink.any() else 0, dots=round(short / max(1, lifts), 3))

def load(f):
    d = json.loads(Path(f).read_text()); return [dict(s, p=np.asarray(s["p"], float)) for s in d["strokes"] if isinstance(s, dict) and len(s["p"]) > 1], d["size"]

if __name__ == "__main__":
    a = sys.argv[1:]; opt = {a[i][2:]: a[i + 1] for i in range(len(a) - 1) if a[i].startswith("--")}; pos = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or not a[i - 1].startswith("--"))]
    S, size = load(pos[0]); S, size, info = to_a2(S, size, keep=opt.get("keep", "look"), nib=float(opt["nib"]) if "nib" in opt else None)
    box = tuple(float(x) for x in opt["box"].split(",")) if "box" in opt else None
    out = pos[1] if len(pos) > 1 else str(Path(pos[0]).with_suffix("")) + "-realpen.jpg"
    picture(S, size, box=box, ppmm=20 if box else None).save(out, quality=90); print(out); print(json.dumps(dict(info, **report(S, size)), default=str))
