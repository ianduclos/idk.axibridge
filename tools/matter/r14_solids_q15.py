"""q15: two companies stand on the same spots. The contours belong to one, the fills to the other, and neither was told. What you see is always both."""
from r14_solids_things import *
from r14_solids_q5 import tank
def q15():
    r = rg(2); a = Scene([put(bite(), 92, (176, 250), rotm(-.4, .85, .7)), put(plank(), 104, (400, 104), rotm(.3, .8, .5)), put(annulus(1, .5, .3), 60, (478, 300), rotm(.7, .9, 0))])
    b = Scene([put(annulus(1, .45, .25), 104, (190, 226), rotm(-.9, .8, 0)), put(comb(), 86, (398, 128), rotm(-.5, .85, .2)), put(stair(), 60, (462, 306), rotm(2.0, .85, .5))]); S = []
    n = nz(9, 6, 6.); w1 = lambda x, y: np.clip(.35 + n(x / W, y / H) * .8, 0, 1.1); w2 = lambda x, y: np.clip(.35 + n(y / H + 2, x / W) * .8, 0, 1.1)
    M = {}
    for t, f, ar in b.faces(120):
        R = b.face(t, f); k = (t * 2 + f) % 4
        if ar > 2500: S += pen(marker(R.grow(-.5), 5., 25 + 50 * k), 5., ("#F5B9A9", "#F3CF55", "#A9CFE6")[t])
        x0, y0, x1, y1 = R.bbox()
        if ar > 2500: S += pen(R.grow(-.6).cut(silt(x0 - 6, x1 + 6, y0 - 8, y1 + 4, ACTS[("crook", "key", "chair", "latch")[k]], 5.4, 4.2, w1, w2)), .5, ("#8E2C3A", "#1F6E54", "#27408B")[t])
        else: S += pen(R.grow(-.5).cut(rows(R.bbox(), A([[0, 0], [1, 0]]), 5, 1, 1.5, 40 * k)), .5, ("#8E2C3A", "#1F6E54", "#27408B")[t])
    return S + a.lines(1.)
if __name__ == "__main__": S = L.crop(q15(), (9, 9, 576, 402)); look("q15", S); look("q15-c", S, box=(120, 170, 120, 85))
