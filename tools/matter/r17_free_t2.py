"""Tangents with a chosen depth: at distance h from the hand the ink is about D / sqrt(h), up to a depth that swells along the hand."""
from r17_free_t1 import *
def frame(p, soft=4.):
    q = silk(p, soft); d = along(q)[-1] / (len(q) - 1); t = np.unwrap(np.arctan2(*np.gradient(q, axis=0).T[::-1])); k = gaussian_filter1d(np.gradient(t) / d, 5 / d); return q, t, k, d
def flying(q, t, k, d, W, D, pen, rng, back=.0, longest=170., Rmax=900.):
    "W: depth in mm at every point (0 none). Returns straight strokes, each touching q."
    R = np.minimum(1 / np.maximum(np.abs(k), 1e-6), Rmax); ds = pen * np.sqrt(R / 2) / np.maximum(D, 1e-3); u = np.cumsum(d / ds); n = np.searchsorted(u, np.arange(rng.random(), u[-1])); out = []
    for i in n:
        i = min(i, len(q) - 1)
        if W[i] < .15: continue
        # depth reached: many shallow, few deep; lower-order start so that the touching line isn't inked over and over
        h = W[i] * rng.beta(1.0, 1.9); l = min(longest, np.sqrt(2 * R[i] * h)); l0 = min(l * .5, np.sqrt(2 * R[i] * .12) * rng.uniform(0, 1.4)); a = t[i] + (np.pi if rng.random() < back else 0); v = A([np.cos(a), np.sin(a)])
        if l - l0 > .8: out.append(A([q[i] + v * l0, q[i] + v * l]))
    return out
if __name__ == "__main__":
    rng = np.random.default_rng(3); ims = []
    p = max(hand("dance_thrusting", 6, 2., (90, 70, 414, 280)), key=len); p = fit([p], (-40, -30, 640, 470))[0]
    q, t, k, d = frame(p, 9)
    for j, (lo, hi, how) in enumerate([(.5, 60, "bend"), (.5, 60, "run"), (2, 45, "breath"), (1, 60, "lean")]):
        W = swell(q, lo, hi, how, soft=30, ends=80, seed=4); S = [dict(p=z, w=.3, c="#17150F") for z in flying(q, t, k, d, W, .9, .3, rng)]
        f = look(f"t2{j}", crop(S, (12, 12, 570, 396)), T); im = Image.open(f); im.thumbnail((1100, 1100)); ims.append(im)
    Z = Image.new("RGB", (2210, 1570), "#888"); [Z.paste(im, (i % 2 * 1110, i // 2 * 790)) for i, im in enumerate(ims)]; Z.save(SC + "c.jpg")
