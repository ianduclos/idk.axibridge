"""Q3. Band moire: every 8 mm band holds the whole drawing squashed flat; a black sheet with thin slits reads it back at full size."""
from r11_layers_lib import *
def squash(Z, H, p, n, y0=0.):
    "Drawing Z (H tall) pressed into n bands of height p."
    out = []
    for k in range(n): out += [res(np.c_[q[:, 0], y0 + (k + q[:, 1] / H) * p], .8) for q in Z]
    return out
def blind(W, H, p, slit, nib, shift):
    "Black bands with a slit in each; shift(xy) in mm moves the slit up or down."
    out = []; k = int(np.ceil((p - slit) / (nib * .92))); x = np.arange(0, W + .1, 1.)
    for j in range(-3, int(H / p) + 4):
        for i in range(k):
            y = j * p + slit / 2 + nib / 2 + i * (p - slit - nib) / (k - 1); q = np.c_[x, np.full(len(x), y)]; out.append(q + np.c_[0 * x, shift(np.c_[x, np.full(len(x), j * p)])])
    return out
if __name__ == "__main__":
    W, H = 760, 560; pb = 8.; n = int(H / pb) + 1; pr = pb * (1 + pb / H); w = noise(W, H, 130, 3); out = []
    for c, h, sd, f in ((YELLOW, "matisse", 4, 7), (RED, "dance_thrusting", 9, 5), (BLUE, "river_oxbow", 3, 5)):
        z = hand(h, sd, 2.2, (40, 50, W - 80, H - 100)); fat = []
        for q in z:
            q = res(q, 1.); fat += [q + [dx, 0] for dx in np.arange(-f, f + .1, .75)]
        out += pen(squash(fat, H, pb, n), c, .5)
    b = blind(W, H, pr, 1.1, .8, lambda q: .9 * w.at(q)); out += pen(b, INK, .8)
    out = trim(out, W, H, 12); look("q03", out, (W, H), px=1900); look("q03c", out, (W, H), (300, 200, 90, 70))
