"""Round 18, the lead: layouts of articulated shapes. New lines from the Gesture kit's drift voice (other hands, other seeds than the drawings
Ian showed; those are never used), each closed by its own crossings into one shape; limbs are stretches of a line that swell and pinch at the joints.
python r18_lead.py plate N0   -> twelve layouts, flat, numbered"""
import functools, sys, warnings
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "gesture")]
from r17_lib import *
import r18_lib as L
W, H = 594, 420
@functools.lru_cache(256)
def raw(seed, hands, joins, length):
    from gesture import kit
    s = kit.run(dict(kit=1, frame=[267., 180.], seed=seed, margin=None, arranger=dict(id="single"), parts=[dict(voice=dict(id="drift", hands=list(hands), blend="mixture", plateau=.12, length=length, joins=joins), modulators=[])])); return np.asarray(s.marks[0].points, float)
def lay(p, box, turn=0., flip=False):
    c, s = np.cos(turn), np.sin(turn); q = (p * [-1 if flip else 1, 1]) @ A([[c, s], [-s, c]]); lo, hi = q.min(0), q.max(0); k = max(box[2] / (hi[0] - lo[0]), box[3] / (hi[1] - lo[1])) if box[4:] else min(box[2] / (hi[0] - lo[0]), box[3] / (hi[1] - lo[1])); return res((q - (lo + hi) / 2) * k + [box[0] + box[2] / 2, box[1] + box[3] / 2], .6)
def inside_of(p):
    "The one shape a line makes: in and out change at every crossing. Crumbs go, hair-thin bridges stay."
    f = [g for g in shapely.get_parts(shapely.polygonize([unary_union(shapely.LineString(np.vstack([p, p[:1]])))])) if g.area > 1]
    q = np.vstack([p, p[:1]])[::2]; q = np.vstack([q, q[:1]]); c = A([g.representative_point().coords[0] for g in f]); v = q[None] - c[:, None]; a = np.unwrap(np.arctan2(v[..., 1], v[..., 0]), axis=1); n = np.round((a[:, -1] - a[:, 0]) / 2 / np.pi).astype(int)
    return unary_union([g for g, k in zip(f, n) if k % 2]).buffer(.25)
def limb(p, a, b, fat, seed):
    "A stretch of a line as a limb: fat between joints, pinched at them, one end a club, the other a point or a cut."
    r = np.random.default_rng(seed); q = silk(p[int(a * len(p)):int(b * len(p))], 1.2, .6); s = along(q); t = np.unwrap(np.arctan2(*np.gradient(q, axis=0).T[::-1])); k = gaussian_filter1d(np.abs(np.gradient(t)), 6); j = [0] + [i for i in range(20, len(k) - 20) if k[i] == k[max(0, i - 45):i + 45].max() and k[i] > .035] + [len(q) - 1]
    w = np.zeros(len(q)); 
    for i, (x, y) in enumerate(zip(j[:-1], j[1:])): u = np.linspace(0, 1, y - x + 1); m = min(fat, .34 * (s[y] - s[x]) + 1.5) * r.uniform(.45, 1.); sk = r.uniform(.6, 1.7); w[x:y + 1] = np.maximum(w[x:y + 1], m * np.sin(np.pi * u ** sk) ** .75)
    w = np.maximum(w, fat * r.choice([.07, .14])); e = np.exp(-((s - s[-1]) / (fat * 1.1)) ** 2); w = np.maximum(w, fat * r.uniform(.7, 1.1) * e); w *= ease(s / (fat * 1.5)) * .97 + .03; return body(q, gaussian_filter1d(w, 3)).buffer(1.2).buffer(-1.2)
HANDS = [("matisse", "marden", "hokusai"), ("marden", "shikasta", "mime_mantis"), ("hokusai", "matisse", "dance_thrusting"), ("ingres", "marden", "lichtenberg"), ("matisse", "aaron", "marden"), ("dance_thrusting", "matisse", "shikasta")]
def layout(n):
    r = np.random.default_rng(1000 + n); P = shapely.box(11, 11, W - 11, H - 11); L1 = lay(raw(8100 + n, HANDS[n % 6], ("smooth", "chain")[n % 2], 5.), (r.uniform(-90, 0), r.uniform(-90, -20), W * r.uniform(1., 1.25), H * r.uniform(1.1, 1.4)), r.uniform(-1.6, 1.6), r.random() < .5)
    L2 = lay(raw(8300 + n, HANDS[(n + 2) % 6], ("chain", "smooth")[n % 2], 4.), (r.uniform(40, 260), r.uniform(-30, 110), r.uniform(260, 420), r.uniform(260, 400)), r.uniform(-1.6, 1.6), r.random() < .5)
    a, b = inside_of(L1).intersection(P), inside_of(L2).intersection(P); c = float(r.uniform(.05, .6)); k = [limb(L1 if r.random() < .5 else L2, c, c + r.uniform(.16, .3), r.uniform(15, 27), n).intersection(P)]
    if r.random() < .6: c = float(r.uniform(.0, .7)); k.append(limb(L2, c, c + r.uniform(.08, .16), r.uniform(9, 15), n + 50).intersection(P))
    return a, b, unary_union(k), L1
if __name__ == "__main__":
    warnings.filterwarnings("ignore"); from PIL import Image, ImageDraw, ImageChops, ImageFont
    n0 = int(sys.argv[2]); m = int(sys.argv[3]) if len(sys.argv) > 3 else 12; k = 1.05; w, h = int(W * k), int(H * k); Z = Image.new("RGB", (3 * (w + 16), (m + 2) // 3 * (h + 16)), "#878580"); F = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 26)
    for i in range(m):
        im = Image.new("RGB", (w, h), "#FFFCF0")
        try: a, b, c, l = layout(n0 + i)
        except Exception as e: print(n0 + i, type(e).__name__, e); continue
        for g, col in ((a, "#C9A79C"), (b, "#9FB3A8"), (c, "#100F0F")):
            q = Image.new("RGB", (w, h), "white"); d = ImageDraw.Draw(q)
            for x in shapely.get_parts(g):
                if x.geom_type != "Polygon": continue
                d.polygon([(u * k, v * k) for u, v in x.exterior.coords], fill=col)
                for y in x.interiors: d.polygon([(u * k, v * k) for u, v in y.coords], fill="white")
            im = ImageChops.multiply(im, q)
        ImageDraw.Draw(im).text((6, 2), str(n0 + i), fill="#AF3029", font=F); Z.paste(im, (i % 3 * (w + 16) + 8, i // 3 * (h + 16) + 8))
    o = L.OUT / "r18-lead" / f"plate-{n0}.png"; o.parent.mkdir(parents=True, exist_ok=True); Z.save(o); print(o)
