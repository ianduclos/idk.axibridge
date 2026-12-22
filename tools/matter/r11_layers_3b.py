from r11_layers_3 import *
W, H = 760, 560
def coded(pb, amp, warp_seed, hands, n0=0):
    n = int(H / pb) + 1; w = noise(W, H, 130, warp_seed); out = []
    for c, h, sd, f, box in hands:
        z = hand(h, sd, 2.4, box); fat = [res(q, 1.) + [dx, 0] for q in z for dx in np.arange(-f, f + .1, .75)]; out += pen(squash(fat, H, pb, n), c, .5)
    return out, w
full = (14, 14, W - 28, H - 28)
# the first, whole and closed
o, w = coded(8., .9, 3, [(YELLOW, "matisse", 4, 7, (40, 50, W - 80, H - 100)), (RED, "dance_thrusting", 9, 5, (40, 50, W - 80, H - 100)), (BLUE, "river_oxbow", 3, 5, (40, 50, W - 80, H - 100))])
o += pen(blind(W, H, 8 * (1 + 8 / H), 1.1, .8, lambda q: .9 * w.at(q)), INK, .8); put("q03-read-through-slits", trim(o, W, H, 12), (W, H), "Every 8 mm band holds the whole drawing pressed flat. The black sheet has a slit in each band and reads it back at full size.", (300, 200, 90, 70), pb=8., slit=1.1)
# the second: the reader is a body lying on the code, and outside it the code is bare
pb = 7.; box = lambda a, b, c, d: (a * W, b * H, c * W, d * H)
o, w = coded(pb, 0, 8, [(YELLOW, "marden", 5, 9, box(.03, .04, .9, .9)), (RED, "hokusai", 7, 6, box(.1, .06, .88, .88)), (CYAN, "mime_mantis", 9, 4, box(.02, .05, .95, .9))])
B0 = Wire(hand("matisse", 11, 1.6, box(.12, .14, .76, .72))); L = noise(W, H, 70, 21)
inside = lambda q: B0.near(q)[0] < 62 + 26 * L.at(q)
o += keep(pen(blind(W, H, pb * (1 + 1.6 * pb / H), 1.2, .8, lambda q: 2.2 * w.at(q)), INK, .8), inside, 3)
put("q03b-reader-on-the-code", trim(o, W, H, 12), (W, H), "Outside, the bare code: one drawing pressed flat eighty times. Inside the black body, slits read it back, large and bent.", (330, 180, 130, 100), pb=pb)
