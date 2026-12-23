"""Round 14, part E: which refused sheets change most when a real pen draws them. Measures every sheet marked no or meh that has strokes.
    r14_second.py measure        -> .local/matter/out/r14-second/work/change.json, and the honest picture of each at 1200 px
    r14_second.py sheet KEY...   -> work/pairs.jpg, old picture above, real pens below
    r14_second.py pairs          -> all/, the twenty of PICK as they go on the page"""
import json, sys
from pathlib import Path
from multiprocessing import get_context
import numpy as np
from PIL import Image, ImageFilter
sys.path.insert(0, str(Path(__file__).resolve().parent))
import real_pen as RP
ROOT = Path(__file__).resolve().parents[2]; W = ROOT / ".local/matter/out/r14-second/work"
def inside(f, S, size, asked):
    "The old picture put where the sheet sits on A2."
    w, h = asked; k = min((size[0] - 30) / w, (size[1] - 30) / h); im = Image.new("RGB", (int(size[0] * 2), int(size[1] * 2)), "#FFFCF0")
    im.paste(Image.open(f).convert("RGB").resize((round(w * k * 2), round(h * k * 2)), Image.BOX), (round(size[0] - w * k), round(size[1] - h * k))); return im
def one(r):
    f = ROOT / r["image"]; o = W / "real" / (r["key"] + ".jpg")
    try:
        S, asked = RP.load(f.with_suffix(".json")); S, size, info = RP.to_a2(S, asked); im = RP.picture(S, size, ppmm=2); im.save(o, quality=88)
        a, b = (np.asarray(x.resize(im.size).filter(ImageFilter.GaussianBlur(3)), float) / 255 for x in (inside(f, S, size, asked), im)); d = np.abs(a - b).mean(2)
        return dict(key=r["key"], round=r["round"], mark=r["mark"], text=r["text"], image=r["image"], change=round(float(d.mean()), 4), p95=round(float(np.percentile(d, 95)), 3), pens=[(p["c"], p["w"]) for p in info["pens"]], scale=info["scale"], **RP.report(S, size, ppmm=3))
    except Exception as e: return dict(key=r["key"], error=repr(e)[:200])
def measure():
    (W / "real").mkdir(parents=True, exist_ok=True); R = [r for r in json.loads((ROOT / "tools/matter/results/all-notes.json").read_text()) if r["mark"] in ("no", "meh") and r.get("image")]
    with get_context("spawn").Pool(3) as P: q = P.map(one, R, chunksize=1)
    (W / "change.json").write_text(json.dumps(q, indent=0)); print(len(q), "errors", [x for x in q if "error" in x])
    for x in sorted((x for x in q if "error" not in x), key=lambda x: -x["change"])[:60]: print(x["change"], x["p95"], x["key"], x["mark"], x["n_pens"], x["hours"], "|", x["text"][:80].replace("\n", " "))
def sheet(keys, name="pairs"):
    q = {x["key"]: x for x in json.loads((W / "change.json").read_text())}; w = 560; ims = []
    for k in keys:
        b = Image.open(W / "real" / (k + ".jpg")); x = q[k]; S, asked = RP.load((ROOT / x["image"]).with_suffix(".json")); a = inside(ROOT / x["image"], S, tuple(v / 2 for v in b.size), asked)
        p = Image.new("RGB", (w, w * 2 + 8), "white"); [p.paste(z.resize((round(z.width * w / max(z.size)), round(z.height * w / max(z.size)))), (0, y)) for z, y in ((a, 0), (b, w + 8))]; ims.append(p)
    o = Image.new("RGB", (len(ims) * (w + 10), w * 2 + 8), "white"); [o.paste(p, (i * (w + 10), 0)) for i, p in enumerate(ims)]; o.save(W / f"{name}.jpg", quality=88)
PICK = """under__seed-001 between-g__g01-regimes-in-one-rope between-g__g05-off-script under2__seed-004 under2__seed-005 between-e__e01-only-the-weight between-e__e03-ridges-lit between-e__e11-lines-that-change-partner
r13-photo__n22-two-dances-queue-for-a-photograph r13-marden__n07-the-same-attention r13-marden__n08-the-same-attention-to-water r13-marden__n13-nothing-stands-out-for-paper r13-marden__n10-the-open-place-for-paper
r11-shape__q14-loose-in-the-socket r11-pen__q07-one-thread-torn between-f__f02-muddy-rooms-bent between-d__d06-a-print-underneath r13-machine__e04-carried-off r13-photo__n17-same-river-twice r12__c01-roads-in-the-dark""".split()
def pair(key):
    "The page's picture: whole sheets above, the spot that changes most below; the picture Ian judged on the left, real pens on the right."
    from PIL import ImageDraw, ImageFont
    r = next(x for x in json.loads((W / "change.json").read_text()) if x["key"] == key); f = ROOT / r["image"]; S, asked = RP.load(f.with_suffix(".json")); T, size, info = RP.to_a2(S, asked)
    import r14_lib; old = inside(f, S, size, asked); T = [dict(s, p=np.asarray(s["p"], float)) for s in T]; new = r14_lib.paint(T, size, 6); k = min((size[0] - 30) / asked[0], (size[1] - 30) / asked[1]); src = Image.open(f).convert("RGB"); m = src.width / (asked[0] * k); ox, oy = (size[0] - asked[0] * k) / 2, (size[1] - asked[1] * k) / 2
    a, b = (np.asarray(x.resize((int(size[0]), int(size[1])), Image.BOX), float) for x in (old, new)); d = np.abs(a - b).mean(2); bw, bh = 96, 64
    from scipy.ndimage import uniform_filter; u = uniform_filter(d, (bh, bw), mode="constant"); lo = (int(oy) + bh // 2 + 2, int(ox) + bw // 2 + 2); v = u[lo[0]:-lo[0], lo[1]:-lo[1]]; cy, cx = np.unravel_index(v.argmax(), v.shape); x0, y0 = cx + lo[1] - bw / 2, cy + lo[0] - bh / 2
    c1 = src.crop(tuple(round(z) for z in ((x0 - ox) * m, (y0 - oy) * m, (x0 - ox + bw) * m, (y0 - oy + bh) * m))); c2 = RP.picture(T, size, box=(x0, y0, bw, bh), ppmm=20)
    big = src.resize((round(asked[0] * k * 6), round(asked[1] * k * 6)), Image.LANCZOS); whole = Image.new("RGB", new.size, "#FFFCF0"); whole.paste(big, (round(ox * 6), round(oy * 6)))
    w = 1780; cw = w if size[0] > size[1] else 1260; F = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 46); g = 40; hh = round(whole.height * cw / whole.width); ch = round(w * bh / bw)
    o = Image.new("RGB", (2 * w + g, 76 + hh + g + ch), "white"); dr = ImageDraw.Draw(o)
    for i, (t, p, c) in enumerate((("the picture you judged", whole, c1), ("real pens, A2", new, c2))):
        x = i * (w + g); dr.text((x + 4, 10), t, fill="#100F0F", font=F); o.paste(p.resize((cw, hh), Image.LANCZOS), (x + (w - cw) // 2, 76)); o.paste(c.resize((w, ch), Image.LANCZOS), (x, 76 + hh + g))
    q = ROOT / ".local/matter/out/r14-second/all"; q.mkdir(exist_ok=True); o.save(q / (key.replace("__", "--") + ".jpg"), quality=90); return key
def pairs():
    with get_context("spawn").Pool(3) as P: [print(k, flush=True) for k in P.imap_unordered(pair, PICK)]
if __name__ == "__main__": dict(measure=measure, pairs=pairs).get(sys.argv[1], lambda: sheet(sys.argv[2:]))()
