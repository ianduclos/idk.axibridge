"Layouts, second go: edges that tighten towards one end (r17_free_taut's piece), long concave flanks, points, small nervous stretches."
from r18_swell_plain import *
from r17_free_taut import piece
O.clear()
def pull(P):
    "(x, y, bulge, p): bulge + out for a clockwise outline, p > 0 the bend gathers at the far end, < 0 at the near one"
    P = [tuple(q) + (0,) * (4 - len(q)) for q in P]; out = []
    for (x0, y0, b, p), (x1, y1, _, _) in zip(P, P[1:] + P[:1]):
        a, c = A([x0, y0], float), A([x1, y1], float)
        if abs(b) < 1e-3: out.append(a[None]); continue
        q = piece(4 * np.arctan(b), p, 120); d, e = q[-1] - q[0], c - a; z = complex(*e) / complex(*d); w = (q[:, 0] + 1j * q[:, 1]) * z; out.append(np.c_[w.real, w.imag][:-1] + a)
    return shapely.Polygon(np.vstack(out)).buffer(0)
def nerve(a, b, n, amp, seed):
    "a splintered stretch from a to b: short hard changes of mind"
    r = np.random.default_rng(seed); a, b = A(a, float), A(b, float); u = b - a; v = A([u[1], -u[0]]) / np.hypot(*u); t = np.sort(r.uniform(.06, .94, n)); return [(*(a + u * k + v * amp * s * r.uniform(.35, 1)), r.choice([0, 0, .3, -.35]), 0) for k, s in zip(t, np.resize([1, -1], n))]
@layout
def neck():     # the neck with its two causes: a spike from above and an anvil; the mass goes through and comes out as a blade standing on a splinter
    spike = pull([(196, -60, 0), (430, -60, -.16, 2), (334, 212, 0), (326, 216, -.2, -2.5)]); anvil = pull([(150, 480, -.2, 2), (270, 262, 0), (*[366, 226], .5, 0), (374, 238, -.24, -2), (520, 480, 0)])
    soft = pull([(-60, 120, .1), (120, 70, .3, 1), (236, 150, -.1, 1), (322, 222, 0), (640, 96, 0), (640, 214, -.1, 2), (560, 268, .6), (546, 262, -.09, 1), (516, 392, -.1, -1), (430, 246, -.12, -1), (340, 240, 0), (262, 268, -.1), (214, 330, .42, 1), (70, 408, 0), (-60, 414, 0)])
    sp = pull([(505, 393, 0), (534, 398, -.3), (548, 480, 0), (486, 480, -.2)]); return LY, [spike, anvil, sp, yields(soft, [spike, anvil, sp], 1.8)]
@layout
def drip():     # two jaws; what falls through them hangs by its own thinness and almost reaches a crumb
    a_ = pull([(-60, 268, -.08, 2), (166, 352, 0), *nerve((166, 352), (176, 392), 4, 5, 3), (176, 392, -.2, -2), (262, 640, 0), (-60, 640, 0)]); b_ = pull([(330, -60, 0), (480, -60, 0), (480, 500, 0), (420, 556, -.2, 2), (236, 372, .55), (226, 350, -.26, -2), (352, 130, 0)])
    s = pull([(-60, -60, 0), (232, -60, .2, 2), (318, 150, .05), (222, 352, 0), (226, 400, -.13, 1), (352, 584, 0), (344, 586, .1, -1), (184, 420, 0), (150, 340, 0), (-60, 262, 0)]); c_ = pull([(366, 574, 0), (384, 560, .2), (392, 588, 0), (370, 594, 0)]); return UP, [a_, b_, yields(s, [a_, b_], 2), crop(c_, UP)]
@layout
def driven():     # something dead straight has been driven into a very large soft one; its lips stand up, a flake has jumped off
    sp = pull([(330, -60, 0), (372, -60, 0), (214, 418, 0), (206, 414, 0)]); m = pull([(-60, 330, .1), (96, 262, -.24, 2), (248, 146, 0), (262, 240, 0), (300, 236, 0), (322, 176, -.3, -2.5), (480, 300, 0), (480, 480, .2), (330, 640, 0), (-60, 640, 0)]); fl = pull([(118, 150, -.2, 1), (226, 116, 0), (232, 132, 0), *nerve((232, 132), (150, 206), 5, 7, 5), (150, 206, .1)]); u = pull([(480, 500, -.16), (366, 640, 0), (480, 640, 0)]); return UP, [sp, yields(m, [sp], 2.2), yields(fl, [sp], 2), u]
@layout
def apart():     # two large ones are kept from closing by a pebble; a dead straight sliver uses the slit
    sl = bar((-30, 34), (640, 400), 7, 4); l = pull([(-60, 100, 0), (150, 140, .25, 2), (316, 236, 0), (330, 262, 0), (316, 276, -.2, -2), (150, 440, 0), (110, 480, 0), (-60, 480, 0)]); r = pull([(190, -60, 0), (640, -60, 0), (640, 300, 0), (560, 330, -.22, 2), (372, 262, 0), *nerve((372, 262), (352, 226), 4, 5, 2), (352, 226, -.28, -2.5), (228, 60, 0)]); pb = pull([(336, 262, 0), (352, 250, .35), (368, 276, 0), (346, 284, .3)]); return LY, [sl, yields(l, [sl, pb], 1.8), yields(r, [sl, pb], 1.8), yields(pb, [sl], 1)]
@layout
def under():     # a plate that comes down; the soft one gets out on both sides, differently
    pl = pull([(-60, 120, 0), (470, 214, 0), (478, 230, 0), (440, 236, -.05), (-60, 184, 0)]); so = pull([(-60, 210, 0), (478, 250, 0), (500, 150, -.24, 2), (590, 24, 0), (594, 30, .08), (560, 250, .32, -1), (430, 330, -.2, 1), (250, 292, -.14, 1), (150, 480, 0), (-60, 480, 0)]); top = pull([(80, -60, 0), (420, -60, .1), (360, 60, .4, 1), (240, 160, 0), (180, 146, -.3, -2)]); cr = pull([(236, 330, 0), (262, 322, .2), (270, 352, 0), (232, 360, .3)]); return LY, [pl, yields(so, [pl], 2), yields(top, [pl], 1.5), cr]
@layout
def socket():     # a point enters a socket that is too small for it; behind it the mass piles up
    ho = pull([(330, 480, 0), (352, 330, -.12, 1), (250, 262, 0), (262, 236, 0), (246, 206, -.1), (330, 96, .2), (430, 60, 0), (640, 40, 0), (640, 480, 0)]); ho = ho.difference(pull([(200, 246, 0), (250, 214, -.06, 1), (470, 250, 0), (470, 256, -.06, -1), (250, 262, 0)])); s = pull([(-60, 60, .16), (140, 30, .42, 1), (232, 190, -.2, -2), (462, 252, 0), (462, 254, -.16, 2), (214, 292, .3), (120, 430, 0), (-60, 470, 0)]); w = pull([(250, 130, 0), (300, -60, 0), (330, -60, 0), (262, 140, 0)]); return LY, [ho, w, yields(s, [ho, w], 2)]
if __name__ == "__main__":
    from PIL import Image
    ks = sys.argv[1:] or list(O); n = 3; W = 640; Z = Image.new("RGB", (n * W, -(-len(ks) // n) * 600), "#aaa")
    for i, k in enumerate(ks): size, S = O[k](); im = Image.open(L.plain(k, [crop(s, size) for s in S], T, size)); im.thumbnail((W - 10, 590)); Z.paste(im, (i % n * W, i // n * 600))
    Z.save(L.OUT / T / "work/plain.png")
