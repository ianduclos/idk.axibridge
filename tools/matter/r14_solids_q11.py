"""q11: one line per pen. It fills a face to and fro, leaves by a slack thread, goes into the next face, of this thing or another one, and so on until it has been everywhere it was sent. Three pens, three errands, and faces behind are visited too."""
from r14_solids_things import *
def fillpath(R, ang, gap):
    x0, y0, x1, y1 = R.bbox(); c = A([(x0 + x1) / 2, (y0 + y1) / 2]); D = np.hypot(x1 - x0, y1 - y0) / 2 + gap; M = rot2(ang); out = []
    for k, y in enumerate(np.arange(-D, D, gap)):
        ps = R.cut([A([[-D, y], [D, y]]) @ M.T + c], least=.6)
        if not ps: continue
        q = A([ps[0][0], ps[-1][-1]]) if len(ps) == 1 else np.vstack(ps); out.append(q if len(out) % 2 == 0 else q[::-1])
    return np.vstack(out) if out else np.zeros((0, 2))
def slack(a, b, sag):
    t = np.linspace(0, 1, 60)[:, None]; d = np.hypot(*(b - a)); return a * (1 - t) + b * t + np.c_[np.zeros(60), 4 * sag * d * (t * (1 - t))[:, 0]]
def q11():
    s = Scene([put(cube(.66), 70, (108, 112), rotm(.5, .9, .7)), put(bite(), 72, (300, 210), rotm(-.5, .85, .9)), put(annulus(1, .5, .3), 58, (492, 96), rotm(.5, .9, 0)), put(plank(), 74, (478, 320), rotm(-.25, .85, .5)), put(wedge(), 52, (92, 322), rotm(1.2, .85, .3))]); S = []; r = rg(7)
    fs = [(t, f) for t in range(5) for f in np.unique(s.lab[t]) if f >= 0 and s.whole(t, f).area > 260]
    for w, c, gap, part, sg in ((2., "#EFB62F", 5.5, 0, .10), (1., "#2E74B5", 3.4, 1, .16), (.7, "#C8412B", 2.6, 2, .24)):
        todo = [q for i, q in enumerate(fs) if (i + i // 3) % 3 == part]; cur = None; line = []
        while todo:
            best = None
            for q in todo:
                R = s.whole(*q).grow(-w * .8); M = s.frame(*q); a = np.degrees(np.arctan2(M[1, part % 2], M[0, part % 2])) + 17 * part; p = fillpath(R, a, gap)
                if len(p) < 2: continue
                for z in (p, p[::-1]):
                    d = 0 if cur is None else np.hypot(*(z[0] - cur))
                    if best is None or d < best[0]: best = (d, q, z)
            if best is None: break
            _, q, z = best; todo.remove(q)
            if cur is not None: line.append(slack(cur, z[0], sg if best[0] > 25 else 0)[1:-1])
            line.append(z); cur = z[-1]
        S += pen([np.vstack(line)], w, c)
    return S
if __name__ == "__main__": S = L.crop(q11(), (9, 9, 576, 402)); look("q11", S); look("q11-c", S, box=(240, 150, 120, 85))
