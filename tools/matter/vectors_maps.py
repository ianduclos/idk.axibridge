"""The pictures of the evidence: vectors_maps.py [1 2 3 4 5]"""
import sys, math
from vectors_ask import *
from vectors import felt
from vectors_marks import FINALS
from scipy.optimize import linear_sum_assignment
from PIL import Image, ImageDraw, ImageFont
P, INK, RED, YEL, GRN, G2, G6 = "#FFFCF0", "#100F0F", "#AF3029", "#AD8301", "#66800B", "#CECDC3", "#6F6E69"
COL = {3: GRN, 2: YEL, 1: RED, 0: RED}; OUT = ROOT / "vectors/final"; OUT.mkdir(parents=True, exist_ok=True); N = list(NAMES)
def font(s): return ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", s)
def pic(k): t, n = k.split("/"); return ROOT / t / "all" / f"{n}.jpg"
def thumb(im, d, k, x, y, c):
    t = Image.open(pic(k)); t.draft("RGB", (c * 2, c * 2)); t = t.convert("RGB"); t.thumbnail((c, c), Image.LANCZOS); m = MARK.get(k)
    if m is None: t = Image.blend(t, Image.new("RGB", t.size, P), .5)
    x += (c - t.width) // 2; y += (c - t.height) // 2; im.paste(t, (x, y)); r = max(4, c // 26)
    if m is None: d.rectangle((x, y, x + t.width, y + t.height), outline=G2); return
    d.rectangle((x - r, y - r, x + t.width + r, y + t.height + r), outline=COL[m], width=r); q = c // 11; a, b = x + q, y + q
    if m == 3: d.ellipse((a - q, b - q, a + q, b + q), fill=GRN)
    elif m == 2: d.ellipse((a - q, b - q, a + q, b + q), outline=YEL, width=r)
    else: d.line((a - q, b - q, a + q, b + q), fill=RED, width=r); d.line((a - q, b + q, a + q, b - q), fill=RED, width=r)
def legend(im, d, y, note):
    x = 120
    for s, c, w in (("●  kept or loved", GRN, 0), ("○  warm words", YEL, 0), ("×  cool words or dropped", RED, 0), ("pale: no note", G6, 0)):
        if s[0] == "●": d.ellipse((x, y + 12, x + 44, y + 56), fill=c)
        elif s[0] == "○": d.ellipse((x, y + 12, x + 44, y + 56), outline=c, width=8)
        elif s[0] == "×": d.line((x, y + 12, x + 44, y + 56), fill=c, width=8); d.line((x, y + 56, x + 44, y + 12), fill=c, width=8)
        s = s.lstrip("●○× "); d.text((x + 64, y), s, fill=c, font=font(60)); x += 64 + d.textlength(s, font(60)) + 110
    d.text((x + 40, y), note, fill=G6, font=font(60))
ALL = [k for k in D if k not in TWINS]
def field(n, xs, ys, title, xl, yl, gx=30, gy=21, c=226, gap=22):
    X = np.array([[D[k][xs], D[k][ys]] for k in ALL]); R = (np.argsort(np.argsort(X + 1e-9 * np.arange(len(X))[:, None], 0), 0) + .5) / len(X); R[:, 1] = 1 - R[:, 1]
    cell = np.array([((i + .5) / gx, (j + .5) / gy) for j in range(gy) for i in range(gx)]); cost = ((R[:, None] - cell[None]) ** 2 * [1, .7]).sum(-1)
    _, pos = linear_sum_assignment(cost); s = c + gap; L, T_ = 200, 330; im = Image.new("RGB", (L + gx * s + 120, T_ + gy * s + 330), P); d = ImageDraw.Draw(im)
    for i, p in sorted(zip(range(len(ALL)), pos), key=lambda v: ALL[v[0]] in MARK): thumb(im, d, ALL[i], L + p % gx * s, T_ + p // gx * s, c)
    d.text((120, 60), title, fill=INK, font=font(120)); y = T_ + gy * s + 40
    d.text((L, y), "←  " + xl[0], fill=INK, font=font(76)); d.text((im.width - 120 - d.textlength(xl[1] + "  →", font(76)), y), xl[1] + "  →", fill=INK, font=font(76))
    v = Image.new("RGB", (gy * s, 100), P); e = ImageDraw.Draw(v); e.text((0, 0), "←  " + yl[0], fill=INK, font=font(76)); e.text((v.width - e.textlength(yl[1] + "  →", font(76)), 0), yl[1] + "  →", fill=INK, font=font(76))
    im.paste(v.rotate(90, expand=True), (70, T_)); legend(im, d, y + 140, "Placed by rank, nudged so nothing overlaps."); im.save(OUT / f"vectors-{n}.jpg", quality=86); print(n, im.size)
def strips(n=3, c=250):
    ts = ["tool", "rope", "almost", "edge", "errand", "fold", "wild"]; W = 42; im = Image.new("RGB", (560 + W * c, 330 + 7 * (2 * c + 60) + 200), P); d = ImageDraw.Draw(im)
    d.text((120, 60), "Inside each thread, from the line that keeps its habits to the line that surprises itself", fill=INK, font=font(120))
    for r, t in enumerate(ts):
        ks = sorted([k for k in ALL if k.startswith(t + "/")], key=lambda k: D[k]["surprise_1"]); y = 330 + r * (2 * c + 60); d.text((120, y + c - 60), t, fill=INK, font=font(110))
        for i, k in enumerate(ks):       # read left to right, two rows staggered
            u = i / (len(ks) - 1) * (W - 1) if len(ks) > W else i; thumb(im, d, k, int(540 + (i // 2) / max(1, (len(ks) - 1) // 2) * (W - 1.1) * c), y + (i % 2) * (c + 14), c - 40)
    legend(im, d, im.height - 130, "Each column is a pair of neighbours in the order."); im.save(OUT / f"vectors-{n}.jpg", quality=86); print(n, im.size)
def heat(n=5, c=900):
    ks = ["tool/p4-page", "tool/s3-inherit_b", "rope/final-run-past-25", "rope/run-past-27", "tool/p1-wheel_boxes", "errand/p02-push-b2",
          "tool/r1-seed12", "fold/55-rows-from-memory-2", "rope/final-e-mill", "wild/r109-run", "wild/e47-doors", "wild/h74-form"]
    im = Image.new("RGB", (6 * (c + 50) + 150, 2 * (c + 130) + 520), P); d = ImageDraw.Draw(im); d.text((100, 60), "Where a line surprises itself (red) and where it does what it has just been doing (pale)", fill=INK, font=font(120))
    A, B = np.array([206, 205, 195.]), np.array([175, 48, 41.]); 
    for i, k in enumerate(ks):
        t, nn = k.split("/"); g = json.loads((ROOT / t / "all" / f"{nn}.json").read_text()); ox, oy = 100 + i % 6 * (c + 50), 320 + i // 6 * (c + 130); s = c / max(g["size"]); w0 = 5
        sub = Image.new("RGB", (int(g["size"][0] * s), int(g["size"][1] * s)), "#FFFFFF" if 0 else P); e = ImageDraw.Draw(sub); seg = []
        for q, w, b in felt(g["strokes"], g["size"], k=1, smooth=13):
            for a in range(len(q) - 1): seg.append((b[a], q[a], q[a + 1]))
        for b, p, r in sorted(seg, key=lambda v: v[0]):
            v = min(1, max(0, (b - .3) / 2.2)); e.line((*(p * s), *(r * s)), fill=tuple(int(u) for u in A + (B - A) * v), width=w0)
        d.rectangle((ox - 2, oy - 2, ox + sub.width + 2, oy + sub.height + 2), outline=G2, width=3); im.paste(sub, (ox, oy))
        d.text((ox, oy + c + 14), ("kept   " if MARK.get(k) == 3 else "thread disliked   " if t == "fold" else "cool or dropped   ") + nn, fill=COL.get(MARK.get(k), G6), font=font(48))
    d.text((100, im.height - 110), "Drawn at one line width. The measure looks about a millimetre at a time.", fill=G6, font=font(60)); im.save(OUT / f"vectors-{n}.jpg", quality=88); print(n, im.size)
if __name__ == "__main__":
    w = sys.argv[1:] or list("12345")
    if "1" in w: field(1, "surprise_1", "heaviest", "A quiet pen, and a line that keeps surprising itself", ("the line keeps its habits", "the line surprises itself"), ("fine pens only", "a heavy pen somewhere"))
    if "2" in w: field(2, "echo", "echo_drift", "What comes back, and how much it has changed", ("few passages return", "every passage has a near copy"), ("returns as it was", "returns altered"))
    if "3" in w: strips(3)
    if "4" in w: field(4, "kinds", "change_inside", "The theory that failed: does the variety live inside the line, or between lines?", ("one kind of line", "many kinds of line"), ("each line stays one thing", "lines change as they go"))
    if "5" in w: heat(5)
