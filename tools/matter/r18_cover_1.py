"A point, a slab, a chip between them; and a stretched skin that is over the straight edge and under it."
from r18_cover_body import *
PENS = (("#B7A6BE", 2.), ("#5C978C", 1.), ("#98404F", .7), ("#2B3454", .7))
def a():
    size, P = Y.q2(); wedge, slab, skin, chip = range(4); P[skin] = Y.taut((190, 50, -.1), (500, 150, -.14), (374, 379, -.06))
    B = Body(size, P, [[(40, 300, 0., 60)], [(560, 262, -1., 70), (20, 40, 0., 60)], [(500, 150, 0., 26)], []], 100); x, y = B.M.x, B.M.y
    B.above(slab, skin, sig((x - 318 + 8 * B.f(skin)["mid"]) / 16))
    # wedge: old, dark, scraped once along its slope
    f = B.f(wedge); u, v, ba = B.M.path([(80, 128), (240, 268), (420, 424)]); g = streaks(u, v, 95, 110, 1.3); bl = sig((v - 16 + 7 * g) / 5) * sig((64 + 5 * f["mid"] - v) / 3) * np.clip(.7 + .35 * g, 0, 1.3); t = sig((f["low"] + .7 * f["mid"]) / .45); a0 = mix(f["a"], ba, np.clip(bl, 0, .9))
    B.lay(wedge, 0, .55 + .15 * f["mid"], a0, (16, 90), .3); B.lay(wedge, 1, (.2 + .55 * (1 - t)) * (1 - .6 * bl), a0 + .4, (6, 30), .5); B.lay(wedge, 3, (.3 + .6 * t * (.5 + .5 * sig(f["rub"] / .4))) * (1 - .95 * bl).clip(0) + .5 * B.lip(wedge), a0 - .4, (5, 26), .4); B.lay(wedge, 2, .5 * sig((f["wide"] + f["mid"] - .7) / .3) * (1 - .6 * bl) + .16 * bl, a0 + .9, (4, 18), .6)
    # slab: large, pale, slow; long strokes along the straight edge, verdigris drawn through it in one direction, hardly any wine
    f = B.f(slab); e = np.arctan2(214 - 86, 590 - 10); a0 = e + .1 * f["warp"]; pu, pv, _ = B.M.path([(-60, 60), (660, 219)]); g = streaks(pu, pv, 61, 190, 2.2); g2 = streaks(pu, pv, 67, 60, 7); w = sig((.8 * g + 1.1 * g2 + .5 * f["mid"] + (x - 380) / 210 - .35) / .4); worn = sig((g2 + .8 * f["low"] - .9) / .25)
    B.lay(slab, 0, (.86 + .16 * f["mid"]) * (1 - .75 * worn), a0, (50, 190), .08); B.lay(slab, 1, .03 + .74 * w, a0 + .05, (20, 110), .16); B.lay(slab, 2, .55 * sig((g + .6 * f["mid"] - 1.75) / .14) * (1 - w) + .3 * worn * sig(f["rub"] / .3), a0 - .12, (9, 50), .2); B.lay(slab, 3, .5 * sig((g2 + .5 * g + (x - 470) / 90 - 1.) / .25) + .3 * B.lip(slab), a0, (14, 70), .14)
    # skin: threads run to its three points; wine, dark where it is narrow
    B.needle(skin, [(374, 379), (190, 50), (500, 150)], 46, .22); f = B.f(skin); th = B.pull(skin, [(190, 50), (500, 150), (374, 379)]); deep = sig((y - 235 + 26 * f["mid"]) / 34); s_ = sig(f["rub"] / .35)
    B.lay(skin, 2, .62 + .2 * f["mid"] + .12 * f["fine"], th, (10, 60), .16); B.lay(skin, 3, .7 * deep * (.5 + .5 * s_) + .45 * B.lip(skin), th + .06, (8, 44), .14); B.lay(skin, 0, .4 * (1 - deep), th - .1, (20, 80), .2); B.lay(skin, 1, .4 * sig((f["low"] + .5 * f["mid"] - .3) / .3) * (1 - deep), th + .5, (4, 16), .5)
    B.lay(chip, 3, .95, .9, (3, 9), .5); B.lay(chip, 2, .6, -.4, (3, 9), .6)
    return B.draw(PENS), size
if __name__ == "__main__" and "a" in sys.argv: S, z = a(); look("1a", S, z, [(290, 130), (120, 180), (330, 300)])
