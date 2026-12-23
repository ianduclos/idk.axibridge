"What a black cover hides is still owed: the pens pay for it on its far side, as soon as they are let out. That is the shadow."
from r17_cover_lib import *
from r15_debt_lib import owe, absorb, rows as grid, strokes
K = "#100F0F"
def field(P, cols, share, no, h, w=.5, seed=0, first=None, most=1e9, dem=None):
    "no[k]: where pen k may not go. The debt runs on through these places."
    Q = A([absorb(c) for c in cols]); J, I = P.shape[:2]; d = np.broadcast_to(A(share) @ Q, (J, I, 3)).copy()
    if dem is not None: d *= dem[..., None]
    e = np.zeros((J, 3)) if first is None else first[:, None] * (A(share) @ Q)
    o = owe(d, ~A(no), Q, A(h, float), .1, A([w * .8] * len(cols)), e, most=most)[0]; return [s for k, c in enumerate(cols) for s in strokes(o[k], P, c, w)]
def far(g, P, r): return shapely.contains_xy(g.buffer(r), P[..., 0], P[..., 1])
def a():
    F = rect(26, 24, 568, 396); L1 = curve([(150, 24), (214, 110), (120, 220), (176, 320), (120, 396)]); L2 = curve([(150, 24), (330, 60), (372, 150), (250, 236), (236, 310), (306, 396)])
    big = Polygon(np.vstack([L1, L2[::-1]])).buffer(0).intersection(F)
    q = curve([(420, 24), (436, 100), (500, 190), (430, 300), (470, 396)]); two = body(q, prof(q, [(0, .6), (.2, 4), (.46, 36), (.7, 7), (1, 26)])).intersection(F)
    q = curve([(44, 24), (70, 130), (46, 260), (66, 396)]); one = body(q, prof(q, [(0, 7), (.4, 1), (.75, 13), (1, .4)])).intersection(F)
    cover = unary_union([big, two, one]); P = grid((26, 25, 542, 371), 1.3); n = far(cover, P, .55)
    S = field(P, ("#E9B949", "#E5674F", "#6B2C5A"), (.4, .34, .2), [n, n, n], (2.4, 3., 3.6))
    return S + fat(cover, 3., .7, K, 0.)
if __name__ == "__main__" and "a" in sys.argv[1:]: go("3a", a(), L.A2, [(300, 90, 130, 100), (180, 280, 130, 100)])
def leaf(spine, knots_l, knots_r, F):
    "A shape along a spine with its own half-width to each side."
    q = curve(spine); n = np.gradient(q, axis=0); n = np.c_[-n[:, 1], n[:, 0]] / np.hypot(*n.T)[:, None]
    l, r = q + n * prof(q, knots_l)[:, None], q - n * prof(q, knots_r)[:, None]; return Polygon(np.vstack([l, r[::-1]])).buffer(0).intersection(F)
def b():
    "Calm stripes up to the black. After it nothing is asked for any more: only the debt is paid, then paper."
    F = rect(26, 24, 568, 396); X0, X1, Y0 = 26, 568, 24.8
    big = leaf([(196, 24), (176, 110), (232, 205), (196, 300), (240, 396)], [(0, .4), (.16, 3), (.42, 74), (.62, 20), (.78, .9), (.9, 12), (1, 1)], [(0, .4), (.2, 14), (.45, 104), (.66, 9), (.77, .9), (.9, 40), (1, 17)], F)
    P = grid((X0, Y0, X1 - X0, 371), 1.3); n = far(big, P, .55); x = P[0, :, 0]; last = np.where(n.any(1), n.shape[1] - 1 - n[:, ::-1].argmax(1), 0)
    dem = (np.arange(len(x))[None] <= last[:, None]).astype(float)
    S = field(P, ("#E9B949", "#E5674F", "#6B2C5A"), (.42, .36, .22), [n, n, n], (2.4, 3., 3.6), dem=dem)
    return S + fat(big, 3., .7, K, 0.)
if __name__ == "__main__" and "b" in sys.argv[1:]: go("3b", b(), L.A2, [(300, 120, 130, 100), (180, 270, 130, 100)])
