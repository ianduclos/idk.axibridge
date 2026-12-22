"""FILL, silt. Rows of one act by a heavy hand that sees late. Its weight and lateness wander over the sheet, so the same
act is calm, stitched, or in a panic. Rows settle on each other and on whatever was dropped there.

    .local/gesture/.venv/bin/python tools/matter/fill_silt_gen.py --seed 1 --count 12 --set dropped=3
"""
from fill_kit import *

PARAMS = dict(
    corners=dict(default=3, min=2, max=7, say="How many corners the invented act has."),
    size=dict(default=5., min=3.6, max=11., log=True, say="Width of one mark in mm."),
    weight=dict(default=.5, min=0., max=1., say="How heavy the hand gets where it is heavy."),
    late=dict(default=.55, min=0., max=1., lean=.55, say="How late it sees where it is late; high ends in knots."),
    patches=dict(default=5., min=1.5, max=9., say="Few broad moods, or many small ones."),
    settle=dict(default=1., min=0., max=1., say="0: ruled rows. 1: each row falls until it touches what is below."),
    dropped=dict(default=2, min=0, max=5, lean=.8, say="Hard things that fall onto the silt while it rises; ruled rows leave them blank, a little beside where they are."),
    outlines=dict(default="drawn", choices=["drawn", "left out"], say="Whether those things are drawn, or known only by the silt around them."),
    second=dict(default="no", choices=["no", "no", "no", "red", "blue"], say="A second pen under the first, given the same rows by a slightly heavier hand."),
    wander=dict(default=1., min=0., max=1., say="How far the seed may move every parameter you didn't set."))

def moods(seed, k):
    """A wandering field that reaches both 0 and 1 somewhere on every sheet."""
    f = nz(seed, 6, k); g = np.linspace(0, 1, 60); z = f(*np.meshgrid(g, g)); lo, hi = np.quantile(z, [.12, .97]); return lambda x, y: np.clip((f(x, y) - lo) / (hi - lo), 0, 1.1)**1.2

def generate(seed, **params):
    v = resolve(seed, PARAMS, params); r = rg([seed, 2]); W, H = [(218, 300), (300, 218), (218, 300), (240, 240)][r.integers(4)]
    if "settle" not in params: v["settle"] = 0. if v["settle"] < .3 else 1.
    act = invent(r, v["corners"]); cw = v["size"]; ah = cw * r.uniform(.65, .95); k0 = cw / 5; m, l = moods(seed + 2000, v["patches"]), moods(seed + 3000, v["patches"]); N = 700; X = np.linspace(4, W - 4, N); floor = np.full(N, H - 6.); s = []; under = []
    ix = lambda x: np.clip(((x - 4) / (W - 8) * (N - 1)).astype(int), 0, N - 1); things = scatter(r, v["dropped"], W, H, .16, .42); turn = np.sort(r.uniform(.12, .95, v["dropped"]))[::-1] * H; nxt = 0
    aside = r.normal(0, 9, 2); gap = mask([affinity.translate(g, *aside) for g in things], W, H) if things and not v["settle"] else None; ink2 = dict(red=RED, blue=BLUE).get(v["second"])
    for j in range(260):
        while nxt < len(things) and np.median(floor) < turn[nxt]:
            g = things[nxt]; nxt += 1; q = res(A(g.exterior.coords), .2); lo, hi = np.full(N, 1e3), np.full(N, -1e3); k = ix(q[:, 0]); np.minimum.at(lo, k, q[:, 1]); np.maximum.at(hi, k, q[:, 1]); on = hi > -900
            dy = (floor[on] - hi[on]).min() - .6 if v["settle"] else 0.; floor[on] = np.minimum(floor[on], lo[on] + dy - .6) if v["settle"] else floor[on]
            if v["outlines"] == "drawn": s += [dict(p=A(c.coords) + [0, dy], w=.5) for c in [g.exterior, *g.interiors]]
        if np.percentile(floor, 45) < 12: break
        P = np.vstack([act * [cw, ah] + [x, 0] for x in np.arange(7, W - 5 - cw, cw)]); base = floor if v["settle"] else np.full(N, H - 8 - j * ah * 1.12); u = P[:, 0] / W; y = np.interp(P[:, 0], X, base) / H
        M = (3 + 20 * v["weight"] * 1.1 * m(u, y)) * k0; L = np.minimum(1 + 22 * v["late"] * 1.1 * l(u, y) * k0**.7, .95 * M + 2); o = np.full(len(P), .9 * max(1, k0**.5))
        p = heavyf(P, M, L, o, still=.9, give=130); p[:, 0] = np.clip(p[:, 0], 4, W - 4)
        if v["settle"]:
            k = ix(p[:, 0]); up, lo = np.full(N, 1e3), np.full(N, -1e3); np.minimum.at(up, k, p[:, 1]); np.maximum.at(lo, k, p[:, 1]); z = int(N / W * cw * 1.1); up = minimum_filter1d(np.where(up > 900, -ah, up), z); lo = maximum_filter1d(np.where(lo < -900, 0, lo), z)
            b = gaussian_filter1d(minimum_filter1d(floor - lo, 9), 4 * k0) - .15; floor = b + up
        else: b = base; floor = base - ah
        at = lambda q: q + np.c_[np.zeros(len(q)), np.interp(q[:, 0], X, b)]
        s.append(dict(p=at(p), w=.28 if not ink2 else .4))
        if ink2: q = heavyf(P, M * 1.05 + .1, L, o, still=.9, give=130); q[:, 0] = np.clip(q[:, 0], 4, W - 4); under.append(dict(p=at(q), w=.36, c=ink2))
    if gap is not None:
        free = lambda x, y: gap[np.clip((y * 2).astype(int), 0, gap.shape[0] - 1), np.clip((x * 2).astype(int), 0, gap.shape[1] - 1)] > 0
        s = [{**d, "p": q} for d in s for q in ([d["p"]] if d["w"] == .5 else cut(d["p"], free))]; under = [{**d, "p": q} for d in under for q in cut(d["p"], free)]
    return finish(under + s, W, H), (W, H)

if __name__ == "__main__": cli(generate, PARAMS, "silt", __doc__)
