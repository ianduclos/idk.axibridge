"""q7: how many things? A crowd: one wide thing at the edge of the sheet and sixty small ones, each only one gesture of two or three pens. The marker is as wide as a face here, so a face is one or two strokes."""
from r14_solids_things import *
import shapely
COL = ["#F4C430", "#EE8A8A", "#7FB3E0", "#8CBF73"]
def q7(seed=5):
    r = rg(seed); S = []; kinds = [cube(.62), wedge(), comb(), plank(), annulus(1, .5, .3), cone(), stair(), block_L(), bite(), spool()]; sol = [Solid(n, 1.6, 80) for n in kinds]
    for q in sol: q.crz = q.creases()
    f = nz(3, 5, 4.); pts = []; tries = 0
    while len(pts) < 74 and tries < 9000:
        tries += 1; x, y = r.uniform(26, 568), r.uniform(26, 394); k = 7 + 15 * r.random() ** 2.2; stream = abs(y - (120 + .42 * x + 60 * np.sin(x / 95))) / 60
        if r.random() < np.exp(-stream ** 2 * 1.2) and all(np.hypot(x - a, y - b) > (k + c) * 1.02 for a, b, c in pts): pts.append((x, y, k))
    groups = [pts[i::4] for i in range(4)]
    for g, group in enumerate(groups):
        th = [put(sol[int(r.integers(len(sol)))], k, (x, y), rotm(r.uniform(0, 6.28), r.uniform(.6, 1.15), r.uniform(0, 6.28))) for x, y, k in group]; s = Scene(th); F = s.faces(10); E = s.edges()
        for t in range(len(th)):
            fs = [(b, c) for a, b, c in F if a == t][:4]
            if not fs: continue
            c0 = int(r.integers(4)); B = s.body(t)
            for j, (b, a) in enumerate(fs):
                R = s.face(t, b); mode = (j + int(r.integers(2))) % 4; ang = r.uniform(0, 180)
                if mode == 0: S += pen(marker(R.moved(r.normal(0, 1.2), r.normal(0, 1.2)), (5., 5., 3., 3.)[c0], ang), (5., 5., 3., 3.)[c0], COL[c0])
                elif mode == 1: c1 = (c0 + 1) % 4; w = (5., 5., 3., 3.)[c1]; S += pen(marker(R.grow(1), w, ang), w, COL[c1])
                elif mode == 2: S += pen(marker(R, .4, ang, over=-1.6, inset=.4), .4, K)
                else: bb = R.bbox(); S += pen(R.cut(rows(bb, ACTS["crook"], 3.2, 2.4, 3., ang)), .4, K)
            if r.random() < .55: S += pen([thin(p) for i, p in E if i == t], .4, K)
    return S
if __name__ == "__main__": S = L.crop(q7(), (9, 9, 576, 402)); look("q7", S); look("q7-c", S, box=(240, 180, 120, 85))
