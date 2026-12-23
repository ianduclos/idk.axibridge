from r17_free_t2 import *
def fan(q, t, k, d, W, gap, rng, sign=1, loose=.06, Rmax=700., longest=230.):
    "Tangents whose outer ends are `gap` mm apart along their fan and reach depth W exactly (a little loose). The ink piles up at the hand by itself; later starts keep it to a few passes."
    R = np.minimum(1 / np.maximum(np.abs(k), 1e-6), Rmax); l = np.minimum(np.sqrt(2 * R * W + W * W), longest); step = np.minimum(gap * R / np.maximum(l, 1), 6.); u = np.cumsum(d / step); out = []
    for m, i in enumerate(np.searchsorted(u, np.arange(.5, u[-1]))):
        if W[i] < .2: continue
        # binary ladder: every second line starts later, every fourth later still, so passes near the hand stay about even
        lev = 0 if m % 2 else 1 if m % 4 else 2 if m % 8 else 3; first = [.5, .25, .1, 0.][lev]; a = t[i] + (0 if sign > 0 else np.pi); v = A([np.cos(a), np.sin(a)]); L_ = l[i] * (1 + rng.normal(0, loose))
        out.append(A([q[i] + v * l[i] * first, q[i] + v * L_]))
    return out
if __name__ == "__main__":
    ims = []; rng = np.random.default_rng(3)
    for j, (h, sd, ln, how, hi) in enumerate([("dance_thrusting", 6, 2., "run", 60), ("river_oxbow", 4, 2., "breath", 70), ("ingres", 11, 1.4, "run", 60), ("marden", 5, 1.6, "breath", 60), ("mime_mantis", 3, 1.6, "lean", 55), ("hokusai", 9, 1.4, "breath", 70)]):
        p = max(hand(h, sd, ln, (90, 70, 414, 280)), key=len); q, t, k, d = frame(p, 12); W = swell(q, .6, hi, how, soft=40, ends=100, seed=sd); S = [dict(p=z, w=.3, c="#17150F") for z in fan(q, t, k, d, W, .85, rng)]
        P = np.vstack([s["p"] for s in S]); lo, hi_ = P.min(0), P.max(0); f_ = min(560 / (hi_[0] - lo[0]), 386 / (hi_[1] - lo[1]), 1.); S = [{**s, "p": (s["p"] - (lo + hi_) / 2) * f_ + [297, 210]} for s in S]
        f = look(f"t3{j}", S, T); im = Image.open(f); im.thumbnail((1000, 1000)); ims.append(im)
    Z = Image.new("RGB", (2010, 2140), "#888"); [Z.paste(im, (i % 2 * 1010, i // 2 * 715)) for i, im in enumerate(ims)]; Z.save(SC + "c.jpg")
