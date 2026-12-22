"""Several cut-up bodies on one thread. Every column runs through all of them; the thread is used only where there is a body, so a bay or a hole throws the colour everywhere else."""
from r11_pen_lib import *
from shapely import affinity
def scan(g, pitch, d=1.):
    "Vertical columns through a geometry, to and fro. Yields the pieces in the order the pen meets them."
    x0, y0, x1, y1 = g.bounds; shapely.prepare(g)
    for i, x in enumerate(np.arange(x0 + pitch / 2, x1, pitch)):
        c = g.intersection(shapely.LineString([(x, y0 - 5), (x, y1 + 5)])); parts = [k for k in getattr(c, "geoms", [c]) if k.length > .6]; e = sorted([(k.bounds[1], k.bounds[3]) for k in parts])
        for a, b in (e[::-1] if i % 2 else e): yield A([[x, b], [x, a]] if i % 2 else [[x, a], [x, b]], float)
def threaded(pieces, runs, w):
    L = 0.; out = []
    for p in pieces: p = res(p, 1.); out += [s for s in yarn(p, runs, w, L) if s["c"]]; L += arc(p)[-1]
    return out
P_ = lambda *q: shapely.Polygon(q)
if __name__ == "__main__":
    W, H = 900, 660
    mass = P_((28, 96), (250, 30), (560, 58), (872, 30), (872, 560), (640, 628), (300, 600), (28, 632))
    crack = P_((-20, 470), (330, 372), (560, 398), (920, 170), (920, 206), (566, 440), (330, 412), (-20, 512))
    bay = P_((330, 0), (470, 0), (418, 262), (404, 268)); slot = P_((640, 700), (662, 360), (676, 358), (790, 700)); hole = P_((92, 210), (232, 150), (246, 262), (120, 318))
    g = mass.difference(shapely.union_all([crack, bay, slot, hole]))
    g = affinity.rotate(g, -float(sys.argv[3]), origin=(W / 2, H / 2)); pc = list(scan(g, 1.05)); xs = A([p[0, 0] for p in pc]); ln = A([arc(p)[-1] for p in pc]); u = np.unique(xs); tot = A([ln[xs == x].sum() for x in u]); print([(int(x), int(t)) for x, t in zip(u[::45], tot[::45])])
    P = 2 * float(sys.argv[2]); f = A([.24, .19, .15, .22, .2]) * P
    s = threaded(pc, [(INK, f[0]), (MAGENTA, f[1]), (None, f[2]), (CYAN, f[3]), (YELLOW, f[4])], .8); z = np.radians(float(sys.argv[3])); M = A([[np.cos(z), np.sin(z)], [-np.sin(z), np.cos(z)]])
    for k in s: k["p"] = (k["p"] - [W / 2, H / 2]) @ M + [W / 2, H / 2]
    draw(s, (W, H), 1500).save(WORK / "try-q07.jpg")
    if sys.argv[1] == "save": put("q07-one-thread-torn", s, (W, H), "one thread sewn to and fro through a torn mass: it is used up only where there is something to sew, so the bay, the hole and the slot throw the colour in all the other parts")
