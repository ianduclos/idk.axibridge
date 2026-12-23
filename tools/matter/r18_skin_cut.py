"""One pelt, cut while it was stretched. Everything is painted on the uncut pelt (rest place = place on the sheet before the cut). Then cuts, nails, and each piece pulls itself together.
    P = Pelt(size, outline, cuts, nails, slack); P.spring(); P.carry(stack) -> strokes"""
from r18_skin_group import *
from r17_cover_t3 import Wall, sweep, scratch
from r17_cover_paint import Mat, lay, sig, mix, streaks
import r17_skin_pile as PL
class Pelt:
    def __init__(s, size, outline, cuts, nails, slack=.80, step=6., least=30.):
        "nails: (x, y) or (x, y, dx, dy): the hide is held there (and has been dragged by dx, dy); a nail holds every piece that has an edge within 5 mm of it. nails[k] may carry a 5th value: only the piece containing that hint point."
        s.size, s.nails = size, nails; ls = [outline.exterior] + [shapely.LineString(c) for c in cuts]; s.rest = [g for g in shapely.get_parts(shapely.polygonize([unary_union(ls)])) if g.area > least and outline.buffer(1).contains(g.representative_point())]; s.H = []; s.slack = slack; s.step = step; s.reach = 9.; s.pullgain = 1.5; s.thin = .3; s.loose = .28; s.lip = 0.
        for k, g in enumerate(s.rest): st = min(step, max(1.2, np.sqrt(g.area) / 9)); s.H.append(Hide(shapely.Polygon(g.exterior), (), st, k + 1))
    def spring(s, it=2000, slacks=None):
        s.P = []
        for k, (g, h) in enumerate(zip(s.rest, s.H)):
            h.fix = {}
            for n in s.nails:
                n = tuple(n); d = np.hypot(*(h.X[:h.nb] - A(n[:2])).T)
                if len(n) > 4 and not g.buffer(1).contains(shapely.Point(n[4])): continue
                if d.min() < s.reach: h.fix[int(np.argmin(d))] = A(n[:2], float) + (A(n[2:4], float) if len(n) > 2 else 0)
            if len(h.fix) == 0: h.fix[int(np.argmin(h.X[:h.nb, 1]))] = h.X[int(np.argmin(h.X[:h.nb, 1]))].copy()
            i, j = h.E.T; sl = (slacks or {}).get(k, s.slack); L0 = np.hypot(*(h.X[i] - h.X[j]).T) * sl; f_ = A(list(h.fix)); F_ = A(list(h.fix.values())); x = h.X.copy(); w = np.exp(-(np.hypot(*(h.X[:, None] - h.X[f_][None]).transpose(2, 0, 1)) / 60.) ** 2); x = x + (w[..., None] * (F_ - h.X[f_])[None]).sum(1) / np.maximum(w.sum(1), 1)[:, None]; v = np.zeros_like(x); n = len(x); dg = np.maximum(np.bincount(np.r_[i, j], minlength=n), 1)[:, None]
            for q in range(it):
                d = x[j] - x[i]; l = np.hypot(*d.T) + 1e-9; t = np.maximum(l - L0, 0) / l + .35 * np.minimum(l - L0, 0) / l; f = d * t[:, None]; G = np.stack([np.bincount(i, f[:, c], n) - np.bincount(j, f[:, c], n) for c in (0, 1)], 1); v = .95 * v + .55 * G / dg; x = x + v; x[f_] = F_; v[f_] = 0
            h.x = x; h.k = 1.
        s.G = [h.shape() for h in s.H]; return s
    def carry(s, M, stack, comb=.55, cap=2.3, seed=1, long=1., crushed=1., skip=()):
        "Warp the paints with each piece, turn their marks with it, comb them where it is pulled, crowd them where it has shrunk. Returns strokes, cut to the pieces."
        f = PL.Field(s.size); out = []; s.M_ = []
        for k, (h, g) in enumerate(zip(s.H, s.G)):
            if k in skip or not g.intersects(shapely.box(9, 9, s.size[0] - 9, s.size[1] - 9)): continue
            m = h.maps(f); up = lambda q: PL.at(q, M.x, M.y); on = M.inside(g); X, Y = up(m["X"]), up(m["Y"]); J = up(m["J"]); an = up(m["an"]); pc, ps = up(np.cos(2 * m["pull"])), up(np.sin(2 * m["pull"])); pull = .5 * np.arctan2(ps, pc); F_ = m["F"]; f00, f01, f10, f11 = (up(F_[i, j]) for i in range(2) for j in range(2)); sm = lambda q: map_coordinates(q, [(Y / .5 - .5).clip(0, q.shape[0] - 1), (X / .5 - .5).clip(0, q.shape[1] - 1)], order=1, mode="nearest"); from_ = np.sqrt(np.clip(1 / np.maximum(J, .2), .4, 2.2)); w = np.clip(an * s.pullgain - .10, 0, 1) * comb; from scipy.ndimage import distance_transform_edt as E_, maximum_filter as Mx; dep = E_(on > .5) * .5; gy_, gx_ = np.gradient(gaussian_filter(dep, 3)); tang = np.arctan2(gy_, gx_) + np.pi / 2; lip = np.exp(-(dep / 1.5) ** 2) * (on > .5) * s.lip; tight = np.clip(Mx(E_(on > .5), 25) * .5 / 5.5, s.thin, 1); s.M_.append((k, on, J, an, pull)); T = [sm(q["T"]) * from_ ** crushed * on * tight for q in stack]; tot = sum(T); sc = np.minimum(1, cap / np.maximum(tot, 1e-6))
            for z, (q, t) in enumerate(zip(stack, T)):
                a = sm(np.cos(2 * q["a"])), sm(np.sin(2 * q["a"])); a = .5 * np.arctan2(a[1], a[0]); a = np.arctan2(f10 * np.cos(a) + f11 * np.sin(a), f00 * np.cos(a) + f01 * np.sin(a)); wq = np.clip(w * q.get("comb", 1.), 0, 1); a = mix(a, pull, wq); a = .5 * np.arctan2(gaussian_filter(np.sin(2 * a), 2.2), gaussian_filter(np.cos(2 * a), 2.2)) + .16 * M.noise(6, 500 + z) + .12 * M.noise(17, 520 + z); a = mix(a, tang, np.clip(lip, 0, 1)); taut = wq > .42 + .16 * M.noise(9, 300 + z)
                for on2, l2, t2, e in ((taut, 1.7, s.loose, 0), (~taut, 1., 1., 5)):
                    S = lay(t * sc * (1 + .3 * lip) * on2, a, q["w"], q["c"], 300000, tuple(np.array(q["long"]) * long * l2), q["turn"] * t2, seed + 11 * k + z + e); out += clip(S, g.buffer(-q["w"] * .35))
        return out
def crack(*pts, seed=0, jag=0.):
    "A cut: (x, y) corners, or (x, y, b) arc to the next point, height b times its length; ('jag', x, y) a splintered stretch up to there."
    r = np.random.default_rng(seed); out = []; p = [q for q in pts]
    for q, n in zip(p[:-1], p[1:]):
        a = A(q[-2:] if q[0] == "jag" else q[:2], float); z = A(n[1:3] if n[0] == "jag" else n[:2], float); b = 0 if q[0] == "jag" or len(q) < 3 else q[2]
        if n[0] == "jag":
            m = int(np.hypot(*(z - a)) / 5) + 3; t = np.linspace(0, 1, m); v = A([(z - a)[1], -(z - a)[0]]) / np.hypot(*(z - a)); out += list((a + (z - a) * t[:, None] + v * (r.uniform(2, 9, m) * np.resize([1, -1], m) * np.sin(np.pi * t))[:, None])[:-1]); continue
        t = np.linspace(-1, 1, 60)[:, None]; v = A([(z - a)[1], -(z - a)[0]]); out += list(((a + z) / 2 + (z - a) / 2 * t + v * b * (1 - t * t))[:-1])
    n = p[-1]; out.append(A(n[1:3] if n[0] == "jag" else n[:2], float)); return A(out)
def ease_off(S, size, most=6, share=.3, h=.25):
    "Leave out a mark when too much of its way already carries `most` passes: keeps pinches from soaking."
    n = np.zeros((int(size[1] / h) + 2, int(size[0] / h) + 2), np.int16); out = []; gone = 0
    for s in S:
        p = res(s["p"], h); r = max(0, int(round(s["w"] / 2 / h - .3))); o = A([(a, b) for a in range(-r, r + 1) for b in range(-r, r + 1) if a * a + b * b <= r * r + .5]); c = np.unique((np.round(p / h).astype(int)[:, None] + o[None]).reshape(-1, 2), axis=0).clip(0, [n.shape[1] - 1, n.shape[0] - 1]); v = n[c[:, 1], c[:, 0]]
        if (v >= most).mean() > share: gone += 1; continue
        n[c[:, 1], c[:, 0]] += 1; out.append(s)
    print("left out", gone, "of", len(S), "| most", n.max()); return out
