"""Round 18, the lead: one line decides a whole sheet. Its largest face is the big shape, the face across the line is its neighbour (they share
an edge exactly), a stretch of that edge swells into the black limb and leaves, and one knot stays small. Everything else is paper.
python r18_lead_b.py find A B   -> tries seeds A..B, keeps the calm ones, writes find-A.pkl;   python r18_lead_b.py show a,b,c name"""
from r18_lead import *
import pickle
HH = [("marden", "matisse"), ("matisse", "hokusai", "marden"), ("marden", "ingres"), ("dance_thrusting", "marden"), ("hokusai", "marden", "matisse"), ("matisse", "dance_fluidity")]
SH = shapely.box(11, 11, W - 11, H - 11); M = dict(join_style="mitre", mitre_limit=3.)
def calm(g, mm): g = g.buffer(-mm, **M).buffer(2 * mm, **M).buffer(-mm, **M); return unary_union([x for x in shapely.get_parts(g) if x.area > 250])
def one(seed):
    r = np.random.default_rng(seed); p = lay(raw(seed, HH[seed % 6], ("smooth", "smooth", "chain")[seed % 3], float(r.uniform(1.6, 3.))), (r.uniform(-120, 20), r.uniform(-110, 10), W * r.uniform(.95, 1.35), H * r.uniform(1.05, 1.5)), r.uniform(-3.1, 3.1), r.random() < .5)
    ln = shapely.LineString(p); F = sorted([f.intersection(SH) for f in shapely.get_parts(shapely.polygonize([unary_union([ln, shapely.LineString([p[-1], p[0]])])]))], key=lambda f: -f.area); S = SH.area
    if len(F) < 3 or not .13 < F[0].area / S < .42: return None
    A_ = F[0]; nb = [(f.intersection(A_).length, f) for f in F[1:] if f.area > .025 * S]; nb = [(l, f) for l, f in nb if l > 45]
    if not nb: return None
    B_ = max(nb, key=lambda t: t[1].area)[1]; rest = [f for f in F[1:] if f is not B_ and f.area > .02 * S]; C_ = rest[0] if rest and rest[0].area < .16 * S else None
    # the limb: longest stretch of the line on the shared edge, continued one way
    q = shapely.points(p); on = (shapely.distance(q, A_) < 1) & (shapely.distance(q, B_) < 1); k = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); i = np.argmax(k[1::2] - k[::2]); a, b = k[::2][i], k[1::2][i]; n = len(p); ext = int(r.uniform(150, 330) / .6); a, b = (max(0, a - 20), min(n, b + ext)) if (r.random() < .5 and b + ext * .6 < n) or a < ext * .6 else (max(0, a - ext), min(n, b + 20))
    L_ = limb(p, a / n, b / n, float(r.uniform(13, 24)), seed).intersection(SH); L_ = max(shapely.get_parts(L_), key=lambda g: g.area) if not L_.is_empty else L_
    small = [f for f in F if 12 < f.area < .006 * S]; Kn = None
    if small:
        c = A([f.centroid.coords[0] for f in small]); d = [(np.hypot(*(c - x).T) < 26).sum() for x in c]; x = c[int(np.argmax(d))]; Kn = unary_union([f for f, y in zip(small, c) if np.hypot(*(y - x)) < 26]).difference(L_.buffer(1.5)); Kn = Kn if Kn.area > 40 else None
    A_, B_ = calm(A_, 2.2), calm(B_, 2.2); tot = unary_union([g for g in (A_, B_, C_, L_) if g is not None]).area / S; ed = sum(len(shapely.get_parts(g)) for g in (A_, B_))
    if not .27 < tot < .72 or L_.area < 1500 or ed > 3: return None
    return dict(seed=seed, A=A_, B=B_, C=calm(C_, 2.2) if C_ is not None else None, L=L_, K=Kn, p=p)
def pic(o, k=1.05, label=None):
    from PIL import Image, ImageDraw, ImageChops, ImageFont
    w, h = int(W * k), int(H * k); im = Image.new("RGB", (w, h), "#FFFCF0")
    for g, col in ((o["A"], "#D3A596"), (o["B"], "#8FA99C"), (o["C"], "#E0C98A"), (o["K"], "#343331"), (o["L"], "#100F0F")):
        if g is None: continue
        d = ImageDraw.Draw(im)
        for x in shapely.get_parts(g):
            if x.geom_type != "Polygon": continue
            l = Image.new("L", (w, h), 0); e = ImageDraw.Draw(l); e.polygon([(u * k, v * k) for u, v in x.exterior.coords], fill=255)
            for y in x.interiors: e.polygon([(u * k, v * k) for u, v in y.coords], fill=0)
            im.paste(Image.new("RGB", (w, h), col), (0, 0), l)
    ImageDraw.Draw(im).text((6, 2), str(label or o["seed"]), fill="#AF3029", font=ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 26)); return im
def grid(O, name, cols=3, k=1.05, labels=None):
    from PIL import Image
    w, h = int(W * k), int(H * k); Z = Image.new("RGB", (cols * (w + 14), (len(O) + cols - 1) // cols * (h + 14)), "#878580")
    for i, o in enumerate(O): Z.paste(pic(o, k, labels and labels[i]), (i % cols * (w + 14) + 7, i // cols * (h + 14) + 7))
    f = L.OUT / "r18-lead" / f"{name}.png"; Z.save(f); print(f, len(O))
if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    if sys.argv[1] == "find":
        import time; a, b = int(sys.argv[2]), int(sys.argv[3]); O = []; t = time.time()
        for s in range(a, b):
            if time.time() - t > 70: break
            try: o = one(s)
            except Exception as e: o = None
            if o: O.append(o)
        print(s - a, "tried", len(O), "kept"); pickle.dump(O, open(L.OUT / "r18-lead" / f"find-{a}.pkl", "wb")); grid(O[:20], f"find-{a}", 5, .62)
    else:
        O = {o["seed"]: o for f in (L.OUT / "r18-lead").glob("find-*.pkl") for o in pickle.load(open(f, "rb"))}; grid([O[int(s)] for s in sys.argv[2].split(",")], sys.argv[3], labels=[chr(65 + i) for i in range(20)])
