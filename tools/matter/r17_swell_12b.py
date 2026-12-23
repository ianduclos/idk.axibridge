"Only so much paper: width times depth stays the same."
from r17_swell_12 import *
from r17_swell_8 import weight
def go(nm, h, sd, box, turn, seed, size, hi, lo, c, w, pitch, ang, pw=.8, flip=(1, 1), soft=40, boxes=(), n=32):
    p = silk(fit([hand(h, sd, 1.3, (0, 0, 100, 100))[0] * A(flip)], box, turn)[0], 4); r = weight(p, lo, hi, seed, soft=soft, ends=70); d = 1.08 * (np.maximum(r, lo) / lo) ** -pw
    S = notice(p, r, d, rows((11, 11, size[0] - 22, size[1] - 22), pitch, w, c, ang), n); show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    go("q12b", "dance_levitation", 4, (-70, -30, 560, 660), 0, 2, UP, 62, 2.2, "#205EA6", .5, .72, .25, .62, boxes=[(60, 200, 90, 90), (200, 40, 90, 90)])
    go("q12c", "mime_dragon", 5, (-40, -40, 680, 520), 0, 5, L.A2, 62, 2.2, "#205EA6", .5, .72, .25, .62, boxes=[(60, 200, 90, 90), (300, 200, 90, 90)])
