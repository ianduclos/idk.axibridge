from r17_free_taut import *
def one(seed, deg, W, at, flip=False):
    "A contour by number, turned, scaled to a longest side W, its middle at `at`."
    p = good(np.random.default_rng(seed)).copy()
    if flip: p[:, 0] *= -1
    a = np.radians(deg); p = p @ A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); lo, hi = p.min(0), p.max(0); return (p - (lo + hi) / 2) * W / (hi - lo).max() + A(at)
def area(p): return shapely.make_valid(shapely.Polygon(p)).buffer(0)
PAIRS = [[(1079, 0, 510, (300, 215)), (529, 60, 330, (400, 150))], [(813, 0, 500, (300, 190)), (765, 0, 300, (240, 290))], [(1079, 180, 500, (300, 210)), (813, 100, 330, (230, 230))],
         [(583, -20, 520, (310, 190)), (1079, 100, 300, (300, 250))], [(765, 10, 520, (310, 200)), (101, 0, 300, (240, 160))], [(813, 180, 520, (300, 230)), (529, 0, 330, (300, 170))],
         [(717, 0, 500, (300, 250)), (813, 60, 350, (330, 170))], [(529, 0, 500, (300, 210)), (1079, -60, 330, (380, 210))], [(1241, 0, 520, (300, 210)), (583, 120, 330, (330, 190))]]
if __name__ == "__main__":
    from PIL import Image, ImageDraw
    Z = Image.new("RGB", (1860, 1320), "#FFFCF0"); dr = ImageDraw.Draw(Z, "RGBA")
    for n, pr in enumerate(PAIRS):
        o = A([n % 3 * 620 + 10, n // 3 * 440 + 10]); dr.rectangle([*o, *(o + [594, 420])], outline="#bbb")
        for q, c in zip(pr, ("#1F4E5F", "#8A2230")):
            p = one(*q)
            for g in shapely.get_parts(area(p)):
                if g.geom_type == "Polygon": dr.polygon([tuple(v) for v in shapely.get_coordinates(g.exterior) + o], fill=c + "55")
            dr.line([tuple(v) for v in p + o], fill=c, width=3)
    Z.save(SC + "grip.png")
