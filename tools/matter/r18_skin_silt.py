"""Silt. Bodies stood in a stream (potential flow, stream function solved on a grid); silt settles where the water is slow and drifts on down the stream.
The bodies are not drawn: they are the paper that keeps the banks apart."""
from r18_skin_wax import *
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
def stream(bodies, size, ang, h=3., pad=150):
    J, I = int((size[1] + 2 * pad) / h), int((size[0] + 2 * pad) / h); y, x = np.mgrid[0:J, 0:I] * h - pad; u = A([np.cos(ang), np.sin(ang)]); P0 = -u[1] * x + u[0] * y; fix = np.zeros((J, I), bool); fix[[0, -1]] = True; fix[:, [0, -1]] = True; V = P0.copy(); solid = np.zeros((J, I), bool)
    for g in bodies:
        m = shapely.contains_xy(g, x, y); solid |= m; fix |= m
        if m.any(): V[m] = P0[m].mean()
    k = np.arange(J * I).reshape(J, I); f = fix.ravel(); un = np.flatnonzero(~f); num = np.full(J * I, -1); num[un] = np.arange(len(un)); r_, c_, d_, b = [np.arange(len(un))], [np.arange(len(un))], [np.full(len(un), 4.)], np.zeros(len(un))
    for o in (1, -1, I, -I):
        q = un + o; s = f[q]; b[s] += V.ravel()[q[s]]; i = np.flatnonzero(~s); r_.append(i); c_.append(num[q[i]]); d_.append(np.full(len(i), -1.))
    V.ravel()[un] = spsolve(coo_matrix((np.concatenate(d_), (np.concatenate(r_), np.concatenate(c_)))).tocsc(), b); gy, gx = np.gradient(V, h); vx, vy = gy, -gx; sp = np.hypot(vx, vy); sp[solid] = 0
    return dict(x=x, y=y, h=h, pad=pad, psi=V, vx=vx, vy=vy, speed=sp, solid=solid)
def settle(W, carry=150., slow=.62):
    "Shelter gathered on the way down: walk up the stream from every point and add what was still there, forgotten over `carry` mm. A body cuts the way."
    h, pad = W["h"], W["pad"]; sh = np.clip(1 - W["speed"] / slow, 0, 1); sh[W["solid"]] = 1.; vx, vy = W["vx"], W["vy"]; n = np.maximum(np.hypot(vx, vy), 1e-3); ux, uy = gaussian_filter(vx / n, 1), gaussian_filter(vy / n, 1); j, i = np.mgrid[0:sh.shape[0], 0:sh.shape[1]].astype(float); D = sh.copy(); hold = np.ones_like(sh); st = 1.; at = lambda Z: map_coordinates(Z, [j, i], order=1, mode="nearest")
    for k in range(int(carry * 2.6 / (st * h))):
        a, b = at(ux), at(uy); i -= a * st; j -= b * st; hold *= np.exp(-st * h / carry); D = np.maximum(D, at(sh) * hold)
    D[W["solid"]] = 0; return D
def banks(D, W, when, size, drop=40):
    from contourpy import contour_generator
    v = contour_generator(W["x"][0], W["y"][:, 0], gaussian_filter(D, .7), fill_type="OuterOffset").filled(when, 9.); out = []; pa = shapely.box(9, 9, size[0] - 9, size[1] - 9)
    for p, o in zip(*v): R = [p[a:b] for a, b in zip(o[:-1], o[1:])]; out.append(shapely.Polygon(R[0], [r for r in R[1:] if len(r) > 3]).buffer(0))
    return out, pa
def setting(seed, size):
    "Two to four bodies: one large, a straight wall, a pebble."
    r = np.random.default_rng(seed); ang = r.uniform(-.5, .5) + (np.pi / 2 if size[1] > size[0] else 0) + np.pi * (r.random() < .5); P = (529, 556, 583, 687, 717, 813, 982, 1079, 1087, 1613, 1640); L_ = max(size); g = []
    for big in (r.uniform(.40, .62), r.uniform(.2, .34), .07)[:3]: g.append(wax(int(r.choice(P)), big * L_, r.uniform(0, 360), r.uniform(.12, .88) * size[0], r.uniform(.12, .88) * size[1]))
    c = A([r.uniform(.2, .8) * size[0], r.uniform(.2, .8) * size[1]]); t = ang + np.pi / 2 + r.uniform(-.7, .7); u = A([np.cos(t), np.sin(t)]) * r.uniform(.12, .24) * L_; g.append(shapely.LineString([c - u, c + u]).buffer(5, cap_style="flat")); return [q.buffer(1) for q in g], ang
def big(seed, size):
    "Bodies nearly as large as the paper, half outside it."
    r = np.random.default_rng(seed); ang = r.uniform(-.6, .6) + (np.pi / 2 if size[1] > size[0] else 0) + np.pi * (r.random() < .5); P = (529, 556, 583, 687, 717, 813, 982, 1079, 1087, 1613, 1640); L_ = max(size); g = []
    for b in (r.uniform(.7, 1.), r.uniform(.4, .65), r.uniform(.12, .2)): g.append(wax(int(r.choice(P)), b * L_, r.uniform(0, 360), r.uniform(-.05, 1.05) * size[0], r.uniform(-.05, 1.05) * size[1]))
    c = A([r.uniform(.25, .75) * size[0], r.uniform(.25, .75) * size[1]]); t = ang + np.pi / 2 + r.uniform(-.6, .6); u = A([np.cos(t), np.sin(t)]) * r.uniform(.2, .34) * L_; g.append(shapely.LineString([c - u, c + u]).buffer(6, cap_style="flat")); return [q.buffer(1) for q in g], ang
def shapes_of(seed, size, when=.5, carry=150., h=6.):
    B, ang = big(seed, size); W = stream(B, size, ang, h); D = settle(W, carry); G, pa = banks(D, W, when, size); al = unary_union(G).difference(unary_union(B).buffer(2.2)); g = [q for q in shapely.get_parts(al.intersection(pa)) if q.geom_type == "Polygon" and q.area > 60]; return B, W, D, g
def look(first, n, size):
    from PIL import Image, ImageDraw
    best = []
    for s in range(first, first + n):
        B, W, D, _ = shapes_of(s, size, .5)
        for when in (.3, .42, .56):
            G, pa = banks(D, W, when, size); g = [q for q in shapely.get_parts(unary_union(G).difference(unary_union(B).buffer(2.4)).intersection(pa)) if q.geom_type == "Polygon" and q.area > 60]
            if not 4 <= len(g) <= 7: continue
            a = np.sort([q.area for q in g])[::-1]; f = a.sum() / size[0] / size[1]; best.append((-abs(f - .42) * 3 + .6 * (a[-1] < 900) + .5 * (a[0] > 3e4) - .8 * (a[0] / a.sum() > .85), s, when, g))
    best.sort(key=lambda q: -q[0]); seen, pick = set(), []
    for b in best:
        if b[1] not in seen: seen.add(b[1]); pick.append(b)
    k_ = .75; w, h = int(size[0] * k_) + 8, int(size[1] * k_) + 8; Z = Image.new("RGB", (4 * w, 3 * h), "#888")
    for k, (_, s, when, g) in enumerate(pick[:12]):
        im = Image.new("RGB", (w - 8, h - 8), "#FFFCF0"); d = ImageDraw.Draw(im)
        for q in g:
            d.polygon([(a * k_, b * k_) for a, b in q.exterior.coords], fill="#343331")
            for i in q.interiors: d.polygon([(a * k_, b * k_) for a, b in i.coords], fill="#FFFCF0")
        d.text((5, 5), f"{s} {when}", fill="red"); Z.paste(im, (k % 4 * w, k // 4 * h))
    o = L8.OUT / T8 / "work" / f"siltbig-{first}-{int(size[0])}.png"; Z.save(o); print(o, len(pick))
if __name__ == "__main__" and sys.argv[1] == "look": look(int(sys.argv[2]), int(sys.argv[3]), L.A2 if len(sys.argv) < 5 else (420., 594.))
G3 = ("#B7C9AE", "#DE6A4C", "#3458A8")
def silt(seed, size=L.A2, zoom=1.35, at_=(35., 80.), when=.45, carry=150., C=G3, sd=0, boxes=(), base=L.A2, maker=setting, rim=.03, over=False):
    B, ang = maker(seed, base); B = [F.scale(F.translate(q, -at_[0], -at_[1]), zoom, zoom, origin=(0, 0)) for q in B]; W = stream(B, size, ang); D = settle(W, carry * zoom); G, pa = banks(D, W, when, size); al = unary_union(G).difference(unary_union(B).buffer(2.4)).intersection(pa); g = sorted([q for q in shapely.get_parts(al) if q.geom_type == "Polygon" and q.area > 60], key=lambda q: -q.area)[:7]; print("pieces", [round(q.area) for q in g]); al = unary_union(g)
    M = Mat(size, 9.); x, y = M.x, M.y; at = lambda Z: map_coordinates(Z, [(y + W["pad"]) / W["h"], (x + W["pad"]) / W["h"]], order=1, mode="nearest"); vx, vy = at(gaussian_filter(W["vx"], 1.2)), at(gaussian_filter(W["vy"], 1.2)); fl = np.arctan2(vy, vx); d = np.clip((at(D) - when) / (1 - when), 0, 1); psi = at(W["psi"]); on = M.inside(al); from scipy.ndimage import distance_transform_edt as E_
    bod = M.inside(unary_union(B)); near = E_(bod < .5) * .5; low, mid, fine = M.fract(120, 1 + sd, 3), M.fract(28, 11 + sd, 4), M.fract(5, 21 + sd, 3); r = np.random.default_rng(4 + sd); q = psi - psi.min(); lam = gaussian_filter1d(r.normal(size=int(q.max() / .7) + 9), 2.2) * 3.2 + gaussian_filter1d(r.normal(size=int(q.max() / .7) + 9), 14) * 7; bed = np.interp(q, np.arange(len(lam)) * .7, lam)
    coarse = np.exp(-(near / 62) ** 1.3); S = []; T = [(.30 + .62 * d + .16 * mid, fl, 1.5, C[0], (50, 420), .05), ((.95 * coarse * d ** .6 * (1 + .30 * bed) + .10 * mid) * sig((d - .10 + .06 * mid) / .05), fl + .05 * mid, .7, C[1], (24, 260), .08), ((.20 + .75 * (1 - coarse) * (1 + .38 * bed) + .9 * np.exp(-(near / 5) ** 2)) * (.45 + .75 * d) * sig((d - rim) / .025) + .06 * fine * (d > .1), fl - .03, .4, C[2], (40, 480), .05)]
    for k, (t, a, w, c, l, turn) in enumerate(T): S += clip(lay(np.clip(t, 0, 1.05) * on, a, w, c, 400000, l, turn, 60 + k + sd), al.buffer(-w * .35))
    if over: S = [dict(q, p=A(size) - q["p"]) for q in S]
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .15), size, boxes
def s1(): return silt(7, boxes=((130, 160), (330, 170), (420, 250)))
V3 = ("#E8BC9C", "#5F8F3E", "#46308A")
def s2(): return silt(326, (420., 594.), 1., (0., 0.), .3, C=V3, base=(420., 594.), maker=big, boxes=((230, 280), (300, 210), (30, 300)))
def s3(): return silt(332, (420., 594.), 1., (0., 0.), .3, C=V3, base=(420., 594.), maker=big, boxes=((230, 220), (60, 420), (320, 160)))
def s4(): return silt(326, (420., 594.), 1.13, (22., -52.), .3, C=V3, base=(420., 594.), maker=big, boxes=((250, 350), (60, 330), (20, 480)))
Q3 = ("#A9D3CE", "#D8842B", "#43308C")
def s5(): return silt(326, (420., 594.), 1., (0., 0.), .3, C=Q3, base=(420., 594.), maker=big, over=True, boxes=((130, 270), (330, 230), (20, 420)))
def grounded(S, pale, share=.72, reach=2.1):
    "Fine lines need pale ink under them; those that hang free go."
    g = unary_union([shapely.LineString(q["p"]).buffer(reach) for q in S if q["c"] == pale]); shapely.prepare(g); out = [q for q in S if q["c"] == pale or shapely.contains_xy(g, *q["p"].T).mean() >= share]; print("loose", len(S) - len(out)); return out
def s6(): S, z, b = s5(); return grounded(S, Q3[0]), z, ((230, 440), (330, 330), (300, 130))
def bodied(S, pale, reach=1.6, least=2.0):
    "Keep only what belongs to a body: the pale ink closed up, then opened, so a single stroke standing apart vanishes."
    b = unary_union([shapely.LineString(q["p"]).buffer(reach) for q in S if q["c"] == pale]).buffer(-least).buffer(least + .1); b = unary_union([q for q in shapely.get_parts(b) if q.area > 90]); return [q for q in clip(S, b) if along(q["p"])[-1] > 2.5]
def s7(): S, z, b = s5(); S = bodied(S, Q3[0]); return S, z, ((230, 440), (330, 330), (300, 130))
def s8():
    S, z, _ = s5(); S = grounded(S, Q3[0], .6); b = unary_union([shapely.LineString(q["p"]).buffer(1.6) for q in S if q["c"] == Q3[0]]).buffer(-2.).buffer(2.6); shapely.prepare(b); T = [q for q in S if shapely.contains_xy(b, *q["p"].T).mean() > .4]; print("apart", len(S) - len(T)); return T, z, ((230, 440), (330, 330), (60, 200))
def s9():
    "s8 without the three threads between the two lowest banks."
    S, z, b = s8(); g = shapely.box(0, 0, *z).difference(shapely.box(234, 505.6, 270, 521.6)); T = [q for q in clip(S, g) if along(q["p"])[-1] > 2]; print("cut", len(S), len(T)); return T, z, b
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__" and sys.argv[1] != "look": [go(n) for n in sys.argv[1:]]
