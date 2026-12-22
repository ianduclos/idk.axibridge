"""probe D: two contours keep each other company. While their solid sides face each other the strip between is a body; each changes
side at its own place, so further on the strip is a gap and the page around it is solid. Far lines pass behind whatever is solid here."""
from edge_lobe import *

def curve(rng, pts, wob=0):
    from scipy.interpolate import CubicSpline
    pts = np.array(pts, float); t = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T) ** .5)]
    q = CubicSpline(t, pts)(np.linspace(0, t[-1], 1500)); return resample(q, 1.0)

def resample(q, st):
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; u = np.arange(0, d[-1], st)
    return np.c_[np.interp(u, d, q[:, 0]), np.interp(u, d, q[:, 1])]

def follow(rng, G, sides, scale, ch):
    """chain of lobes along guide G. sides(u) = solid side, scale(u) = lobe length."""
    p = G[0].copy(); L = len(G); i = 0; out = []; prev = None; side = sides(0)
    while i < L - 4:
        u = i / L; ell = float(np.clip(scale(u) * np.exp(rng.normal() * ch.get("spread", .5)), 4, L - i + 8))
        turn = np.clip(rng.gamma(2.5, ch["turn"] / 2.5), .12, 2.6) * (1 if ell > 12 else 1.25)
        ns = sides(min(1, (i + ell * .5) / L)); flip = ns != side; side = ns
        j = min(L - 1, int(i + ell)); aim = G[j] - p; want = np.arctan2(aim[1], aim[0])
        # chord/arc: a lobe that turns more covers less ground
        reach = np.hypot(*aim); ell2 = max(3.0, min(reach / max(.35, np.sinc(turn / 2 / np.pi)), 2.0 * ell))
        h = want - side * turn / 2
        joint = False
        if prev is not None:
            d = np.arctan2(np.sin(h - prev["h"]), np.cos(h - prev["h"])) * -side
            if flip or (abs(d) < .3 and rng.random() < .5): h = prev["h"]; turn = np.clip((np.arctan2(np.sin(want - h), np.cos(want - h))) * 2 * side, .1, 2.8)
            else:
                joint = True
                if d < .3: h = prev["h"] - side * rng.uniform(.35, 1.1)
                if d > 2.1: h = prev["h"] - side * 2.1
        q, h1 = lobe(rng, p, h, side, ell2, turn); sd = np.full(len(q), side)
        if joint:
            big, sm = max(prev["ell"], ell2), min(prev["ell"], ell2)
            t = sm * np.clip(np.exp(rng.normal(np.log(ch.get("tail", .25)), .7)), 0, 1.3)
            if rng.random() < .1: t = big * rng.uniform(.5, 1.0)
            if t > 1.5:
                if rng.random() < (.75 if prev["ell"] > ell2 else .25):
                    e, _ = lobe(rng, prev["p"][-1], prev["h"], prev["side"], t, rng.uniform(.05, .8)); prev["p"] = np.vstack([prev["p"], e[1:]]); prev["sides"] = np.r_[prev["sides"], np.full(len(e) - 1, prev["side"])]
                else:
                    e, _ = lobe(rng, p, h + np.pi, -side, t, rng.uniform(.05, .8)); q = np.vstack([e[1:][::-1], q]); sd = np.r_[np.full(len(e) - 1, side), sd]
            prev = dict(p=q, sides=sd, side=side, ell=ell2, h=h1); out.append(prev)
        elif prev is not None:
            prev["p"] = np.vstack([prev["p"], q[1:]]); prev["sides"] = np.r_[prev["sides"], sd[1:]]; prev.update(ell=prev["ell"] + ell2, h=h1, side=side)
        else: prev = dict(p=q, sides=sd, side=side, ell=ell2, h=h1); out.append(prev)
        p = prev["p"][-1] if not joint else q[-1]; 
        k = np.argmin(((G[i:min(L, i + int(3 * ell) + 5)] - p) ** 2).sum(1)) + i; i = max(i + 3, k)
    return out

def bumpy(rng, lo, hi, n=4):
    """lobe size along the line: long quiet stretches, a few clusters of small ones."""
    c = rng.uniform(0, 1, n); w = rng.uniform(.03, .12, n)
    return lambda u: hi * (lo / hi) ** min(1.0, float(np.exp(-((u - c) / w) ** 2).sum()))

def stepper(first, flips): return lambda u: first * (-1) ** int(np.searchsorted(np.sort(flips), u))

def put(ink, strokes, pcs, i, w, stop=True):
    hid = False; acc = []
    for k, q in enumerate(pcs):
        segs, hid2 = lay2(ink, q, i, hid if k else False, stop)
        hid = hid2
        for g, sd in segs:
            if len(g) > 3: strokes.append({"p": g, "w": w}); acc.append((g, sd))
        # own ink from two pieces back becomes an obstacle too
    for g, sd in acc: ink.add(g, sd, i)

def lay2(ink, q, i, under, stop):
    """like lay(), but a line lying on a surface that reaches that surface's far edge ends there (stop) instead of crossing."""
    p, sd = q["p"], q["sides"]; out = []; cur = [] if under else [p[0]]; cs = [] if under else [sd[0]]; hid = under
    for k in range(len(p) - 1):
        h = ink.hit(p[k], p[k + 1])
        if h:
            x = p[k] + h[0] * (p[k + 1] - p[k])
            if not hid and (h[1] or stop): cur.append(x); cs.append(sd[k]); out.append((np.array(cur), np.array(cs))); cur, cs = [], []; hid = h[1]; 
            if hid and not h[1]: hid = False
            if not hid and not cur: cur, cs = [x], [sd[k]]
        if not hid: cur.append(p[k + 1]); cs.append(sd[k + 1])
    if len(cur) > 1: out.append((np.array(cur), np.array(cs)))
    return out, hid

def make(seed, far=None, size=None):
    rng = np.random.default_rng(seed); size = size or [(300, 218), (218, 300), (260, 260), (300, 170), (190, 300)][rng.integers(5)]
    W, H = size; S = max(size); ink = Ink(); st = []
    # the first contour crosses the sheet
    a = rng.uniform(0, 2 * np.pi); d = np.array([np.cos(a), np.sin(a)]); n = np.array([-d[1], d[0]]); C = np.array([W, H]) / 2
    R = .5 / max(abs(d[0]) / W, abs(d[1]) / H)
    pts = [C + d * R * t + n * rng.normal() * .32 * min(W, H) for t in np.linspace(-1.05, 1.0, rng.integers(4, 6))]
    if rng.random() < .6: pts[-1] = C + rng.normal(size=2) * .2 * S      # or turns back and ends inside
    A = curve(rng, pts); s0 = rng.choice([-1, 1])
    f1 = [rng.uniform(.3, .6)] + ([rng.uniform(.7, .95)] if rng.random() < .4 else [])
    ch = dict(turn=rng.choice([.7, 1.1, 1.5]), spread=.5, tail=rng.choice([.15, .35]))
    ca = follow(rng, A, stepper(s0, f1), bumpy(rng, rng.uniform(6, 14), rng.uniform(60, 160)), ch)
    # the second keeps it company at a changing distance, on the solid side of its beginning
    q = gaussian_filter1d(A, 12, axis=0, mode="nearest"); t = np.gradient(q, axis=0); t /= np.hypot(*t.T)[:, None] + 1e-9
    left = np.c_[t[:, 1], -t[:, 0]]; u = np.linspace(0, 1, len(q))
    wd = np.exp(np.interp(u, np.linspace(0, 1, 6), rng.normal(np.log(S * .11), .6, 6))); wd = gaussian_filter1d(wd, 25)
    a0, a1 = sorted(rng.uniform(0, 1, 2)); a0, a1 = min(a0, .3), max(a1, .75)
    B = (q + left * (s0 * wd)[:, None])[int(a0 * len(q)):int(a1 * len(q))]
    if rng.random() < .5: tail = B[-1] + (B[-1] - B[-30]) * 2.5 + rng.normal(size=2) * S * .15; B = np.vstack([B, curve(rng, [B[-1], (B[-1] + tail) / 2 + rng.normal(size=2) * 8, tail])[1:]])
    B = resample(gaussian_filter1d(B, 6, axis=0, mode="nearest"), 1.0)
    cb = follow(rng, B, stepper(-s0, [np.clip(f1[0] + rng.choice([-1, 1]) * rng.uniform(.1, .3), .1, .9)]), bumpy(rng, rng.uniform(5, 14), rng.uniform(40, 140)), {**ch, "turn": rng.choice([.6, 1.2])})
    put(ink, st, ca, 0, .75); put(ink, st, cb, 1, .75)
    nf = rng.integers(1, 5) if far is None else far
    b = a + np.pi / 2 + rng.normal() * .5
    for i in range(nf):
        e = np.array([np.cos(b + rng.normal() * .15), np.sin(b)]); m = np.array([-e[1], e[0]]); o = C + m * rng.uniform(-.42, .42) * S
        g = curve(rng, [o - e * S * .8, o - e * S * .25 + m * rng.normal() * S * .06, o + e * S * .3 + m * rng.normal() * S * .06, o + e * S * .8])
        put(ink, st, follow(rng, g, stepper(rng.choice([-1, 1]), [rng.uniform(.2, .8)]), lambda u: S * .7, dict(turn=.35, spread=.3, tail=.1)), 2 + i, .4)
    return size, st

if __name__ == "__main__":
    tag = sys.argv[1]
    for seed in map(int, sys.argv[2:]):
        size, st = make(seed); save("edge", f"{tag}-{seed}", [{**s, "p": simplify(s["p"], .03)} for s in st], size, seed, {}, pen=.6); print(seed, size, len(st))
