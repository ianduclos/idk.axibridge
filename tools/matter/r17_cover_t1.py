"Four paints over each other, each with its own mark, and a blade that takes them off again."
from r17_cover_paint import *
OCH, RUST, PLUM, SLATE = "#D7A548", "#B4502F", "#6B2B4C", "#3C586E"
def a():
    M = Mat(); r = np.random.default_rng(2)
    # where the paint is: taped off hard at the left and along one slope, dragged out elsewhere
    mass = Polygon([(38, 70), (250, 34), (268, 96), (430, 60), (548, 190), (470, 362), (330, 330), (300, 392), (92, 380)]); on = M.inside(mass, 1.2 + 0) 
    crust = M.fract(7, 10, 4, .75); depth = np.full(M.x.shape, -.25) + .12 * M.fract(60, 30, 3)
    for pts, wide, deep, sd in (([(60, 330), (180, 250), (330, 214), (560, 236)], 46, 1.05, 1), ([(210, 20), (236, 130), (226, 250), (262, 420)], 22, .7, 2), ([(560, 96), (440, 130), (360, 180), (330, 300)], 30, .85, 3)):
        u, v, a_ = M.path(pts); g = streaks(u, v, 40 + sd, 70, .9); end = u.max(); prof_ = sig((wide - np.abs(v)) / .9) * sig((u - 8) / 1.5) * sig((end - 40 - u + 22 * g) / 6)
        depth = np.maximum(depth, prof_ * (deep + .26 * g + .1 * streaks(u, v, 60 + sd, 14, 3)))
    def left(e, soft=.09, k=.2): return sig((e - depth + k * -crust * .5) / soft)
    lo = M.fract(80, 50, 3)
    S = lay(on * (.62 + .1 * lo).clip(.2, 1), M.curl(60, 5) , 1., OCH, 120000, (8, 40), .5, 1)
    S += lay(on * left(.78) * (.8 + .18 * M.fract(18, 60)).clip(.1, 1.2), M.curl(14, 7), .5, RUST, 400000, (3, 22), .9, 2)
    S += lay(on * left(.5) * (.75 + .3 * M.noise(3, 70)).clip(0, 1.2), .9 + .5 * M.noise(40, 8), .7, PLUM, 300000, (2, 9), .5, 3)
    S += lay(on * left(.22) * (.6 + .25 * M.fract(30, 80)).clip(0, 1.1), M.curl(90, 9) + 1.2, .3, SLATE, 700000, (3, 16), .4, 4)
    return crop(S, (10, 10, 574, 400))
if __name__ == "__main__":
    import time; t = time.time()
    if "a" in sys.argv: S = a(); print(len(S), time.time() - t); crops("t1a", S, L.A2, [(200, 190, 60, 45), (330, 190, 60, 45), (90, 90, 60, 45)])
