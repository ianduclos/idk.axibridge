"""Divisions with more bezier curves, after d05b (a lobe cut straight). Lines still stop at each other, but a line is a chain of cubics with uneven handles:
slack for a long way, then a tight turn; a neck that hooks before a lobe opens; a pass that nearly touches another line and leaves again. One hard straight cut stays in each.
    r23_curves_div.py plate <first seed>     48 flat divisions to choose from
grow(seed) -> size, areas, stage per area (0 bare, 1 plain, 2 second bath, 3 never waxed), as r21/r22 want them."""
import sys
from r22_skin_div import *
T23 = "r23-curves"
def cub(a, h0, h1, b, n=90): t = np.linspace(0, 1, n)[:, None]; a, h0, h1, b = (A(q, float) for q in (a, h0, h1, b)); return (1 - t) ** 3 * a + 3 * t * (1 - t) ** 2 * h0 + 3 * t ** 2 * (1 - t) * h1 + t ** 3 * b
def chain(P):
    "P: (x, y, direction in degrees, handle in, handle out). Smooth through every point; the handles say how slack or tight."
    o = [];
    for p, q in zip(P, P[1:]):
        d0, d1 = np.radians(p[2]), np.radians(q[2]); o.append(cub(p[:2], (p[0] + p[4] * np.cos(d0), p[1] + p[4] * np.sin(d0)), (q[0] - q[3] * np.cos(d1), q[1] - q[3] * np.sin(d1)), q[:2])[(1 if o else 0):])
    return shapely.LineString(np.vstack(o))
def until(L, others, skip=2.):
    "From its start (which may lie on a line) until it meets another."
    if not others: return L
    U = unary_union(others); q = L.intersection(U); d = [L.project(shapely.Point(c)) for g in shapely.get_parts(q) for c in g.coords] if not q.is_empty else []; d = [v for v in d if v > skip]
    return shapely.ops.substring(L, 0, min(d) + .4) if d else L
def far(size, p, an, R=1500): u = A([np.cos(an), np.sin(an)]); return shapely.LineString([A(p) - u * R, A(p) + u * R]).intersection(shapely.box(-40, -40, size[0] + 40, size[1] + 40))
def lobe(r, base, s, side, size):
    "Leaves the line at s, hooks, opens wide on one side, turns tight and comes home slack further along."
    m = min(size); w = r.uniform(.35, .95) * m; a = base.interpolate(s); b = base.interpolate(min(base.length, s + w)); a, b = A(a.coords[0]), A(b.coords[0]); u = (b - a) / max(1e-6, np.hypot(*(b - a))); an = np.degrees(np.arctan2(u[1], u[0])); v = A([-u[1], u[0]]) * side; out = r.uniform(.35, .85) * m; top = a + u * w * r.uniform(-.1, .75) + v * out; k = side
    neck = r.random() < .55; P = [(*a, an + k * r.uniform(60, 120), 0, r.uniform(.12, .5) * out)]
    if neck: n = a + u * r.uniform(-.10, .10) * w + v * out * r.uniform(.10, .22); P = [(*a, an + k * r.uniform(20, 70), 0, .10 * out), (*n, an + k * r.uniform(100, 165), r.uniform(.05, .12) * out, r.uniform(.3, .6) * out)]
    P.append((*top, an + r.uniform(-35, 35), r.uniform(.15, .55) * w, r.uniform(.15, .75) * w)); P.append((*b, an - k * r.uniform(60, 165), r.uniform(.15, .95) * out, 0))
    return chain(P)
def sweep(r, size):
    "In from the paper's edge, slack, one tight turn somewhere, out again or against a line."
    W, H = size; e = r.integers(4); p = [(-30, r.uniform(0, H)), (W + 30, r.uniform(0, H)), (r.uniform(0, W), -30), (r.uniform(0, W), H + 30)][e]; an = [0, 180, 90, -90][e] + r.uniform(-40, 40); m = min(size); P = [(*p, an, 0, r.uniform(.3, .9) * m)]
    for k in range(r.integers(1, 3)): a = np.radians(an + r.uniform(-35, 35)); L_ = r.uniform(.45, .9) * m; p = (p[0] + L_ * np.cos(a), p[1] + L_ * np.sin(a)); an += r.choice([-1, 1]) * r.uniform(50, 150); P.append((*p, an, r.uniform(.08, .5) * m, r.uniform(.08, .7) * m))
    a = np.radians(an); P.append((p[0] + 1.6 * m * np.cos(a), p[1] + 1.6 * m * np.sin(a), an + r.uniform(-50, 50), .5 * m, 0)); return chain(P)
def lines_(seed):
    r = np.random.default_rng(9100 + seed); size = ST if r.random() < .62 else LY; W, H = size; an = r.uniform(0, np.pi); cut = far(size, (W * r.uniform(.25, .75), H * r.uniform(.25, .75)), an); Ls = [cut]
    n = r.integers(1, 3); side = r.choice([-1, 1])
    for k in range(n): Ls.append(until(lobe(r, cut, r.uniform(.1, .6) * cut.length, side if k == 0 else r.choice([-1, 1]), size), Ls))
    for k in range(r.integers(1, 3)): Ls.append(until(sweep(r, size), Ls))
    if r.random() < .35: L_ = Ls[1]; q = A(L_.interpolate(r.uniform(.2, .8), normalized=True).coords[0]); a = r.uniform(0, 2 * np.pi); Ls.append(until(shapely.LineString([q, q + 1200 * A([np.cos(a), np.sin(a)])]), Ls))
    return r, size, Ls
def cling(r, L, size):
    "Runs along another line a few mm off, for a long way, then turns its back on it."
    d = r.choice([-1, 1]) * r.uniform(9, 22); a, b = np.sort(r.uniform(.05, .95, 2) * L.length); b = max(b, a + .3 * min(size)); q = shapely.ops.substring(L, a, min(b, L.length)); s = q.offset_curve(d)
    if s.geom_type != "LineString" or s.length < 60: return None
    s = A(s.coords); s = s[::-1] if r.random() < .5 else s; k = min(12, len(s) - 1); t = np.degrees(np.arctan2(*(s[-1] - s[-1 - k])[::-1])); m = min(size); w = np.sign(d) * (1 if r.random() < .8 else -1); e = s[-1] + m * A([np.cos(np.radians(t + w * 50)), np.sin(np.radians(t + w * 50))]); f = chain([(*s[-1], t, 0, r.uniform(.2, .8) * m), (*e, t + w * r.uniform(90, 200), r.uniform(.15, .7) * m, .5 * m), (*(e + 1.4 * m * A([np.cos(np.radians(t + w * 150)), np.sin(np.radians(t + w * 150))])), t + w * r.uniform(120, 220), .5 * m, 0)])
    t0 = np.degrees(np.arctan2(*(s[0] - s[min(k, len(s) - 1)])[::-1])); g = chain([(*s[0], t0, 0, .4 * m), (*(s[0] + 1.3 * m * A([np.cos(np.radians(t0 + w * 25)), np.sin(np.radians(t0 + w * 25))])), t0 + w * r.uniform(20, 80), .4 * m, 0)]); return g, shapely.LineString(np.vstack([s, A(f.coords)[1:]]))
def further(seed):
    "The first line is itself a curve; one line clings to another; the straight cut comes late and only as far as the first thing it meets."
    r = np.random.default_rng(77000 + seed); size = ST if r.random() < .62 else LY; W, H = size; Ls = [sweep(r, size)]
    if r.random() < .75: Ls.append(until(lobe(r, Ls[0], r.uniform(.15, .6) * Ls[0].length, r.choice([-1, 1]), size), Ls))
    c = cling(r, Ls[r.integers(len(Ls))], size)
    if c: g, f = c; f = until(f, Ls); Ls += [f, until(g, Ls)]
    p = r.uniform(.15, .85, 2) * A(size); a = r.uniform(0, np.pi); u = 1200 * A([np.cos(a), np.sin(a)]); q = A(Ls[0].interpolate(r.uniform(.3, .7), normalized=True).coords[0]); Ls.append(until(shapely.LineString([q, q + u * r.choice([-1, 1])]), Ls)); return r, size, Ls
def grow(seed):
    r, size, Ls = lines_(seed) if seed < 100000 else further(seed - 100000); pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); C, _ = areas(size, Ls, {}); C = [g for g in C if g.intersects(pa)]; ar = A([g.intersection(pa).area for g in C]) / pa.area; o = np.argsort(-ar); st = {}
    adj = lambda i, j: C[i].buffer(.6).intersection(C[j]).area > 12
    want = list(r.permutation([3, 0, 1])) + [2]
    for n, i in enumerate(o):
        used = {st[j] for j in st if adj(i, j)}; free = [s for s in (want + [1, 2, 3, 0]) if s not in used]; st[i] = int(free[0] if free else r.integers(4)); want = want[1:] + want[:1]
    return size, C, {int(k): v for k, v in st.items()}, ar
def fair(seed):
    "Few areas, none a splinter, no single one that swallows the sheet, curves and straight both there."
    try: size, C, st, ar = grow(seed)
    except Exception: return None
    pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); big = ar[ar > .004]
    if not 4 <= len(big) <= 8 or ar.max() > .62 or len(set(st.values())) < 4 or (ar > .06).sum() < 3: return None
    if any(a > .004 and g.intersection(pa).buffer(-3).is_empty for g, a in zip(C, ar)): return None
    return size, C, st
def plate(items, name, cols=8, k=.42):
    from PIL import Image, ImageDraw
    cw, ch = 594 * k + 6, 594 * k + 6; Z = Image.new("RGB", (int(cols * cw), int(ch * ((len(items) + cols - 1) // cols))), "#888"); inks = list(PAL.values())
    for q, (nm, (z, C, st), ink) in enumerate(items):
        im = Image.new("RGB", (int(z[0] * k), int(z[1] * k)), "#FFFCF0"); d = ImageDraw.Draw(im); pa = shapely.box(9, 9, z[0] - 9, z[1] - 9)
        for i, g in enumerate(C):
            for p in shapely.get_parts(g.intersection(pa)):
                if p.geom_type == "Polygon" and not p.is_empty: d.polygon([(a * k, b * k) for a, b in p.exterior.coords], fill=mul(ink, st[i]) if st[i] else "#FFFCF0")
        d.text((5, 3), str(nm), fill="magenta"); Z.paste(im, (int(q % cols * cw), int(q // cols * ch)))
    f = L8.OUT / T23 / "work" / f"{name}.png"; Z.save(f); print(f)
if __name__ == "__main__" and sys.argv[1] == "plate":
    s = int(sys.argv[2]); it = []; inks = list(PAL.values()); tried = 0
    while len(it) < 48: d_ = fair(s); tried += 1; it += [(s, d_, inks[s % 4])] if d_ else []; s += 1
    print("tried", tried); plate(it, f"plate-{sys.argv[2]}")
