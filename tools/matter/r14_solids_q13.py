"""q13: the thing doesn't keep still. It topples across the sheet and every pen caught it at another moment; each filled the faces it saw, in the directions it saw them. Where two moments overlap the ink mixes."""
from r14_solids_things import *
def q13():
    n = stair(); sol = Solid(n, 1.6, 170); sol.crz = sol.creases(); S = []; P = paper()
    pens = [("#F2C230", 5., 5.0), ("#F08F8F", 3., 5.6), ("#6DAFE0", 3., 4.2), ("#3D8A5F", 1., 2.6), ("#8A2F6B", .7, 2.2), (K, .4, 2.0)]; at = [(86, 92), (166, 104), (252, 142), (334, 206), (404, 286), (492, 330)]; tilt = np.array([0, .34, .82, 1.45, 2.2, 3.05])
    for (c, w, gap), xy, a in zip(pens, at, tilt):
        s = Scene([put(sol, 66, xy, rotm(a) @ rotm(-.4, .85, .5))])
        for k, (t, f, ar) in enumerate(s.faces(40)):
            M = s.frame(t, f); ang = np.degrees(np.arctan2(M[1, k % 2], M[0, k % 2])); R = s.face(t, f) & P
            S += pen(marker(R, w, ang, over=1 - gap / w, inset=w * .55), w, c)
    return S
if __name__ == "__main__": S = L.crop(q13(), (9, 9, 576, 402)); look("q13", S); look("q13-c", S, box=(280, 160, 120, 85))
