"Two limbs cross. At one end of the crossing the first is in front, at the other end the second; every row changes over at its own place."
from r17_cover_lib import *
from r17_cover_5 import c as weight
def normal(q): n = np.gradient(q, axis=0); return np.c_[-n[:, 1], n[:, 0]] / np.maximum(1e-9, np.hypot(*n.T))[:, None]
def combed(q, rl, rr, pitch=.95, loose=(0, 6), seed=0):
    "Rows along q, as many as fit in its width. loose: how unsure (mm along the row) the two sides are. Yields (row number, stretch of points)."
    n = normal(silk(q, 3)[:len(q)]) if False else normal(q); n = gaussian_filter1d(n, 6, axis=0); r = np.random.default_rng(seed); s = along(q); ds = s[-1] / (len(q) - 1); out = []
    for k in range(int(np.ceil(-rl.max() / pitch)), int(rr.max() / pitch) + 1):
        v = k * pitch; w, lo = (rr, loose[1]) if v > 0 else (rl, loose[0]); on = abs(v) <= w; e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
        for a, b in zip(e[::2], e[1::2]):
            if lo: a, b = int(a + abs(r.normal(0, lo)) / ds) if a > 0 else a, int(b - abs(r.normal(0, lo)) / ds) if b < len(q) else b
            if b - a > 4 / ds: out.append((k, q[a:b] + n[a:b] * v))
    return out
def keepif(p, f, least=4.):
    on = f(p); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); return [p[a:b] for a, b in zip(e[::2], e[1::2]) if b - a > 3 and along(p[a:b])[-1] > least]
def vdc(k): return (k * .6180339887) % 1
def two(qa, wa, qb, wb, cols, d0, d1, gap=1.1, F=None, w=.7, pitch=.95):
    "d0, d1: where the first is wholly in front, where the second is."
    (la, ra), (lb, rb) = [(prof(q, k[0]), prof(q, k[1])) for q, k in ((qa, wa), (qb, wb))]
    area = lambda q, l, r: Polygon(np.vstack([q - normal(q) * l[:, None], (q + normal(q) * r[:, None])[::-1]])).buffer(0)
    a, b = area(qa, la, ra), area(qb, lb, rb); u = A(d1) - A(d0); L = np.hypot(*u); fr = lambda p: np.clip(((p - A(d0)) @ u) / L ** 2, 0, 1)      # 0: first in front
    ag, bg = a.buffer(gap), b.buffer(gap); S = []
    for g, q, l, r, c, sgn, sd in ((bg, qa, la, ra, cols[0], 0, 1), (ag, qb, lb, rb, cols[1], 1, 2)):
        shapely.prepare(g)
        for k, p in combed(q, l, r, pitch, seed=sd):
            t = .06 + .88 * vdc(k + 500)
            f = (lambda z: ~shapely.contains_xy(g, *z.T) | (fr(z) < t)) if sgn == 0 else (lambda z: ~shapely.contains_xy(g, *z.T) | (fr(z) > t))
            for z in keepif(p, f):
                if F is not None: S += [line(shapely.get_coordinates(m), w, c) for m in shapely.get_parts(LineString(z).intersection(F)) if m.length > 2]
                else: S.append(line(z, w, c))
    return S
def a():
    F = rect(16, 16, 404, 578)
    qa = curve([(60, -20), (92, 90), (190, 200), (262, 300), (250, 420), (170, 540), (150, 578)]); qb = curve([(440, 90), (330, 150), (240, 250), (170, 330), (80, 400), (30, 520), (60, 572)])
    wa = [[(0, 20), (.2, 26), (.45, 66), (.7, 22), (.9, 3), (1, .5)], [(0, 34), (.2, 22), (.45, 60), (.7, 50), (.88, 6), (1, .5)]]
    wb = [[(0, 60), (.2, 30), (.45, 52), (.65, 30), (.85, 8), (1, .5)], [(0, 14), (.2, 30), (.45, 58), (.65, 40), (.85, 22), (1, .5)]]
    return two(qa, wa, qb, wb, ("#8E3B32", "#EFA79B"), (170, 210), (270, 350), F=F)
if __name__ == "__main__":
    if "keep1" in sys.argv: L.save("a01-what-goes-in-comes-out-as-weight", weight(), "Two hands go in behind a black that closes slowly; on its cut side each comes out as rows whose length follows how much of it was hidden.", T)
    if "a" in sys.argv: go("6a", a(), (420, 594), [(170, 180, 110, 90), (210, 300, 110, 90)])
def b():
    "The same, so near that only the crossing is left. One black hair knows both sides."
    F = rect(14, 14, 580, 406)
    qa = curve([(-60, 60), (90, 96), (220, 190), (350, 262), (480, 262), (590, 190), (680, 120)]); qb = curve([(120, 520), (190, 400), (250, 300), (330, 200), (440, 110), (560, 20), (640, -60)])
    wa = [[(0, 40), (.22, 34), (.42, 92), (.6, 98), (.78, 20), (1, 5)], [(0, 30), (.2, 60), (.42, 78), (.6, 66), (.8, 40), (1, 30)]]
    wb = [[(0, 60), (.2, 44), (.42, 96), (.6, 60), (.8, 18), (1, 30)], [(0, 60), (.2, 90), (.42, 82), (.62, 96), (.8, 46), (1, 20)]]
    S = two(qa, wa, qb, wb, ("#5B2333", "#E9A07F"), (215, 215), (405, 235), F=F, w=.7, pitch=.95)
    h = silk(hand("mime_mantis", 9, 3., (120, 40, 400, 330))[0], 8); return S + [line(shapely.get_coordinates(m), 1., "#100F0F") for m in shapely.get_parts(LineString(h).intersection(F))]
if __name__ == "__main__" and "b" in sys.argv: go("6b", b(), L.A2, [(240, 150, 130, 100), (370, 200, 130, 100)])
def c():
    "Fig and pistachio. The dark one comes in heavy, changes places inside the crossing and leaves as a hair."
    F = rect(14, 14, 580, 406)
    qa = curve([(-80, 250), (40, 262), (160, 224), (290, 196), (396, 226), (458, 290), (494, 352), (546, 372), (572, 330), (566, 120)]); qb = curve([(170, 560), (214, 430), (262, 330), (330, 236), (404, 140), (436, 40), (440, -80)])
    wa = [[(0, 150), (.2, 142), (.36, 104), (.5, 74), (.6, 30), (.7, 9), (.78, 3), (.86, .4), (.95, .4), (1, .4)], [(0, 120), (.2, 104), (.36, 88), (.5, 66), (.6, 22), (.7, 6), (.78, 1), (.86, .4), (.95, .4), (1, .4)]]
    wb = [[(0, 20), (.2, 14), (.36, 40), (.52, 92), (.7, 70), (.85, 26), (1, 20)], [(0, 20), (.2, 12), (.36, 34), (.52, 84), (.7, 100), (.85, 72), (1, 50)]]
    return two(qa, wa, qb, wb, ("#4F1F33", "#BFC27A"), (232, 236), (392, 214), F=F)
if __name__ == "__main__" and "c" in sys.argv: go("6c", c(), L.A2, [(250, 150, 130, 100), (450, 200, 130, 100)])
