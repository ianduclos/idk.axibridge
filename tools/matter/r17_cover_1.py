"One plain black thing hides an older drawing nearly whole. A slit lets a piece of it out."
from r17_cover_lib import *
STAND = (420, 594); K, RD, PK, BT = "#100F0F", "#C03E35", "#F0A898", "#F2D06B"
def a():
    big = blob([(70, 60), (215, 28), (345, 85), (372, 215), (300, 300), (318, 395), (392, 470), (330, 556), (215, 540), (182, 440), (130, 372), (52, 330), (38, 190)])
    s = curve([(252, 78), (180, 135), (150, 215), (212, 285), (238, 360), (222, 432), (262, 500)]); slit = body(s, prof(s, [(0, .3), (.18, 1.2), (.42, 17), (.58, 5), (.8, 1.1), (.93, 7), (1, .3)]))
    old = [silk(hand("matisse", 14, 4., (24, 60, 370, 480))[0], 5), silk(hand("dance_thrusting", 9, 4., (30, 150, 350, 330))[0], 4)]
    cover = big.difference(slit); S = fat(cover, 3., .7, K, .35)
    S += solid(slit.buffer(-.9), 1., PK, 1.2)
    for q in old: S += cutline(q, cover, 1.5, RD, gap=.3)
    return S
if __name__ == "__main__":
    go("1a", a(), STAND, [(130, 150, 90, 110), (200, 420, 90, 110)])
