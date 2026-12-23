from r17_free_soft import *
from PIL import Image
T = "r17-free"; SC = "/private/tmp/claude-501/s/843255232581/scratchpad/"
def leave(p, rng, step=.5, mean=45., both=False, slow=None):
    s = along(p); t = np.gradient(p, axis=0); t = np.c_[gaussian_filter1d(t[:, 0], 6), gaussian_filter1d(t[:, 1], 6)]; t /= np.hypot(*t.T)[:, None]; out = []
    for u in np.arange(0, s[-1], step):
        u += rng.uniform(-.2, .2); i = min(len(p) - 1, np.searchsorted(s, u)); m = mean * (slow[i] if slow is not None else 1); l = rng.exponential(m) + .6; d = t[i] * (-1 if both and rng.random() < .5 else 1)
        out.append(np.array([p[i], p[i] + d * l]))
    return out
if __name__ == "__main__":
    from between_f import HANDS
    ims = []; rng = np.random.default_rng(2)
    for j, (h, sd, l) in enumerate([("matisse", 14, 2.5), ("ingres", 3, 2.5), ("marden", 5, 2.), ("river_oxbow", 4, 2.5), ("dance_thrusting", 6, 2.), ("hokusai", 2, 2.5), ("aaron", 7, 2.5), ("mime_mantis", 3, 2.), ("ingres", 11, 2.)]):
        p = silk(max(hand(h, sd, l, (90, 70, 414, 280)), key=len), 7); S = [dict(p=q, w=.3, c="#17150F") for q in leave(p, rng)]
        f = look(f"t1{j}", crop(S, (12, 12, 570, 396)), T); im = Image.open(f); im.thumbnail((800, 800)); ims.append(im)
    Z = Image.new("RGB", (2420, 1720), "#888"); [Z.paste(im, (i % 3 * 810, i // 3 * 575)) for i, im in enumerate(ims)]; Z.save(SC + "c.jpg")
