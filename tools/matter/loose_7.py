from loose_ops import *
import sys, csv, collections
from datetime import datetime
unit = lambda z, m: nsteps(fit([z], (0, 0, 200, 200))[0], m)
S0 = rs(one("tool", "p2-ridge_errand"), .1); part = sys.argv[1]
def stork():
    f = ROOT / "loose" / "stork.npz"
    if not f.exists():
        d = collections.defaultdict(list)
        for r in csv.DictReader(open(C / "animal/movebank-lifetrack-stork-sicily/stork-gps.csv")):
            if r["location-long"]: d[r["individual-local-identifier"]].append((datetime.fromisoformat(r["timestamp"]).timestamp(), float(r["location-long"]) * 88.8, float(r["location-lat"]) * 111.2, float(r["height-above-ellipsoid"] or 0) / 1000))
        o = {}; c = 0
        for v in d.values():
            v = np.array(sorted(v)); b = np.flatnonzero(np.diff(v[:, 0]) > 700) + 1
            for z in np.split(v, b):
                L = np.hypot(*np.diff(z[:, 1:3], axis=0).T).sum()
                if len(z) > 60 and L > 3: o[f"{len(z)}_{c}"] = z; c += 1
        np.savez(f, **o)
    return np.load(f)
if part == "a":
    z = stork(); ks = sorted(z.files, key=lambda k: -len(z[k])); print(len(ks), ks[:12])
    def turning(q): h = np.unwrap(np.arctan2(*np.diff(q[:, 1:3], axis=0).T[::-1])); return abs(h[-1] - h[0])
    ks = sorted(ks, key=lambda k: -turning(z[k]))[:12]; print([(k, round(turning(z[k]) / 6.28)) for k in ks]); o = []; o2 = []
    for i, k in enumerate(ks):
        p = z[k][:, 1:3] * [1, -1]; b = (6 + (i % 4) * 73, 6 + (i // 4) * 70, 72 + (i % 4) * 73, 70 + (i // 4) * 70); m = 6000
        o += fit([p], b); q = unit(p, m); o2 += fit([borrow(q, unit(S0, m), 1500)], b)
    out("g01-storks-as-flown", o, H, .3, m=8); out("g02-storks-with-suitcase-steps", o2, H, .3, m=8)
if part == "b":
    js = ["Head", "RightHand", "LeftHand", "RightFoot", "LeftFoot", "Hips"]; o = []; n = 3500; S = unit(S0, n)
    from loose_body import bvh, rel; B = bvh(next(C.glob("dance/*/Marija*.bvh")), 1, 5000, 5600)
    from scipy.ndimage import gaussian_filter1d as gf
    for i, a in enumerate(js):
        for j, b in enumerate(js):
            if i == j: continue
            x = gf(rel(B, a, b), 4, axis=0); q = unit(x[:, [0, 1]] * [1, -1], n); o += fit([borrow(q, S, 900)], (4 + j * 50, 4 + i * 50, 46 + j * 50, 46 + i * 50))
    out("g03-parts-catalogue", o, (300, 300), .28, m=8)
if part == "c":
    # one object in space: the dance's three coordinates, each forced to use a box-walk's steps for that axis
    x = clip3("Cristel", 7000, 8200, "LeftHand", "RightLeg"); r = np.random.default_rng(5)
    d = np.linalg.norm(np.diff(x, axis=0), axis=1); s = np.r_[0, np.cumsum(d)]; n = 12000; t = np.linspace(0, s[-1], n + 1); X = np.c_[tuple(np.interp(t, s, x[:, i]) for i in range(3))]; D = np.diff(X, axis=0); D /= np.linalg.norm(D, axis=1)[:, None]
    # snap: in each stretch, 80% of the steps go to the axis they are nearest, the rest keep their direction (by rank of how clear they are)
    def boxed(D, w, share):
        o = D.copy()
        for i in range(0, len(D), w):
            q = D[i:i + w]; m = np.abs(q).max(1); c = m >= np.quantile(m, 1 - share); a = np.abs(q).argmax(1); e = np.zeros_like(q); e[np.arange(len(q)), a] = np.sign(q[np.arange(len(q)), a]); z = np.where(c[:, None], e, q); o[i:i + w] = z
        return np.vstack([[0, 0, 0], np.cumsum(o, 0)])
    Y = boxed(D, 700, .82); Y -= (Y.max(0) + Y.min(0)) / 2; k = 90 / np.ptp(Y, axis=0).max(); Y *= k
    def view(a, e): ca, sa, ce, se = np.cos(a), np.sin(a), np.cos(e), np.sin(e); u = Y[:, 0] * ca + Y[:, 2] * sa; v = -Y[:, 0] * sa + Y[:, 2] * ca; return np.c_[u, -(Y[:, 1] * ce - v * se)]
    A = [view(0, 0) + [0, 0], view(np.pi / 2, 0) + [110, 0], view(0, np.pi / 2) + [0, 110], view(.7, .6) + [110, 110]]
    out("g04-one-object-four-views", A, Q, .3); out("g05-turntable", [view(a, .35) + [(i % 6) * 95, (i // 6) * 95] for i, a in enumerate(np.linspace(0, np.pi, 24))], (420, 290), .25); out("g06-same-object-large", [view(.7, .6)], Q, .35)
if part == "d":
    n = 14000; S = unit(S0, n); h3 = unit(clip3("Cristel", 7000, 8200, "LeftHand", "RightLeg")[:, [0, 1]], n); q = borrow(h3, S, 1600)
    s = rs(thin(q), .35); s = fit([s], (14, 14, 226, 226))[0]; s = rs(s, .3); out("g07-machine-uncrossed", uncross(s, 1.3), Q, .4)
    o = [slip(q, l)[l:] + np.array([(i % 5) * 235, (i // 5) * 235]) for i, l in enumerate((np.linspace(0, 1, 20) ** 1.6 * 1500).astype(int))]; out("g08-machine-late", o, (380, 300), .28)
    T = unit(one("tool", "r1-seed01"), n); g = T; o = []
    for i in range(12): g = unit(borrow(h3, g, 1200 + 600 * i), n) if i % 2 else unit(borrow(S, g, 1200 + 600 * i), n); o += fit([g], (4 + (i % 4) * 73, 4 + (i // 4) * 70, 70 + (i % 4) * 73, 68 + (i // 4) * 70))
    out("g09-handed-back-and-forth", o, H, .28, m=8)
