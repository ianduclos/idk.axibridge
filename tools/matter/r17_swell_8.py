"Soft where the hand was unsure."
from r17_swell_lib import *
import sys
def weight(p, lo, hi, seed, soft=40, ends=60, mix=.55):
    a = swell(calm(p, 8), 0, 1, "run", soft, 0); b = swell(p, 0, 1, "breath", soft, 0, seed); return swell(p, lo, hi, a * (1 - mix + mix * b * 1.6), 6, ends)
def go(nm, h, sd, ln, box, turn, seed, size, ang, hi, mem=((1, 14), (10, 40)), cols=("#879A39", "#5E409D"), boxes=(), pitch=.62, w=.5, flip=False, **k):
    p = fit(hand(h, sd, ln, (0, 0, 100, 100)), box, turn)[0]
    if flip: p = p * [-1, 1] + [size[0], 0]
    p = silk(p, 3); r = weight(p, .45, hi, seed, **k); B = (11, 11, size[0] - 22, size[1] - 22); S = []
    for (a, b), c in zip(mem, cols): S += doubt(p, r, B, pitch, w, c, ang, a, b)
    show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    go("q8a", "mime_dragon", 4, 1.3, (-90, 40, 560, 560), .1, 4, UP, .16, 30, boxes=[(100, 150, 100, 100), (180, 300, 100, 100)])
    go("q8b", "dance_levitation", 4, 1.3, (30, -30, 560, 470), .5, 2, L.A2, -.2, 34, boxes=[(100, 100, 100, 100), (400, 200, 100, 100)])
    WHY = "Every row remembers the line a little differently. The edge is a razor where the hand was sure and comes apart, into the two colours that make the black, where it turned."
    if len(sys.argv) > 1: L.save("a03-doubt-in-the-turns", go("q8a", "mime_dragon", 4, 1.3, (-90, 40, 560, 560), .1, 4, UP, .16, 30), WHY, T, UP) # remembers the line a little differently. The edge is a razor where the hand was sure and comes apart, into the two colours that make the black, where it turned.", T)
