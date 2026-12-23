"""q14: the things stay bare. The fill is between them: a skin is stretched from the outline of one to the outline of the next, a thread from every point to a point; each pen pairs the points up differently."""
from r14_solids_things import *
def rim(R, n):
    q = max(echoes(R, [0.], 1.), key=len); q = np.vstack([q, q[:1]]); a = .5 * np.sum(q[:-1, 0] * q[1:, 1] - q[1:, 0] * q[:-1, 1]); q = q if a > 0 else q[::-1]; d = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; t = np.linspace(0, d[-1], n, endpoint=False); return np.c_[np.interp(t, d, q[:, 0]), np.interp(t, d, q[:, 1])]
def q14():
    sz = (420, 594); s = Scene([put(comb(), 62, (118, 96), rotm(.5, .85, -.5)), put(annulus(1, .5, .22), 60, (318, 262), rotm(-.6, .9, 0)), put(wedge(), 66, (112, 486), rotm(-.3, .8, .5))], size=sz); S = []; B = [s.shape(t) for t in range(3)]; T = s.all()
    n = 170; rr = [rim(b, n) for b in B]
    for a, b, off, rev, w, c, cut in ((0, 1, 20, 1, .5, "#C24A2E", 1.), (1, 2, 95, 1, .5, "#2A6C94", 1.), (0, 2, 120, -1, .7, "#E3AE2C", 1.)):
        P, Q = rr[a], np.roll(rr[b][::rev], off, axis=0); ls = []
        for i in range(n):
            t = np.linspace(0, 1, 90)[:, None]; m = (P[i] + Q[i]) / 2 + (0, 0); ls.append(P[i] * (1 - t) + Q[i] * t)
        S += pen(Region(-T.grow(.6).d).cut(ls, step=.6), w, c)
    return relief(S, 3) + s.lines(.7)
if __name__ == "__main__": S = L.crop(q14(), (9, 9, 402, 576)); look("q14", S, size=(420, 594)); look("q14-c", S, size=(420, 594), box=(150, 250, 120, 85))
