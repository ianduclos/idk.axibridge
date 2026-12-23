"Things wound with thread."
from r18_cover_5 import *
def spine(g, n=60):
    "A middle line: slices across the longest way, their centres eased."
    c = shapely.get_coordinates(g.exterior); m = c.mean(0); u = np.linalg.svd(c - m, full_matrices=False)[2][0]; v = A([-u[1], u[0]]); t = (c - m) @ u; out = []
    for s in np.linspace(t.min() + 1.5, t.max() - 1.5, n):
        p = m + u * s; q = [e for e in shapely.get_parts(LineString([p - v * 900, p + v * 900]).intersection(g)) if e.length > .5]
        if q: q = max(q, key=lambda e: e.length); out.append(q.centroid.coords[0])
    return silk(gaussian_filter1d(A(out), 2.2, axis=0), 6., 1.)
CNT = np.zeros((1700, 2400), np.int16)
def crowded(p, w, most=8, q=.25):
    "True where the paper under this thread has had enough ink; otherwise counts it."
    c = res(p, q); o = np.arange(-w / 2, w / 2 + 1e-6, q); ox, oy = np.meshgrid(o, o); k = np.hypot(ox, oy) <= w / 2 + .02; i = np.floor((c[:, None, 0] + ox[k]) / q).astype(int).ravel(); j = np.floor((c[:, None, 1] + oy[k]) / q).astype(int).ravel(); ok = (i >= 0) & (j >= 0) & (i < CNT.shape[1]) & (j < CNT.shape[0]); u = np.unique(j[ok] * CNT.shape[1] + i[ok]); f = CNT.ravel()
    if (f[u] >= most).any(): return True
    f[u] += 1; return False
def wind(g, sp_, pitch, tilt, seed, slack=.6, span=(0., 1.), hold=9., w_=.5):
    "One pass of the thread along sp_: over and back without lifting, tilted by `tilt`, crowding where the thing is thin, slipping into notches."
    r = np.random.default_rng(seed); s = along(sp_); L_ = s[-1]; t = gaussian_filter1d(np.gradient(sp_, axis=0), 9, axis=0); th = np.unwrap(np.arctan2(t[:, 1], t[:, 0])); shapely.prepare(g); x = span[0] * L_ + r.uniform(0, pitch); out = []; k = 0; drift = 0.
    while x < span[1] * L_:
        i = min(int(x / L_ * (len(s) - 1)), len(s) - 1); drift = .93 * drift + r.normal(0, .02); a = th[i] + np.pi / 2 + tilt + drift; d = A([np.cos(a), np.sin(a)]); q = LineString([sp_[i] - d * 700, sp_[i] + d * 700]).intersection(g); q = [e for e in shapely.get_parts(q) if e.geom_type == "LineString"]
        if q:
            P_ = Point(sp_[i]); e = min(q, key=lambda e: e.distance(P_)); c = shapely.get_coordinates(e); c = c if (c[-1] - c[0]) @ d > 0 else c[::-1]; l_ = np.hypot(*(c[-1] - c[0])); i0, i1 = np.minimum(r.uniform(0, 1.5, 2) ** 1.5, .2 * l_); c = A([c[0] + d * i0, c[-1] - d * i1]); b = r.normal(0, slack) * np.hypot(*(c[-1] - c[0])) / 90; n = A([-d[1], d[0]]); w = np.linspace(0, 1, 9)[:, None]; arc_ = c[0] + (c[-1] - c[0]) * w + n * (4 * w * (1 - w)) * b; arc_ = arc_ if g.buffer(.15).contains(LineString(arc_)) else c
            if not crowded(arc_, w_): out.append(arc_ if k % 2 == 0 else arc_[::-1]); k += 1
        x += pitch * r.uniform(.55, 1.5)
    if not out: return []
    S, cur = [], [out[0]]                                                # the turn at the edge stays on the edge; a long jump is another thread
    for p in out[1:]:
        if np.hypot(*(p[0] - cur[-1][-1])) < hold and g.buffer(.2).contains(LineString([cur[-1][-1], p[0]])): cur.append(p)
        else: S.append(np.vstack(cur)); cur = [p]
    return S + [np.vstack(cur)]
def a(size=(594, 420), PENS=(("#CBB994", 1.), ("#A8505A", .5), ("#3E5683", .5), ("#3B2F33", .4))):
    P = [thing(687, 430, 196, (440, 120)), thing(529, 330, -30, (196, 268)), thing(765, 260, 30, (160, 92)), thing(717, 150, 80, (470, 340)), thing(583, 40, 60, (268, 184))]; box_ = rect(10, 10, size[0] - 10, size[1] - 10); S = []; CNT[:] = 0
    plan = [((0, 1.7, .10, (0, 1)), (0, 2.3, -.5, (0, 1)), (2, 1.5, .32, (0, .66)), (2, 2.4, -.28, (.1, .6)), (1, 1.7, -.16, (.42, 1)), (3, 1.7, .62, (.2, .5))), ((0, 2., -.2, (0, 1)), (1, 1.2, .24, (.06, 1)), (1, 1.9, -.4, (.25, .8)), (3, 1.9, .1, (.55, 1)), (2, 2.4, .5, (0, .3))), ((0, 2.2, .3, (0, 1)), (2, 1.25, -.12, (0, .8)), (3, 1.7, .36, (.3, .9)), (1, 2., .02, (.6, 1))), ((0, 1.8, .2, (0, 1)), (1, 1.4, -.3, (0, 1)), (2, 1.5, .1, (0, 1))), ((3, 1.1, .2, (0, 1)), (1, 1.2, -.5, (0, 1)))]
    for q, (g, W) in enumerate(zip(P, plan)):
        g = g.intersection(box_); g = max(shapely.get_parts(g), key=lambda e: e.area); sp_ = spine(g)
        for j, (pen, pitch, tilt, span) in enumerate(W): S += [dict(p=shapely.get_coordinates(shapely.simplify(LineString(p), .02)), w=PENS[pen][1], c=PENS[pen][0]) for p in wind(g.buffer(-PENS[pen][1] / 2), sp_, pitch, tilt, 100 * q + j, span=span, w_=PENS[pen][1]) if len(p) > 1]
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "a" in sys.argv: S, z = a(); look("8a", S, z, [(400, 100), (180, 240), (150, 70)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(); L18.save("a07-bandaged", S, "Things nobody sees are wound tightly with thread, pass over pass, tilted one way and back. Each pass is one long line that is hardly ever lifted; the dark places are only where the threads crowd.", T8, z)
