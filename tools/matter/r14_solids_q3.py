"""q3: honey is poured over the things from above. Every face has its own speed, so the thread coils differently on each; under the thing it goes on falling a while.
No contour: only the threads know the thing."""
from r14_solids_things import *
RED, BLU, OCH = "#C0392B", "#2F6FB0", "#E9B93A"
def q3():
    s = Scene([put(bite(), 92, (208, 170), rotm(.6, .85, .5)), put(annulus(1, .5, .22), 62, (330, 235), rotm(-.6, .9, 0)), put(plank(), 60, (468, 96), rotm(.35, .9, .4))]); r = rg(3); S = []
    fc = {}; sp = [.24, .62, .4, .8, .3, .5]
    for k, (t, f, a) in enumerate(s.faces(150)): fc[1000 * t + f] = sp[(k * 1 + t) % 6]
    V = np.full(s.front.shape, .88)
    for q, v in fc.items(): V[s.front == q] = v
    def speed(x, y): return V[np.clip((y / PX).astype(int), 0, V.shape[0] - 1), np.clip((x / PX).astype(int), 0, V.shape[1] - 1)]
    B = s.all(); m = B.d > 0
    for (gap, w, c, Rc, ph, tail, ang) in [(5.2, .5, BLU, 1.7, 0, 60, 90), (7.1, .7, RED, 2.6, 2., 26, 90)]:
        for x in np.arange(100 + ph, 540, gap):
            col = m[:, int(x / PX)]
            if not col.any(): continue
            y0 = np.argmax(col) * PX - r.uniform(1, 9); y1 = (len(col) - np.argmax(col[::-1])) * PX + tail * r.uniform(.1, 1) ** 2 + 2; y1 = min(y1, 409)
            if y1 - y0 < 12: continue
            p = honey(A([x, y0]), y1 - y0, speed, Rc, ang, th=.4 + x * .1); S += pen([thin(p, .02)], w, c)
    return S
if __name__ == "__main__":
    S = q3(); look("q3", S); look("q3-c", S, box=(180, 150, 120, 85))
