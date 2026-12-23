"Fat daubs under a net of hairs."
from r17_cover_t3 import *
def a(size=(420, 594), C=("#E3CDA8", "#D29A8C", "#94606F", "#7E98A4", "#4C3547"), sd=0):
    M = Mat(size, 12.); x, y = M.x, M.y; low, mid, fine = M.fract(110, 103 + sd, 3), M.fract(30, 113 + sd, 3), M.fract(5, 123, 3); W = Wall(M); wide = M.fract(140, 163 + sd, 2)
    stain = sig((1.15 * low + .55 * mid - .55 + .5 * np.exp(-(((x - 270) / 90) ** 2 + ((y - 380) / 120) ** 2))) / .22); rose = sig((-.9 * low + .8 * wide + .5 * mid + .1) / .5); cold = sig((wide + .4 * mid - .5) / .4)
    W.paint(.5 + .2 * mid, M.curl(80, 5), 5., C[0], (10, 60), .4)
    W.paint(.75 * rose + .1 * mid, M.curl(34, 7), 3., C[1], (6, 34), .8)
    W.paint(.95 * stain * (.7 + .35 * fine), M.curl(26, 8) + .6, 3., C[2], (3, 20), .9)
    W.paint(.75 * stain * sig((stain * 1.3 + .8 * mid - 1.4) / .2), M.curl(18, 9), 1., C[4], (4, 20), 1.1)
    f = M.noise(75, 200 + sd) + .22 * M.noise(24, 201); gy, gx = np.gradient(f); wipe = np.arctan2(gx, -gy); fold = sig((M.fract(60, 210, 2) + .7 * streaks(f * 60, x * 0 + y * .02, 5, 40, 2)) / .5); hole = sig((M.fract(44, 220 + sd, 3) + .95) / .16)
    W.paint(hole * (.16 + .5 * fold) * (1 - .75 * stain), wipe, .3, C[3], (30, 150), .12)
    W.paint(hole * (.14 + .5 * fold) * stain, wipe + .1, .3, C[4], (16, 90), .16)
    W.paint(hole * .34 * sig((fine + cold - .6) / .3), wipe + 1.35, .3, C[3], (10, 50), .3)
    return crop(W.draw(260000), (10, 10, M.W - 20, M.Hh - 20))
if __name__ == "__main__" and "a" in sys.argv: go("t5a", a(), (420, 594), [(230, 330, 60, 45), (90, 120, 60, 45), (280, 80, 60, 45)])
