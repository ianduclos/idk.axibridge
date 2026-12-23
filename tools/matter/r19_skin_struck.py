"Rough exposures, to choose a flight from: a plate struck at one point, cracked from there, each piece thrown away from the blow."
from r19_skin_fall import *
def star(body, hit, angs, seed, amp=7.):
    h = A(hit, float); L_ = [body.exterior] + [shapely.LineString(cr(h, h + 900 * A([np.cos(a), np.sin(a)]), seed + k, 26, amp)) for k, a in enumerate(angs)]; o = [g for g in shapely.get_parts(shapely.polygonize([unary_union(L_)])) if body.buffer(1).contains(g.representative_point()) and g.area > 25]; return sorted(o, key=lambda z: -z.area)
def plate_(sd, size):
    r = np.random.default_rng(sd); n = r.integers(4, 6); th = np.sort(r.uniform(0, 2 * np.pi, n)); 
    while (np.diff(np.r_[th, th[0] + 2 * np.pi]) > 2.5).any() or (np.diff(np.r_[th, th[0] + 2 * np.pi]) < .6).any(): th = np.sort(r.uniform(0, 2 * np.pi, n))
    R = r.uniform(.6, 1.1, n); e = [r.choice([0, 0, .1, -.12, .2, -.2]) for _ in range(n)]; e[int(r.integers(n))] = 0; g = cad(*[(a * np.cos(t) * 1.25, a * np.sin(t), b) for a, t, b in zip(R, th, e)]); g = max(shapely.get_parts(g), key=lambda q: q.area); g = F.rotate(g, r.uniform(-25, 25), origin=(0, 0)); k = np.sqrt(r.uniform(36000, 62000) / g.area); g = F.scale(g, k, k, origin=(0, 0)); c = g.centroid; return F.translate(g, size[0] * r.uniform(.3, .52) - c.x, size[1] * r.uniform(.36, .58) - c.y), r
def struck(sd, size=L.A2, pens=None):
    b, r = plate_(sd, size); x0, y0, x1, y1 = b.bounds; c = A(b.centroid.coords[0]); ps = A(b.exterior.coords); h = c + (ps[r.integers(len(ps))] - c) * r.uniform(.25, .7); a0 = r.uniform(0, 6.3); m = r.integers(3, 5); an = a0 + np.cumsum(r.uniform(.6, 1.4, m) * 2 * np.pi / m); P = star(b, h, an, sd); push = A([r.uniform(20, 60), r.uniform(-25, 45)]); fl = []; pr = [(0, 1), (0, 2)]
    for k, q in enumerate(P):
        m_ = A(q.centroid.coords[0]); d = m_ - h; rr = np.hypot(*d) + 1e-6; v = push + d / rr * 62 * (P[0].area / q.area) ** .28; om = r.normal() * .42 * (P[0].area / q.area) ** .12; o = pr[k % 2]; o2 = pr[(k + (k > 1)) % 2]; t1 = 1.05 + .3 * r.random(); fl.append(dict(body=q, p=m_, v=v, om=om, a0=0., dark=3, shots=[(.13, .04, o, 1.), (t1, .55 + .3 * r.random(), o2, .92)] + ([(t1 + 1.25, 1.0, (0, 3), .6)] if k == 0 else [])))
    return fl
def rough(first, size=L.A2, n=20):
    from PIL import Image
    h = 3.; X, Y = np.meshgrid(np.arange(0, size[0], h), np.arange(0, size[1], h)); W, H_ = X.shape[1], X.shape[0]; k = 2; col = A([[79, 120, 180], [184, 69, 63], [90, 90, 90]], float) / 255; Z = Image.new("RGB", (5 * (W * k + 6), 4 * (H_ * k + 6)), "#888")
    from PIL import ImageDraw
    for z in range(n):
        im = np.ones(X.shape + (3,)) * A([1, .99, .94])
        for f in struck(first + z, size):
            b = f["body"]; c0 = A(b.centroid.coords[0]); b0 = F.translate(b, *-c0)
            for t0, tu, (i, j), wt in f["shots"]:
                N = 14; cov = 0
                for d in np.linspace(-.5, .5, N) * tu: g = F.translate(F.rotate(b0, f["om"] * (t0 + d), origin=(0, 0), use_radians=True), *(f["p"] + f["v"] * (t0 + d))); shapely.prepare(g); cov = cov + shapely.contains_xy(g, X, Y) / N
                im *= 1 - (cov * wt * .72)[..., None] * (1 - col[j - 1])
        I = Image.fromarray((im * 255).astype(np.uint8)).resize((W * k, H_ * k)); ImageDraw.Draw(I).text((4, 4), str(first + z), fill="black"); Z.paste(I, (z % 5 * (W * k + 6), z // 5 * (H_ * k + 6)))
    o = L8.OUT / T9 / "work" / f"struck-{first}.png"; Z.save(o); print(o)
if __name__ == "__main__":
    if sys.argv[1] == "rough": rough(int(sys.argv[2]))
P2 = ("#D3D6C0", "#2C62A3", "#CE4B34", "#2A2138")
def shoot(sd, C=P2, boxes=((150, 150), (300, 120), (420, 230)), **k): return film(struck(sd), L.A2, C, (1.5, .5, .5, .4), boxes=boxes, seed=sd, **k)
def s31():
    fl = struck(31); fl[1]["tidy"] = .8; S, z, b = film(fl, L.A2, P2, (1.5, .5, .5, .4), boxes=((390, 120), (330, 270), (450, 60)), seed=31)
    def stray(q): p = q["p"]; m = p.mean(0); d = p[-1] - p[0]; return 395 < m[0] < 500 and 120 < m[1] < 163.5 and abs(d[1]) > .42 * abs(d[0])   # ends of red marks that ran up into the blue
    return [q for q in S if not stray(q)], z, b
def s8(): return shoot(8, boxes=((90, 170), (260, 60), (340, 180)))
def s28(): return shoot(28, boxes=((210, 130), (350, 90), (440, 270)))
if __name__ == "__main__" and sys.argv[1] != "rough": main(globals())
