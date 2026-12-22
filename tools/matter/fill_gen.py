"""FILL, inheritance. A sheet of one repeated act. Every mark averages what came out at its left with what the hand
had to do in the row above, and a springy hand draws it. The act, the rake and the hidden things come from the seed.

    .local/gesture/.venv/bin/python tools/matter/fill_gen.py --seed 1 --count 12 --set silence=0.6
"""
from fill_kit import *

PARAMS = dict(
    corners=dict(default=5, min=3, max=9, say="How many corners the invented act has."),
    across=dict(default=24, min=4, max=40, log=True, say="Marks in a row: few and enormous, or many and small."),
    crowding=dict(default=1.2, min=.7, max=2.6, say="How far rows lie over each other."),
    spring=dict(default=.15, min=.06, max=.3, say="How stiff the hand is; loose hands overshoot in long limbs."),
    memory=dict(default=.5, min=.25, max=.75, say="Low: marks obey the row above. High: marks obey their left neighbour."),
    licence=dict(default=.9, min=.15, max=1.6, say="How far a mark may stray from the act before it is pulled back."),
    unrest=dict(default=.5, min=0., max=1., say="How unevenly that licence is spread over the sheet."),
    nibs=dict(default=3, min=1, max=9, say="Pens held together in one rake that turns late."),
    silence=dict(default=0., min=0., max=1., say="Above 0, a stretch is drawn only where it differs from the row above."),
    buried=dict(default=1, min=0, max=4, say="Things lying under the sheet that the pens slide off."),
    wander=dict(default=1., min=0., max=1., say="How far the seed may move every parameter you didn't set."))

@njit(cache=True)
def rub(I, G, H, k, slip, keep):
    p = I[0].copy(); u = np.zeros(2); o = np.empty_like(I); a, b = G.shape
    for i in range(len(I)):
        r = min(max(int(p[1] * 2), 0), a - 1); c = min(max(int(p[0] * 2), 0), b - 1)
        u[0] = keep * u[0] + k * (I[i, 0] - p[0]) - slip * H[r, c]; u[1] = keep * u[1] + k * (I[i, 1] - p[1]) - slip * G[r, c]; p += u; o[i] = p
    return o

def generate(seed, **params):
    v = resolve(seed, PARAMS, params); r = rg([seed, 1]); W, H = [(218, 300), (300, 218), (218, 300), (240, 240)][r.integers(4)]
    if "silence" not in params: v["silence"] = max(0., v["silence"] * 2 - 1)   # half of all seeds say everything
    nx = max(3, v["across"]); cw = (W - 18) / nx; ah = cw * r.uniform(.7, 1.05); ch = ah * 1.25 / v["crowding"]; ny = int((H - 16 - ah) / ch) + 1; n = 90 if nx > 8 else 180
    act = invent(r, v["corners"]); ink = np.hypot(*np.diff(act, axis=0).T).sum() * .24 / ch
    if "nibs" not in params: v["nibs"] = max(1, min(v["nibs"], int(.8 / ink)))   # no more pens than the sheet can take
    act = even(act, n); f = nz(seed + 1000, 5, r.uniform(1.5, 5)); cap = lambda i, j: max(.08, v["licence"] * (1 + 1.3 * v["unrest"] * f(i / nx, j / ny)))
    w = v["spring"] * 90 / n; Q, E = kin(lambda i, j: act, nx, ny, w=w, z=r.uniform(.22, .45), left=v["memory"], cap=cap, n=n)
    off = np.sort(r.normal(0, 1, v["nibs"])); off = (off - off.mean()) * cw * r.uniform(.07, .16) if v["nibs"] > 1 else A([0.]); lag, tilt = r.uniform(.015, .06), r.uniform(-.2, 1.6)
    d = mask(scatter(r, v["buried"], W, H), W, H); h = 1 / (1 + np.exp(np.clip(d / r.uniform(.7, 2.), -30, 30))); G, K = (np.ascontiguousarray(g) for g in np.gradient(h, .5)); slip = r.uniform(1.6, 2.6)
    pen = .3 if v["nibs"] == 1 else .24; s = []; x0 = 9; y0 = 8 + 1.05 * ah
    if v["silence"] > 0:
        C = np.stack([[np.convolve(np.hypot(*(E[j, i] - (E[j - 1, i] if j else 0 * act)).T), np.ones(9) / 9, "same") for i in range(nx)] for j in range(ny)]) * (1 + .08 * np.arange(ny))[:, None, None]
        bar = np.quantile(C[1:], .2 + .68 * v["silence"])   # change is judged against how much change there is
    for j in range(ny):
        P = np.vstack([E[j, i] for i in range(nx)]); on = np.ones(len(P), bool)
        if v["silence"] > 0:
            on = C[j].ravel() > bar
        p = P * [cw, ah] + np.c_[np.repeat(np.arange(nx), n) * cw + x0, np.full(len(P), y0 + ch * j)]; p = sprung(np.ascontiguousarray(p), .5, .6); c = np.flatnonzero(np.diff(on.astype(int))) + 1
        for z in (rake(p, off, lag, tilt=tilt) if len(off) > 1 else [p]):
            for q, a in zip(np.split(z, c), np.split(on, c)):
                if a[0] and len(q) > 4: s.append(dict(p=rub(res(q, .25), G, K, .2, slip, .62) if v["buried"] else q, w=pen))
    return finish(s, W, H), (W, H)

if __name__ == "__main__": cli(generate, PARAMS, "gen", __doc__)
