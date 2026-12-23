"""Q1: no line moves sideways. Only the breaks know the hidden drawing."""
from r14_fields_lib import *
def a01():
    "Straight rows, three pens side by side, none of them bent. The breaks alone are shifted by a hidden rope, each pen's by another amount; so the drawing exists only in where the pens lift."
    F = Field(0., 1.65); W, H = 594, 420
    Z = old("rope/h-scale-1", (40, 20, 520, 380)); w = weather(3, W, H, 45); f = melt(Z, W, H, 9, 3, 30, lambda z: (z[:, 0] - 150) / 330 + .3 * w.at(z)); b = F.at(f); v = F.at(w.at)
    S = []
    for c, o, k, d in (("#D0A215", -.5, 3.2, .62), ("#D14D41", 0., -2.2, .6), ("#205EA6", .5, 1.1, .5)):
        S += F.lay(c, .5, o, F.clock(F.s / 9 + .16 * F.j * 0 + k * b + .9 * v, d + .25 * v))
    return S
if __name__ == "__main__":
    S = a01(); show("q1", S, boxes=[(80, 40, 120, 85), (330, 200, 120, 85)])
