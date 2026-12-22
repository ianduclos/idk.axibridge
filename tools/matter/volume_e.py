from volume_d import *
from shapely import contains_xy
from shapely.geometry import Polygon
def dist(S, size, k=2):
    from PIL import Image, ImageDraw
    im = Image.new("1", (size[0]*k, size[1]*k), 1); d = ImageDraw.Draw(im)
    for s in S:
        if len(s["p"]) > 1: d.line([tuple(v) for v in s["p"]*k], fill=0, width=max(1, round(s.get("w", .4)*k)))
    a = np.array(im); a[0] = a[-1] = False; a[:, 0] = a[:, -1] = False; return edt(a)/k
def stuff(r, S, size, n, most=60, least=3, gap=.8, w=.7, flat=(.12, .5), margin=6, R=None, field=None, tries=14, wmin=.25):
    """solids moved into whatever room is left, each as big as the gap allows. A foreign regime: it knows only the holes."""
    size = tuple(size); D = dist(S, size); S = list(S); made = 0; sizes = []
    for i in range(n):
        F = D.copy(); m = margin*2; F[:m] = F[-m:] = 0; F[:, :m] = F[:, -m:] = 0
        if field is not None: F = F*field
        fl = F.ravel()**3; tot = fl.sum()
        if tot <= 0: break
        best = None
        for c in r.choice(len(fl), tries, p=fl/tot):
            y, x = divmod(c, F.shape[1]); x, y = x/2, y/2
            Q = rotm(r) if R is None else R(r); d = np.array([1, r.uniform(.45, .9), r.uniform(*flat)]); c8 = box8(*d)@Q.T; h = np.array(hull(c8).exterior.coords)
            e = np.vstack([seg(np.r_[a, 0], np.r_[b, 0], .06)[:, :2] for a, b in zip(h[:-1], h[1:])]); lo, hi = 0, most
            for _ in range(9):
                s = (lo+hi)/2; q = ((e*s+[x, y])*2).astype(int)
                ok = (q >= m).all() and (q[:, 0] < F.shape[1]-m).all() and (q[:, 1] < F.shape[0]-m).all() and (D[q[:, 1], q[:, 0]] > gap).all()
                if ok: lo = s
                else: hi = s
            if best is None or lo > best[0]: best = (lo, c8*lo+[x, y, 0])
        if best[0] < least: continue
        ww = max(wmin, w*min(1, best[0]/20)); E_ = [{"p": e[:, :2], "w": ww} for e in solid_edges(best[1])]; S += E_; made += 1; sizes.append(best[0]); D = np.minimum(D, dist(E_, size))
        # nothing goes inside a solid
        P = hull(best[1]); yy, xx = np.mgrid[:D.shape[0], :D.shape[1]]/2.; D[contains_xy(P, xx, yy)] = 0
    print("stuffed", made, np.round(sizes[:5])); return S
ROOM = lambda cx, cy, a, b, c: [body(0, (cx+s*(a+150), cy, 0), np.eye(3), (150, 900, 900), 0) for s in (-1, 1)]+[body(0, (cx, cy+s*(b+150), 0), np.eye(3), (900, 150, 900), 0) for s in (-1, 1)]+[body(0, (cx, cy, s*(c+150)), np.eye(3), (900, 900, 150), 0) for s in (-1, 1)]
def e01():  # throw, then luggage in the gaps
    r = np.random.default_rng(2); S = beast(2, wb=.45, ws=.45); out("e01-gaps-stuffed", stuff(r, S, Z, 40), Z, 2)
def e02():  # the same, too much
    r = np.random.default_rng(11); S = beast(8, n=1100, wb=.4, ws=.4); out("e02-bomb", stuff(r, S, Z, 420, least=1.2, gap=.5, w=.5, margin=3), Z, 11)
def e03():  # shadows on two walls and a floor; the thing is not drawn
    r = np.random.default_rng(3); cor = box8(34, 26, 7); O = toss(r, cor, ROOM(0, 0, 75, 60, 75), (-40, -20, 0), (110, -30, 70), 900, g=300, damp=3); C = []
    for i in (0, 3, 5): t = resample(way(O, cor[i])); C += [np.c_[t[:, 0], t[:, 1]*0+62, t[:, 2]], np.c_[t[:, 0], t[:, 1], t[:, 2]*0-77], np.c_[t[:, 0]*0-77, t[:, 1], t[:, 2]]]
    C, *_ = fit([cam(c, .75, .55, (0, 0, 0)) for c in C], V, 10); out("e03-three-shadows", S_(C, V, .35, h=False), V, 3)
def e04():  # slowness: the pen shivers at a fixed rate; where the thing slows, the shiver gathers
    r = np.random.default_rng(4); cor = box8(40, 30, 8); O = toss(r, cor, ROOM(0, 0, 130, 90, 60), (-60, 20, 0), (70, -90, 10), 1500, g=130, damp=2, spin=2); C = []
    for j, i in enumerate((0, 3, 6)):
        t = way(O, cor[i]); n = len(t); u = np.linspace(0, n-1, n*12); q = np.c_[tuple(np.interp(u, np.arange(n), t[:, a]) for a in range(3))]; q = np.c_[tuple(gf1(q[:, a], 20) for a in range(3))]
        sp = np.linalg.norm(np.gradient(q, axis=0), axis=1); amp = gf1(np.clip(.03/(sp+.004), .0, 6.5), 60); ph = u*.42+j; q[:, 0] += amp*np.cos(ph); q[:, 1] += amp*np.sin(ph); C.append(q)
    C, *_ = fit(C, Z, 14); out("e04-slow-swells", S_(C, Z, .3, h=False), Z, 4)
def e05():  # weightless ribbon again, longer, points crowd towards one corner
    r = np.random.default_rng(9); cor = box8(60, 45, 12); O = toss(r, cor, ROOM(0, 0, 110, 85, 90), (0, 0, 0), (120, 80, 30), 3400, g=0, w=(1.2, 2.2, .5), damp=1, mu=.1)
    P = [(60-105*u**2.2, 45-20*u, 12) for u in np.linspace(0, 1, 9)]; C, *_ = fit([cam(way(O, np.array(p, float)), .3, .3, (0, 0, 0)) for p in P], Z, 12); out("e05-crowded-corner", S_(C, Z, .32), Z, 9)
def e06():  # small things rained on a hidden heap
    r = np.random.default_rng(6); B = [FLOOR(200), body(0, (105, 160, 0), rotm(r), (50, 34, 40), 3), body(3, (200, 150, 0), qm(np.array([.9, .1, .4, .1])), (44, 0, 14), 0)]; C = []
    for i in range(46): O = toss(r, box8(5, 4, 3), B, (r.uniform(20, 280), r.uniform(-60, 0), r.uniform(-20, 20)), (r.uniform(-10, 10), 0, 0), int(r.integers(320, 560)), damp=5, spin=12, g=500); C.append(cam(way(O, np.array([5., 4, 3])), 0, .15))
    C, *_ = fit(C, Z, 8); out("e06-rain-on-a-heap", S_(C, Z, .4, hk=dict(g0=.5, g1=.02)), Z, 6)
if __name__ == "__main__":
    for n in sys.argv[1:]: globals()[n]()
