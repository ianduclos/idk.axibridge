"""Synthesis: measure every loved, kept or good Matter sheet through real_pen, at A2.
For each: pens asked and given, metres, lifts, hours, passes on one spot, and how far the honest picture's tone is
from the picture Ian judged. Writes .local/matter/out/synthesis/measure.json, real/<key>.jpg (whole sheet) and
pair/<key>.jpg (left: the old picture, right: real pens, same place, where the two differ most; 90 x 60 mm of A2).
usage: synthesis_measure.py [marks, default love,keep,good] [--only substring]"""
import json, sys, os
from pathlib import Path
import numpy as np
from PIL import Image
HERE = Path(__file__).resolve().parent; R = HERE.parents[1]; OUT = R / ".local/matter/out/synthesis"
sys.path.insert(0, str(HERE)); import real_pen as rp
Image.MAX_IMAGE_PIXELS = None

def lum(im, shape): return np.asarray(im.convert("L").resize(shape[::-1], Image.BOX), float) / 255

def one(row):
    key = row["key"]; img = R / row["image"]; js = img.with_suffix(".json")
    try:
        d = json.loads(js.read_text()); S0 = [s for s in d["strokes"] if isinstance(s, dict) and len(s["p"]) > 1]; size = d["size"]
        if not S0: return key, dict(error="no strokes")
        vary = sum("v" in s for s in S0); P = d.get("params") or {}
        asked0 = sorted({round(float(s.get("w", .4)), 2) for s in S0}); vr = [float(x) for s in S0 if "v" in s for x in (min(s["v"]), max(s["v"]))]
        S, sz, info = rp.to_a2(S0, size); rep = rp.report(S, sz)
        k = info["scale"]; off = np.array([(sz[0] - size[0] * k) / 2, (sz[1] - size[1] * k) / 2])
        whole = rp.picture(S, sz, px=2000); (OUT / "real").mkdir(parents=True, exist_ok=True); whole.save(OUT / "real" / f"{key}.jpg", quality=86)
        # tone against the picture Ian saw, on 3 mm cells of the A2 sheet, drawing area only
        box = (off[0], off[1], size[0] * k, size[1] * k); ppmm = 2000 / max(sz); crop = whole.crop(tuple(int(round(v * ppmm)) for v in (box[0], box[1], box[0] + box[2], box[1] + box[3])))
        shape = (max(4, int(box[3] / 3)), max(4, int(box[2] / 3))); old = Image.open(img); a, b = lum(old, shape), lum(crop, shape); diff = np.abs(a - b)
        # the 90 x 60 mm window where they differ most
        wh, ww = min(shape[0], 20), min(shape[1], 30); c = np.cumsum(np.cumsum(np.pad(diff, ((1, 0), (1, 0))), 0), 1); win = c[wh:, ww:] - c[:-wh, ww:] - c[wh:, :-ww] + c[:-wh, :-ww]
        i, j = np.unravel_index(win.argmax(), win.shape); bx = (box[0] + j * 3, box[1] + i * 3, ww * 3, wh * 3)
        right = rp.picture(S, sz, box=bx, ppmm=10); ow, oh = old.size
        left = old.crop((int(j * 3 / box[2] * ow), int(i * 3 / box[3] * oh), int((j + ww) * 3 / box[2] * ow), int((i + wh) * 3 / box[3] * oh))).resize(right.size, Image.LANCZOS)
        pair = Image.new("RGB", (right.width * 2 + 12, right.height), "#888"); pair.paste(left, (0, 0)); pair.paste(right, (right.width + 12, 0)); (OUT / "pair").mkdir(exist_ok=True); pair.save(OUT / "pair" / f"{key}.jpg", quality=86)
        light = [c for c in {s["c"] for s in S0} if rp.rgb(c).sum() > 2.85]
        return key, dict(size=size, scale=k, asked_at_design=asked0, vary=vary, vary_range=[round(min(vr), 2), round(max(vr), 2)] if vr else None,
            pens=[dict(c=e["c"], w=e["w"], asked=[e["asked"][0], e["asked"][-1]], metres=e["metres"], lifts=e["lifts"]) for e in info["pens"]],
            drawn_as=P.get("picture") if isinstance(P, dict) else None, paper_coloured_ink=light, tone_old=round(float(1 - a.mean()), 3), tone_real=round(float(1 - b.mean()), 3),
            tone_diff_mean=round(float(diff.mean()), 3), tone_diff_p95=round(float(np.percentile(diff, 95)), 3), tone_diff_window=round(float(win.max() / (wh * ww)), 3), window_mm=[round(float(v)) for v in bx], **rep)
    except Exception as e:
        import traceback; return key, dict(error=repr(e), trace=traceback.format_exc()[-400:])

if __name__ == "__main__":
    a = sys.argv[1:]; marks = (a[0] if a and not a[0].startswith("--") else "love,keep,good").split(","); only = a[a.index("--only") + 1] if "--only" in a else ""
    rows = [r for r in json.loads((HERE / "results/all-notes.json").read_text()) if (r["mark"] in marks or "ALL" in marks) and r.get("image") and (R / r["image"]).with_suffix(".json").exists() and only in r["key"]]
    f = OUT / "measure.json"; done = json.loads(f.read_text()) if f.exists() else {}; rows = [r for r in rows if r["key"] not in done or "error" in done[r["key"]]]
    print(len(rows), "to do", flush=True)
    from multiprocessing import get_context
    with get_context("spawn").Pool(4) as pool:
        for n, (k, v) in enumerate(pool.imap_unordered(one, rows)):
            done[k] = v; print(n, k, v.get("error", v.get("hours")), flush=True)
            if n % 10 == 9: f.write_text(json.dumps(done, indent=0))
    f.write_text(json.dumps(done, indent=0))
