"""A belt pulled tight round discs nobody draws. Each disc: x, y, r (0 = a pin), sense (+1 belt runs outside, -1 inside), turns (extra full wraps).
    p, tags = belt(discs, slack=(i, amount))"""
from r17_free_grow import *
def tangent(a, b):
    "Straight run from disc a to disc b, given their senses."
    p, q = A(a[:2]), A(b[:2]); r1, r2 = a[2] * a[3], b[2] * b[3]; d = q - p; L_ = np.hypot(*d)
    if L_ <= abs(r1 - r2) + 1e-6: return None
    u = d / L_; n = A([-u[1], u[0]]); s = (r1 - r2) / L_; c = np.sqrt(max(0, 1 - s * s)); w = n * c + u * s; return p + w * r1, q + w * r2
def nervous(p, q, amt, rng):
    "A slack stretch: short stubborn pieces of very unequal length, corners, one or two tiny hooks."
    d = q - p; L_ = np.hypot(*d); u = d / L_; n = A([-u[1], u[0]]); t = np.sort(rng.beta(1.2, 1.2, max(5, int(L_ / 7)))) ; o = np.cumsum(rng.standard_t(2.2, len(t))); o = (o - np.linspace(o[0], o[-1], len(o))); o = o / max(1e-6, np.abs(o).max()) * amt * L_ * .12; out = [p]
    for k, (a, b) in enumerate(zip(t, o)):
        z = p + u * L_ * a + n * b; prev = out[-1]; m = (prev + z) / 2 + n * rng.normal(0, .12) * np.hypot(*(z - prev)); out += [m, z] if rng.random() < .35 else [z]
        if rng.random() < .12:
            r = rng.uniform(1.2, 3.); an = np.linspace(0, 2 * np.pi * rng.uniform(.8, 1.3), 24) + rng.uniform(0, 6); out += list(z + r * (np.c_[np.cos(an), np.sin(an)] - A([np.cos(an[0]), np.sin(an[0])])))
    return np.vstack(out + [q])
def belt(D, slack=(), rng=None):
    n = len(D); T_ = [tangent(D[i], D[(i + 1) % n]) for i in range(n)]
    if any(t is None for t in T_): return None
    out = []
    for i in range(n):
        x, y, r, s, turns = D[i]; a, b = T_[i - 1][1], T_[i][0]
        if r > .4:
            c = A([x, y]); a0, a1 = np.arctan2(*(a - c)[::-1]), np.arctan2(*(b - c)[::-1]); da = ((a1 - a0) * -s) % (2 * np.pi); da = (da + 2 * np.pi * turns) * -s; an = a0 + np.linspace(0, da, max(6, int(abs(da) * max(r, 3) / 1.2))); out.append(c + r * np.c_[np.cos(an), np.sin(an)])
        else: out.append(a[None])
        for j, amt in slack:
            if j == i: out.append(nervous(b, T_[i][1], amt, rng))
    p = np.vstack(out + [out[0][:1]]); k = np.r_[True, np.hypot(*np.diff(p, axis=0).T) > 1e-6]; return p[k]
def chance(rng, W=560, H=390):
    "Discs by chance: one huge, a few middling, several pins; walked in a short tour with one stubborn swap."
    R_ = np.r_[rng.uniform(75, 135), rng.uniform(18, 50, 2), rng.uniform(1.5, 5, 2), np.zeros(rng.integers(3, 6))]; P = []
    for r in R_:
        for _ in range(300):
            z = A([rng.uniform(r + 5, W - r - 5), rng.uniform(r + 5, H - r - 5)])
            if all(np.hypot(*(z - q[:2])) > r + q[2] + 22 for q in P): P.append(A([*z, r])); break
    P = rng.permutation(P); best = None
    for _ in range(3000):
        o = rng.permutation(len(P)); l = np.hypot(*(P[o][:, :2] - np.roll(P[o][:, :2], -1, 0)).T).sum()
        if best is None or l < best[0]: best = (l, o)
    P = P[best[1]]; a = P[:, :2]; area = np.sum(a[:, 0] * np.roll(a[:, 1], -1) - a[:, 1] * np.roll(a[:, 0], -1)); s0 = -np.sign(area)
    if rng.random() < .5: i = rng.integers(len(P)); P[[i, (i + 1) % len(P)]] = P[[(i + 1) % len(P), i]]
    return [(x, y, r, s0 * (1 if rng.random() < (.95 if r > 60 else .6) else -1), int(0 < r < 6 and rng.random() < .6)) for x, y, r in P]
if __name__ == "__main__":
    from PIL import Image, ImageDraw
    Z = Image.new("RGB", (2400, 1720), "#FFFCF0"); dr = ImageDraw.Draw(Z); n = 0; seed = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    while n < 20:
        rng = np.random.default_rng(seed); seed += 1; D = chance(rng); p = belt(D, [(int(rng.integers(len(D))), rng.uniform(.8, 1.8))], rng)
        if p is None or p.min() < -30 or (p.max(0) > [600, 430]).any(): continue
        g = shapely.Polygon(p).buffer(0)
        if g.area < 45000: continue
        k = .78; ox, oy = n % 5 * 480 + 20, n // 5 * 430 + 30; q = p * k + [ox, oy]; dr.line([tuple(v) for v in q], fill="#1C1A17", width=3); dr.text((ox, oy - 20), str(seed - 1), fill="#A00"); n += 1
    Z.save(SC + "belts.png")
