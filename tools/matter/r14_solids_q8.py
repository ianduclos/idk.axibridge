"""q8: a face holds what has no business there. The things are windows and screens: a river delta seen from space goes on behind all of them as one picture;
a lightning photograph is projected on every face separately. Both are only told by how the lines crowd (the conserved lines of r13)."""
from r14_solids_things import *
import r13_photo_lib as ph
def q8(a="eo-84833-1985", b="lightning-02"):
    s = Scene([put(slab_hole(), 128, (178, 232), rotm(-.45, .75, .3)), put(cube(.62), 74, (452, 124), rotm(.5, .92, .6)), put(wedge(), 62, (430, 318), rotm(-.7, .85, .3))]); S = []
    A1 = ph.photo(a, (.05, .05, .95, .95), 1200); B1 = ph.photo(b, None, 1000); m = ph.lay(A1, 540, 380, .5); m = np.clip((m.mean() - m) / m.std() + .8, 0, 4); riv = [p + [27, 20] for p in ph.traffic(m, 175, .5, .25, 1.5)]
    B = s.all(); rest = ph.spare(riv, .4, 1.8); S += pen(B.grow(-.8).cut(rest), .4, "#2C6E9B")
    for t, f, a_ in s.faces(700):
        R = s.face(t, f); M = s.frame(t, f); g = np.argwhere(R.d > 0)[:, ::-1] * PX; q = np.linalg.solve(M, g.T).T; lo, hi = q.min(0), q.max(0); w, h = hi - lo; im = B1 if (w > h) == (B1.shape[1] > B1.shape[0]) else B1.T
        m = ph.lay(im, w, h, .5); m = np.clip((m - np.percentile(m, 60)) / (np.percentile(m, 99.5) - np.percentile(m, 60)), 0, 1) ** 1.2; ln = ph.traffic(m, int(h / 2.6), .5, .16, 1.2); ln = ph.spare([(p + lo) @ M.T for p in ln], .7, 1.5)
        S += pen(R.grow(-.8).cut(ln), .7, "#D2452D")
    return S
if __name__ == "__main__": S = q8(); look("q8", S); look("q8-c", S, box=(120, 180, 120, 85))
