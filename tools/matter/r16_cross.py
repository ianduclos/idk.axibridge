"""Round 16 trials, by the lead: the fine-row finish (pen lifts that are owed) crossed with the logic of Gesture Studies.
A gesture is never laid on top of the rows; it is something the rows know about. python tools/matter/r16_cross.py q1 q2 ..."""
import r15_debt_lib as D
from r15_debt_lib import *
from between import hand, res, Wire, fit, ease
D.T = "r16-cross"
Y, R, B, K, G = "#D0A215", "#D14D41", "#205EA6", "#100F0F", "#66800B"
def near(q, P, step=.4):
    "Distance to the gesture, and how far along it (0..1), for every sample."
    d, t, n, s, u = Wire(q, step).near(P.reshape(-1, 2)); return d.reshape(P.shape[:2]), u.reshape(P.shape[:2])
def pay(P, cols, share, may, h, dem=1., seed=0, gap=0.):
    Q = A([absorb(c) for c in cols]); J, I = P.shape[:2]; d = np.broadcast_to(np.asarray(dem, float), (J, I))[..., None] * (A(share) @ Q)
    e0 = np.random.default_rng(seed).uniform(0, 1, (J, 1)) * (A(share) @ Q) * 3 if seed else np.zeros((J, 3))
    return owe(d, A(may), Q, A(h, float), .1, A([.4] * len(cols)), e0, gap=gap)[0]
def cut(q, on):
    "Stretches of a line where on(points) is true."
    out = []
    for p in q:
        p = res(p, .3); k = np.flatnonzero(np.diff(np.r_[0, on(p).astype(int), 0])); out += [p[a:b] for a, b in zip(k[::2], k[1::2]) if b - a > 6]
    return out
def ink(q, c, w): return [dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(p), .01)), c=c, w=w) for p in q]

def q1():
    "Three pens owe one colour together; each one refuses its own gesture, so the others pay there with the wrong ink."
    P = rows((30, 30, 534, 360), 1.3); cols = (Y, R, B); G3 = [hand("dance_thrusting", 14, 4., (60, 20, 330, 380)), hand("matisse", 14, 4., (210, 40, 330, 330)), hand("marden", 14, 4., (120, 10, 400, 400))]
    may = [near(q, P)[0] > r for q, r in zip(G3, (7, 5, 6))]; o = pay(P, cols, (.42, .36, .3), may, (2.2, 2.6, 3.2)); return [s for k in range(3) for s in strokes(o[k], P, cols[k], .5)]
def q2():
    "One line. Outside the field it is ink; inside, only the rows' lifts know it, and the rows never get over it."
    P = rows((190, 40, 330, 340), 1.5); q = hand("dance_thrusting", 14, 4., (40, 22, 500, 376)); q2 = hand("hokusai", 14, 4., (300, 60, 200, 300))
    d, u = near(q, P); d2, _ = near(q2, P); may = [d > 3.2, (d > 3.2) & (d2 > 2.4)]
    o = pay(P, (R, B), (.3, .3), may, (2.6, 3.4)); inside_ = lambda p: (p[:, 0] > 188) & (p[:, 0] < 522) & (p[:, 1] > 38) & (p[:, 1] < 381)
    return strokes(o[0], P, R, .5) + strokes(o[1], P, B, .5) + ink(cut(q, lambda p: ~inside_(p)), K, 1.)
def q3():
    "A gap in the middle that two pens obey and one crosses; two lines go behind it, one in front."
    P = rows((30, 30, 534, 360), 1.4); m = shapely.Polygon(hand("marden", 3, 2., (190, 40, 220, 330))[0]).buffer(0).buffer(4).buffer(-4)
    q = hand("mime_mantis", 14, 4., (60, 30, 470, 350)); z = hand("aaron", 3, 2., (110, 60, 380, 300)); i = inside(m, P); d, _ = near(q, P); d2, _ = near(z, P)
    may = [~i, ~i & (d > 4), (d2 > 4) & (i | (P[..., 0] > 330))]; o = pay(P, (Y, R, B), (.4, .34, .26), may, (2.4, 2.8, 3.2))
    return [s for k, c in enumerate((Y, R, B)) for s in strokes(o[k], P, c, .5)] + ink(cut(z, lambda p: ~shapely.contains_xy(m, p)), K, .7)
def q4():
    "Rows that leave their place, travel as a hand, and come back as another row. What they left stays empty and is paid beside it."
    pitch = 2.1; P = rows((40, 50, 500, 320), pitch); J, I = P.shape[:2]; may = np.ones((J, I), bool); S = []
    T = [(30, 90, 95, 330, "dance_thrusting", 8, 3.), (62, 170, 41, 410, "matisse", 8, 3.), (98, 240, 128, 420, "mime_mantis", 3, 2.), (112, 120, 20, 300, "river_oxbow", 8, 3.)]
    for j, xa, k, xb, n, sd, l in T:
        a, b = A([xa, P[j, 0, 1]]), A([xb, P[k, 0, 1]]); g = res(hand(n, sd, l, (0, 0, 300, 300))[0], .3); v, w = g[-1] - g[0], b - a; c = (w[0] + 1j * w[1]) / (v[0] + 1j * v[1])
        f = min(1., 1.25 / abs(c)) if abs(c) > 1.25 else 1.; z = ((g - g[0]) @ A([1, 1j])) * c; z = np.c_[z.real, z.imag] + a
        t = np.r_[0, np.cumsum(np.hypot(*np.diff(z, axis=0).T))]; e = ease(t / 40)[:, None]; e2 = ease((t[-1] - t) / 40)[:, None]
        z = e * z + (1 - e) * (a + np.c_[t, 0 * t]); z = e2 * z + (1 - e2) * (b - np.c_[t[-1] - t, 0 * t]); z[:, 0] = z[:, 0].clip(12, 582); z[:, 1] = z[:, 1].clip(12, 408)
        line = np.vstack([[P[j, 0]], z, [P[k, -1]]]); S += ink([line], K, .7); x = P[0, :, 0]; may[j, :] = False; may[k, :] = False
        d, _ = near([z], P); may &= d > 2.2
    o = pay(P, (B,), (.5,), [may], (3.,)); return strokes(o[0], P, B, .7) + S
def faces(q, least=250.):
    "The areas a gesture closes by crossing itself."
    return [f for f in shapely.get_parts(shapely.polygonize([shapely.unary_union(shapely.multilinestrings([shapely.linestrings(res(p, .5)) for p in q]))])) if f.area > least]
def travel(P, j, xa, k, xb, name, length, r=(50, 560, 26, 394), tries=range(1, 16)):
    "A stretch of a hand that carries row j from xa to row k at xb, only turned and evenly scaled: the one that stays on the paper, nearest to `length` mm, leaving along the row."
    a, b = A([xa, P[j, 0, 1]]), A([xb, P[k, 0, 1]]); w = complex(*(b - a)); best = (1e9, None)
    for sd in tries:
        g = res(hand(name, sd, 4., (0, 0, 600, 600))[0], 1.) @ A([1, 1j]); n = len(g)
        for i in range(0, n - 80, 25):
            for e in range(i + 80, n, 25):
                q = g[i:e]; v = q[-1] - q[0]
                if abs(v) < 20: continue
                c = w / v; L = abs(c) * (e - i)
                if not .6 < L / length < 1.5: continue
                z = (q - q[0]) * c; u0, u1 = z[12] - z[0], z[-1] - z[-13]; turn = abs(np.angle(u0)) + abs(np.angle(u1)); m = abs(np.log(L / length)) + turn
                if m < best[0]:
                    y = np.c_[z.real, z.imag] + a
                    if y[:, 0].min() > r[0] and y[:, 0].max() < r[1] and y[:, 1].min() > r[2] and y[:, 1].max() < r[3]: best = (m, y)
    if best[1] is None: raise ValueError(name)
    z = best[1]; print(name, round(best[0], 2), len(z)); t = np.r_[0, np.cumsum(np.hypot(*np.diff(z, axis=0).T))]; e, f = ease(t / 25)[:, None], ease((t[-1] - t) / 25)[:, None]
    z = e * z + (1 - e) * (a + np.c_[t, 0 * t]); z = f * z + (1 - f) * (b - np.c_[t[-1] - t, 0 * t]); return res(z, .3)

def q2b():
    "As q2, but every row has the same ink to spend: the more often the line stopped it, the further it runs. The right edge is the sum of what happened."
    P = rows((170, 40, 410, 340), 1.5); q = hand("dance_thrusting", 14, 4., (40, 22, 440, 376)); d, u = near(q, P); no = d < 3.4
    o = pay(P, (R, B), (.3, .3), [~no, ~no], (2.6, 3.4)); free = np.cumsum(~no, 1) * .1; on = free < 262 + 0 * free; ex = lambda p: (p[:, 0] > 169) & (p[:, 1] > 38.5) & (p[:, 1] < 380.5)
    return [s for k, c in ((0, R), (1, B)) for s in strokes(o[k] & on, P, c, .5)] + ink(cut(q, lambda p: ~ex(p)), K, .7)
def q3b():
    "What one gesture closes is a hole for two pens and a floor for the third. A second gesture is ink outside, and paper where it passes the hole."
    P = rows((30, 30, 534, 360), 1.4); g = hand("hokusai", 14, 4., (150, 26, 330, 368)); m = shapely.unary_union(faces(g)); f = sorted(faces(hand("matisse", 3, 2., (300, 30, 250, 350)), 100), key=lambda x: -x.area)
    z = hand("aaron", 3, 2., (70, 50, 440, 320)); i = inside(m, P); ii = inside(shapely.unary_union(f), P); d2, _ = near(z, P); d, _ = near(g, P)
    may = [~i, ~i & (d > 5), (d2 > 3.5) & (i | ii)]; o = pay(P, (Y, R, B), (.4, .34, .26), may, (2.4, 2.8, 3.2))
    return [s for k, c in enumerate((Y, R, B)) for s in strokes(o[k], P, c, .5)] + ink(cut(z, lambda p: ~shapely.contains_xy(m, p)), K, .7)
def q4b():
    "Three rows leave, travel as a hand and come back lower or higher. Same pen as the field; the rows they pass lift for them."
    P = rows((60, 50, 474, 320), 2.1); J, I = P.shape[:2]; may = np.ones((J, I), bool); Z = []; x = P[0, :, 0]
    for j, xa, k, xb, n, most in ((26, 150, 104, 400, "dance_thrusting", 900), (92, 120, 38, 330, "matisse", 800), (124, 250, 70, 470, "mime_mantis", 700)):
        z = travel(P, j, xa, k, xb, n, most); Z.append(np.vstack([[P[j, 0]], z, [P[k, -1]]])); may[j] = False; may[k] = False
    d, _ = near([res(z, .3) for z in Z], P); may &= d > 2.6; o = pay(P, (B,), (.5,), [may], (3.,)); return strokes(o[0], P, B, .7) + ink(Z, B, .7)
if __name__ == "__main__":
    import time
    for n in sys.argv[1:]:
        t = time.time(); S = globals()[n](); D.show(n, S, boxes=[(200, 120, 110, 75), (330, 220, 110, 75)]); print(n, round(time.time() - t, 1), "s")
    if not sys.argv[1:]:   # no arguments: save the four sheets kept
        for n, f in (("a01-each-pen-refuses-its-own-gesture", q1), ("a02-a-line-goes-into-the-field", q2b), ("a03-a-hole-for-two-pens-a-floor-for-the-third", q3b), ("a04-three-rows-leave-and-come-back", q4b)): D.keep(n, f(), " ".join(f.__doc__.split()))
