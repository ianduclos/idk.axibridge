"""Closed contours made of pulled pieces: arcs that tighten on their way, straight runs, sudden corners, and one small place where everything happens. Lengths are solved so that it closes."""
from r17_free_grow import *
from scipy.optimize import lsq_linear
def piece(turn, p, n=90):
    "Unit-length curve that turns by `turn`, its curvature growing (p>0) or dying (p<0) along it."
    s = np.linspace(0, 1, n); th = turn * (s ** (1 + abs(p)) if p >= 0 else 1 - (1 - s) ** (1 + abs(p))); d = np.c_[np.cos((th[1:] + th[:-1]) / 2), np.sin((th[1:] + th[:-1]) / 2)] / (n - 1); return np.vstack([[0, 0], np.cumsum(d, 0)])
def taut(rng, W=520, H=360):
    seg = []; corner = []; add = lambda L_, t, p, c: (seg.append((L_, t, p)), corner.append(c)); r = rng
    big = r.uniform(1.9, 3.3); add(r.uniform(330, 520), big, r.choice([-1, 1]) * r.uniform(.8, 3), r.choice([0, 0, r.uniform(-1.9, -.6), r.uniform(.8, 2.2)]))
    for _ in range(r.integers(3, 6)):
        k = r.random()
        if k < .3: add(r.uniform(90, 260), 0, 0, r.uniform(.7, 2.4) * r.choice([1, 1, -1]))
        elif k < .75: add(r.uniform(60, 220), r.uniform(.3, 1.6) * r.choice([1, -1, -1]), r.uniform(-3, 3), r.uniform(.5, 2.3) * r.choice([1, 1, -1]))
        else: add(r.uniform(12, 45), r.uniform(1.8, 4.6) * r.choice([1, -1]), r.uniform(0, 3), r.choice([0, 1.5, -1.5]))
    j = r.integers(1, len(seg)); m = r.integers(5, 11); ns = [(r.uniform(2.5, 17), r.choice([0, 0, r.uniform(-1.2, 1.2), r.uniform(3, 6.5) * r.choice([1, -1])]), r.uniform(-2, 2)) for _ in range(m)]; nc = list(r.uniform(.4, 2.5, m) * np.resize([1, -1], m) * r.choice([1, 1, 1, .4], m)); seg[j:j] = ns; corner[j:j] = nc
    small = np.arange(j, j + m); T_ = sum(s[1] for s in seg) + sum(corner); w = np.array([0 if i in small or abs(c) < .1 else 1. for i, c in enumerate(corner)])
    if w.sum() == 0: return None
    corner = np.array(corner, float) + w / w.sum() * (2 * np.pi - T_)
    if np.abs(corner).max() > 2.85: return None
    q = [piece(t, p) for _, t, p in seg]; h = 0.; R_ = []
    for a, (_, t, _), c in zip(q, seg, corner): R_.append(a @ A([[np.cos(h), np.sin(h)], [-np.sin(h), np.cos(h)]])); h += t + c
    l0 = np.array([s[0] for s in seg]); V = np.array([a[-1] for a in R_]).T; s_ = np.sqrt(l0); o = lsq_linear(np.vstack([V * 1e3, np.diag(1 / l0)]), np.r_[0, 0, np.ones(len(l0))], bounds=(l0 * .35, l0 * 2.4)); l = o.x
    if np.hypot(*(V @ l)) > 1: return None
    at = np.zeros(2); out = []
    for a, k in zip(R_, l): out.append(a[:-1] * k + at); at = at + a[-1] * k
    p = np.vstack(out + [out[0][:1]]); an = r.uniform(0, 2 * np.pi); p = p @ A([[np.cos(an), np.sin(an)], [-np.sin(an), np.cos(an)]]); lo, hi = p.min(0), p.max(0); f = min(W / (hi[0] - lo[0]), H / (hi[1] - lo[1])); return (p - lo) * f, (hi - lo) * f
def good(rng):
    x = taut(rng)
    if x is None: return None
    p, box = x; g = shapely.Polygon(p); L_ = shapely.LineString(p); v = shapely.make_valid(g); a = v.area; c = a / shapely.convex_hull(g).area
    if box.min() < 230 or not .3 < c < .8 or a < 36000: return None
    if not L_.is_simple: n = len(shapely.get_parts(shapely.node(L_))); 
    else: n = 1
    return p if n <= 7 else None
if __name__ == "__main__":
    from PIL import Image, ImageDraw
    Z = Image.new("RGB", (2500, 1960), "#FFFCF0"); dr = ImageDraw.Draw(Z); n = 0; seed = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    while n < 30:
        p = good(np.random.default_rng(seed)); seed += 1
        if p is None: continue
        ox, oy = n % 6 * 415 + 15, n // 6 * 390 + 40; dr.line([tuple(v) for v in p * .74 + [ox, oy]], fill="#1C1A17", width=3); dr.text((ox, oy - 25), str(seed - 1), fill="#A00"); n += 1
    print(seed); Z.save(SC + "taut.png")
