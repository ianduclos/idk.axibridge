"""Broke in the air (after r18 a13). A plate comes down, is struck, and goes to pieces: every piece has its own velocity and spin.
One film, a few exposures. Tone is the share of the exposure in which a place was covered; every mark lies along the movement of its own place.
flight: list of dict(body, p (where its centre is at t=0), v, om, a0, shots=[(t, how long, pens(under, over), weight)])."""
from r19_skin_base import *
def film(flight, size, C, W, g=0., boxes=(), seed=1, grain=60., mixg=.45):
    M = Mat(size, 9.); x, y = M.x, M.y; mid, low, fine = M.fract(26, 11 + seed, 4), M.fract(120, 1 + seed, 3), M.fract(4.5, 21 + seed, 3); S = []; under = np.zeros_like(x); G = A([0., g]); n = 0
    for f in flight:
        b = f["body"]; c0 = A(b.centroid.coords[0]); b0 = F.translate(b, *-c0); p0, v0 = A(f["p"], float), A(f["v"], float); om, a0 = f["om"], f["a0"]; pose = lambda t: (p0 + v0 * t + .5 * G * t * t, a0 + om * t); at_ = lambda t: (lambda p, a: F.translate(F.rotate(b0, a, origin=(0, 0), use_radians=True), *p))(*pose(t))
        for t0, tu, (i, j), wt in f["shots"]:
            n += 1; (p, a), v = pose(t0), v0 + G * t0; vx, vy = v[0] - om * (y - p[1]), v[1] + om * (x - p[0]); sp = np.hypot(vx, vy); R = np.sqrt(b.area) * .8; rough = (np.hypot(*v) + abs(om) * R) * tu; N = int(np.clip(rough / 2.2, 9, 60)); cov = sum(M.inside(at_(t0 + d)) for d in np.linspace(-.5, .5, N) * tu) / N
            if not (cov > .4).any(): print("nothing", n); continue
            run = sp * tu; med = float(np.median(run[cov > .4])); an = np.arctan2(vy, vx); cr, sr = np.cos(-a), np.sin(-a); X, Y = (x - p[0]) * cr - (y - p[1]) * sr + c0[0], (x - p[0]) * sr + (y - p[1]) * cr + c0[1]
            own = np.sin(X / grain + 1.2 * np.sin(Y / (grain * 1.4))) * .6 + .5 * np.sin(Y / (grain * .55) - X / (grain * 1.7)); bright = .5 + .5 * np.tanh(1.3 * own); print(n, "blur", round(med, 1), "steps", N)
            tone = np.clip(cov, 0, 1) ** 1.1 * wt; free = np.clip(1 - mixg * under, .22, 1); l0 = float(np.clip(.30 * med, 4, 34)); fade = tone * (tone > .09) * ~((under > .55) & (tone < f.get("tidy", 0)))
            for (k, th, amt, da, ls) in ((i, .10, .80 + .06 * low, 0, 1.25), (j, .06, .27 + .46 * bright + .07 * mid + .05 * fine, .03, 1.), (3 - j if j in (1, 2) else 1, .14, .20 * (1 - bright) ** 1. * (1 + .3 * mid) - .02, -.04, .9)):
                S += lay(np.clip(fade * amt, 0, 1) * free * M.on, an + da, W[k], C[k], 400000, (l0 * ls * .6, l0 * ls + max(12, .55 * med)), .05, 60 + 9 * n + seed + k, thr=th)
            k = f.get("dark", 3)
            if k is not None: S += lay(np.clip(fade * (.40 * (1 - bright) ** 1.5 - .02 + .05 * fine), 0, 1) * free * M.on, an - .05, W[k], C[k], 400000, (l0 * .5, l0 * .7 + max(8, .4 * med)), .08, 66 + 9 * n + seed, thr=.12)
            under = np.maximum(under, tone * .95)
    return trim(S, size, 4, .16), size, boxes
def broken(body, cuts):
    q = [body]
    for c in cuts: q = [z for g in q for z in shapely.get_parts(shapely.ops.split(g, shapely.LineString(c))) if z.area > 60]
    return sorted(q, key=lambda z: -z.area)
C1 = ("#E6D2A0", "#4F78B4", "#B8453F", "#262A40"); W1 = (1.5, .5, .5, .4)
def plain(name, flight, size, g=0.):
    "Flat look at the poses."
    o = []
    for f in flight:
        b = f["body"]; c0 = A(b.centroid.coords[0])
        for t0, tu, _, _ in f["shots"]:
            for d in (-.5, .5): t = t0 + d * tu; o.append(F.translate(F.rotate(F.translate(b, *-c0), f["a0"] + f["om"] * t, origin=(0, 0), use_radians=True), *(A(f["p"], float) + A(f["v"], float) * t + A([0, g]) * .5 * t * t)))
    print(L8.plain(name, o, T9, size))
def whole_then(seed, big, rot, c, hit, cuts, kick, spin, size, shots, before, v0=(0, 0), om0=0.):
    "The plate up to t=0, then its pieces: velocity = what the plate had + away from the blow + spin."
    b = whole(wax(seed, big, rot, *c)); P = broken(b, cuts(b)); h = A(hit, float); out = [dict(body=b, p=b.centroid.coords[0], v=v0, om=om0, a0=0., shots=before, dark=3)] if before else []
    for k, q in enumerate(P):
        m = A(q.centroid.coords[0]); d = m - h; r_ = np.hypot(*d); v = A(v0) + d / r_ * kick * (1.0 + 60. / r_) * (P[0].area / q.area) ** .22; out.append(dict(body=q, p=m, v=v, om=spin[k % len(spin)], a0=0., shots=shots[k % len(shots)], dark=3))
    print([round(q.area) for q in P]); return out
def cr(p, q, seed, n=7, amp=9.):
    r = np.random.default_rng(seed); t = np.linspace(0, 1, n); p, q = A(p, float), A(q, float); u = (q - p) / np.hypot(*(q - p)); o = r.normal(size=n) * amp; o[[0, -1]] = 0; return (p + t[:, None] * (q - p) + o[:, None] * A([-u[1], u[0]]))
def f1(pl=False):
    size = L.A2; cuts = lambda b: [cr((90, -40), (330, 460), 3), cr((190, 190), (640, 60), 5), cr((250, 290), (520, 470), 8)]
    fl = whole_then(552, 470, 8, (215, 195), (205, 205), cuts, 62, (.05, -.22, .34, -.4, .3), size, ([(.35, .10, (0, 1), 1.), (1.15, .85, (0, 1), .8)], [(.35, .10, (0, 2), 1.), (1.3, .9, (0, 2), .8)], [(.35, .10, (0, 1), 1.), (1.4, 1.0, (0, 2), .8)], [(.35, .1, (0, 2), 1.), (1.5, 1.1, (0, 1), .8)]), [])
    return plain("f1", fl, size) if pl else film(fl, size, C1, W1, boxes=((150, 150), (300, 120), (420, 200)))
if __name__ == "__main__":
    if sys.argv[1] == "plain": [globals()[n](True) for n in sys.argv[2:]]
    elif sys.argv[1] == "bodies":
        from PIL import Image, ImageDraw
        Z = Image.new("RGB", (1500, 900), "#FFFCF0"); d = ImageDraw.Draw(Z)
        for k, sd in enumerate((1640, 1079, 552, 687, 583, 717, 813, 989, 1087, 683, 556, 529, 1613, 559, 601)):
            q = whole(wax(sd, 260, 0, 150 + 300 * (k % 5), 150 + 300 * (k // 5))); d.polygon(list(q.exterior.coords), fill="#343331"); d.text((10 + 300 * (k % 5), 10 + 300 * (k // 5)), str(sd), fill="red")
        Z.save("/private/tmp/claude-501/s/255771506257/scratchpad/bodies.png")
    else: main(globals())
