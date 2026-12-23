"""Round 18, free: bodies. One film of paint is meant for the whole sheet, scrape included; the shapes are where it still is. Every shape has its own order of inks and its own kind of mark."""
from r18_free_plain2 import *
from r17_cover_t3 import Mat, Wall, edge, mix, sig, streaks, lay, H, gaussian_filter, map_coordinates
import pickle, time
def temper(M, spots, base=1.):
    "Contour temper near a spot: x, y, value (1 cut, 0 furry, -1 lost), radius."
    if not spots: return np.full(M.x.shape, base)
    d = np.stack([np.hypot(M.x - s[0], M.y - s[1]) / s[3] for s in spots]); v = A([s[2] for s in spots])[d.argmin(0)]; return np.where(d.min(0) < 1, v, base)
def fields(M, sd): return dict(low=M.fract(115, 3 + sd, 3), mid=M.fract(28, 13 + sd, 4), fine=M.fract(4, 23 + sd, 3), wide=M.fract(170, 33 + sd, 2), rub=M.fract(9, 43 + sd, 4))
def scrape(M, pts, wl, wr, sd, amount=.62):
    "A blade's way over the whole sheet: soft on its left side, cut on its right."
    u, v, a = M.path(pts); g = streaks(u, v, 91 + sd, 120, 1.2); return sig((v + wl + 7 * g) / 6) * sig((wr - v) / .8) * np.clip(amount + .34 * g + .010 * v, 0, 1.5), np.exp(-((v - wr - 1.5) / 1.5) ** 2), a
def clean(S, gs, size):
    "Nothing hangs out of a shape, and nothing leaves the paper."
    g = unary_union(gs).buffer(.6) & shapely.box(10, 10, size[0] - 10, size[1] - 10); shapely.prepare(g); out = []
    l = A([LineString(s["p"]) for s in S]); ok = shapely.contains(g, l)
    for s, q, k in zip(S, l, ok):
        if k: out.append(s); continue
        for f in shapely.get_parts(q & g):
            if f.geom_type == "LineString" and f.length > 1: out.append({**s, "p": shapely.get_coordinates(f)})
    return out
def see(name, S, size, boxes, rep=True):
    from PIL import Image
    f = R.look(name, S, T, size); a = Image.open(f); a.thumbnail((1500, 1250), Image.LANCZOS); C = []
    for b in boxes: C.append(R.paint([s for s in S if (s["p"].max(0) > [b[0] - 4, b[1] - 4]).all() and (s["p"].min(0) < [b[0] + b[2] + 4, b[1] + b[3] + 4]).all()], size, 12, b))
    Z = Image.new("RGB", (a.width + 10 + max(c.width for c in C), max(a.height, sum(c.height + 8 for c in C))), "#888"); Z.paste(a, (0, 0)); y = 0
    for c in C: Z.paste(c, (a.width + 10, y)); y += c.height + 8
    Z.save(SC + name + ".jpg", quality=88); return SC + name + ".jpg"
