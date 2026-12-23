"The hand is sure, the closings are guesses: every row aims at its own far point."
from r17_swell_20 import *
def guess(p, hair, tails, spread, pens, size, n=16, seed=1):
    B = (9, 9, size[0] - 18, size[1] - 18); g = body(p, hair, 1.2); r = np.random.default_rng(seed); f = np.argsort(np.argsort(bits(n))) / (n - 1) - .5; S = []
    for (c, w, pitch, ang), t, sp in zip(pens, tails, spread):
        R = rows(B, pitch, w, c, ang); t = A(t, float); v = r.normal(size=t.shape); v /= np.hypot(*v.T)[:, None]
        for j in range(n): S += outside(inside(R[j::n], closed(p, t + v * sp * f[j])), g)
    return S
PAL = [("#DDB892", .7, .98, .3), ("#C4615A", .7, .98, .3), ("#4F8A8B", .7, .98, .3)]
if __name__ == "__main__":
    from PIL import Image
    hs = [("matisse", 6, 0, 21), ("dancer_amber", 11, 1.9, 22), ("dance_levitation", 5, .4, 27), ("mime_mantis", 5, 1.2, 24)]; Z = Image.new("RGB", (2010, 1430), "#888")
    for i, (h, sd, tu, ds) in enumerate(hs):
        size = L.A2; p = silk(fit([hand(h, sd, 1.4, (0, 0, 100, 100))[0]], (-120, -130, 860, 680), tu)[0], 3); r = swell(p, .1, .5, "breath", 40, 0, i)
        f = L.look(f"e{i}", guess(p, r, dice(ds, size), (260, 160, 320), PAL, size), T, size); a = Image.open(f); a.thumbnail((1000, 710)); Z.paste(a, (i % 2 * 1005, i // 2 * 715))
    Z.save(L.OUT / T / "work/sheet.jpg")
