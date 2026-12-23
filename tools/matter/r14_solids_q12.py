"""q12: there is one fill, and it isn't on the things: it is a field lying on the sheet, and the things stand half in it. Every face is a piece of bad glass and shows the field shifted, turned, enlarged. Outside the field a thing is only its contour."""
from r14_solids_things import *
def q12():
    s = Scene([put(slab_hole(), 96, (196, 142), rotm(-.4, .8, .4)), put(cube(.66), 72, (398, 250), rotm(.6, .9, .5)), put(annulus(1, .5, .3), 44, (520, 92), rotm(.5, .95, 0)), put(wedge(), 46, (96, 340), rotm(.5, .8, .2))]); S = []
    F = Region.shape([(60, 176), (556, 82), (578, 290), (78, 372)]); T = s.all()
    fam = [("y", rows((0, 0, W, H), A([[0, 0], [1, 0]]), 6, 1, 11, -11), 5., "#F3CB45"), ("b", rows((0, 0, W, H), ACTS["latch"], 9, 6.5, 8.6, -11), .5, "#1F4F86"), ("r", rows((0, 0, W, H), A([[0, 0], [1, 0]]), 6, 1, 7.3, 62), .7, "#CE4A33")]
    smooth = lambda ps: [np.c_[gaussian_filter1d(q[:, 0], 1.4, mode="nearest"), gaussian_filter1d(q[:, 1], 1.4, mode="nearest")] for q in (resample(p, .5) for p in ps)]
    fam[1] = ("b", smooth(fam[1][1]), .5, fam[1][3]); fc = s.faces(60); r = rg(12)
    par = {(t, f): (r.normal() * 38, r.uniform(-14, 14, 2), r.choice([.6, 1.5, 2.1, .8])) for t, f, a in fc}
    for n, ps, w, c in fam:
        if n != "r": S += pen((F - T.grow(.8 + w / 2)).grow(-w / 2).cut(ps, step=.4), w, c)
        for t, f, a in fc:
            ang, d, k = par[t, f]; R = (s.face(t, f) & F).grow(-w / 2 - .2)
            if R.area < 15 or (n == "r" and (t + f) % 2): continue
            x0, y0, x1, y1 = R.bbox(); m = A([(x0 + x1) / 2, (y0 + y1) / 2]); M = rot2(ang + (24 if n == "b" else 0)) * k; rad = np.hypot(x1 - x0, y1 - y0) / 2; q = []
            for p in ps:
                z = (p - m) @ M.T; near = np.hypot(*z.T) < rad + 25
                if near.any() or len(p) < 8: q.append(z + m + d)
            S += pen(R.cut(q, step=.4), w, c)
    return S + s.lines(.5)
if __name__ == "__main__": S = L.crop(q12(), (9, 9, 576, 402)); look("q12", S); look("q12-c", S, box=(330, 200, 120, 85))
