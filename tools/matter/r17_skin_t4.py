from r17_skin_hide import *
from r17_skin_u import dice
from r17_skin_t2 import pool
from scipy.ndimage import distance_transform_edt, maximum_filter
import sys, time
GR = [("#E0A79C", 1.5), ("#A9B79B", 1.5)]; UN = [("#A8323F", .5), ("#2F7364", .5), ("#B07A34", .5)]; DE = [("#4A1626", .3), ("#12322F", .3)]
def hairy(h, f, share, seed, light=-2.2, furry=(), pens=(GR, UN, DE), k=(1.5, 1.15, .6), th0=None, over=7., big=1.):
    """The hide gets its nap. share(X, Y) in places of the uncut hide -> three colour pools (pink-madder, sage-green, ochre). furry: places (x, y, r) where hairs may hang over the knife's edge."""
    m = h.maps(f); on = m["on"]; n2, n3 = cloud(f.shape, 60, seed + 1, 2), cloud(f.shape, 15, seed + 2, 2); a0 = (1.2 + .5 * n2) if th0 is None else th0(m["X"], m["Y"]); u, v = np.cos(a0), np.sin(a0); F_ = m["F"]; tx, ty = F_[0, 0] * u + F_[0, 1] * v, F_[1, 0] * u + F_[1, 1] * v; l = np.hypot(tx, ty) + 1e-6; tx, ty = tx / l, ty / l; c, z = np.cos(m["pull"]), np.sin(m["pull"]); sg = np.sign(c * tx + z * ty); w = ease(np.clip(m["an"] * 1.6 - .35, 0, 1)); f.th = np.arctan2(ty * (1 - w) + sg * z * w, tx * (1 - w) + sg * c * w) + .14 * n3
    J = m["J"] / np.median(m["J"][on]); crush = np.clip(np.log2(1 / J.clip(.05)) / 2.2, 0, 1) * on; thin = np.clip(np.log2(J.clip(.05)) / 1.6, 0, 1); d = distance_transform_edt(on); sh = gaussian_filter(.5 - .5 * np.cos(f.th - light), 1.5); fit_ = lambda W: np.minimum(W, 1.1 * d + 1.2) * big; ln = lambda L_: L_ * (1 + .5 * w) * (1 - .55 * crush) * big
    P = [p + .08 for p in share(m["X"], m["Y"])]; P = dragged(P, f.th, 45, seed=seed); t = sum(P); P = [p / t for p in P]; B = on * 1.; S = dye(wool(f, B * k[0] * (1.1 - .4 * sh), 1.5, ln(17), fit_(8), 1.6, seed, .08), pens[0], lambda X, Y: [.1 + at(P[0], X, Y) + .6 * at(P[2], X, Y), .1 + at(P[1], X, Y) + .35 * at(P[2], X, Y)])
    S += dye(wool(f, B * k[1] * (.16 + 1.15 * sh ** 1.5 + .7 * crush) * (1 - .6 * thin) * (1 + .3 * n3).clip(.2), .5, ln(11), fit_(4.6), .7, seed + 3, .11 + .9 * crush, wob=.25 + .9 * crush), pens[1], lambda X, Y: [at(p, X, Y) ** 1.4 for p in P])
    S += dye(wool(f, B * k[2] * (.05 + sh ** 2.8 + 1.1 * crush) * (1 - .5 * thin) * (1 + .4 * n3).clip(.1), .3, ln(13), fit_(3.4), .52, seed + 5, .12 + crush, wob=.3 + crush), pens[2], lambda X, Y: [at(P[0], X, Y) + .6 * at(P[2], X, Y), at(P[1], X, Y) + .3 * at(P[2], X, Y)])
    g = h.shape(); z = unary_union([g] + [shapely.Point(a, b).buffer(r).intersection(g.buffer(over)) for a, b, r in furry]); return clip(S, z.buffer(-.15)), g, m
def one(seed=103, turn=0, box=(28, 24, 364, 546), sz=(420, 594), **kw):
    t0 = time.time(); h = dice(seed, slack=.80, ns=(0, 2), big=1.5).turn(turn).fit(box); f = Field(sz); c = h.scrap.centroid; n = cloud(f.shape, 50, seed, 2); sh = lambda X, Y: [ease(np.clip(.5 - (X - c.x) / 150 - (Y - c.y) / 260 + .35 * n, 0, 1)), ease(np.clip(.45 + (X - c.x) / 150 + (Y - c.y) / 300 - .35 * n, 0, 1)), .6 * np.exp(-((X - c.x + .7 * (Y - c.y)) / 38 + .7 * n) ** 2)]
    S, g, m = hairy(h, f, sh, seed, **kw); print("s", round(time.time() - t0, 1), "J", np.percentile(m["J"][m["on"]], [2, 50, 98]).round(2), "area", round(g.area)); return L.crop(S, (9, 9, sz[0] - 18, sz[1] - 18)), g, sz
def a(): S, g, sz = one(); return S, [(130, 60), (270, 150), (200, 330)], sz
import pickle
CACHE = L.OUT / T / "work" / "hides"
def hide_of(seed, turn, box, **kw):
    f = CACHE / f"{seed}-{turn}-{'-'.join(str(b) for b in box)}.pkl"; CACHE.mkdir(parents=True, exist_ok=True)
    if f.exists(): return pickle.loads(f.read_bytes())
    h = dice(seed, slack=.80, ns=(0, 2), big=1.5).turn(turn).fit(box); f.write_bytes(pickle.dumps(h)); return h
def hairy2(h, f, share, seed, light, calm, felt, pens=(GR, UN, DE), k=(1.2, .74, .33), pins=(), over=9., flow=None, comb=.026, wet=1., amount=None):
    "calm, felt: maps 0..1 of the sheet, where the hide is combed thin and where it is crushed. The hair in between answers the light."
    m = h.maps(f); on = m["on"]; n2, n3 = cloud(f.shape, 60, seed + 1, 2), cloud(f.shape, 15, seed + 2, 2); a0 = 1.2 + .5 * n2; u, v = np.cos(a0), np.sin(a0); F_ = m["F"]; tx, ty = F_[0, 0] * u + F_[0, 1] * v, F_[1, 0] * u + F_[1, 1] * v; l = np.hypot(tx, ty) + 1e-6; tx, ty = tx / l, ty / l; c, z = np.cos(m["pull"]), np.sin(m["pull"]); sg = np.sign(c * tx + z * ty); w = ease(np.clip(m["an"] * 1.6 - .35 + .4 * calm, 0, 1)); f.th = np.arctan2(ty * (1 - w) + sg * z * w, tx * (1 - w) + sg * c * w) + .12 * n3 * (1 - .6 * calm)
    d = distance_transform_edt(on); sh = gaussian_filter(.5 - .5 * np.cos(f.th - light), 1.5); tight = np.clip(maximum_filter(d, 17) / 9., .22, 1); B0 = on * tight * (1 if amount is None else amount); fit_ = lambda W: np.minimum(W, 1.1 * d + 1.2); ln = lambda L_: L_ * (1 + .7 * calm) * (1 - .5 * felt); P = [p + .07 for p in share(m)]; P = dragged_in(on, P, f.th, 60, seed=seed); t = sum(P); P = [p / t for p in P]; B = B0
    S = dye(wool(f, B * k[0] * wet * (1.15 - .45 * felt + .35 * calm), 1.5, ln(17) * (1 - .25 * calm), fit_(6.5), 1.38, seed, .07), pens[0], lambda X, Y: [.06 + at(P[0], X, Y) + .6 * at(P[2], X, Y), .06 + at(P[1], X, Y) + .35 * at(P[2], X, Y)])
    S += dye(wool(f, B * k[1] * (.10 + 1.2 * sh ** 1.4 * (1 - .9 * calm) + .62 * felt) * (1 + .3 * n3).clip(.2), .5, ln(11), fit_(4.6), .72, seed + 3, .10 + .9 * felt, wob=.2 + .9 * felt), pens[1], lambda X, Y: [at(p, X, Y) ** 1.4 for p in P])
    S += dye(wool(f, B * k[2] * (.10 * (1 - calm) + sh ** 2.6 * (1 - .95 * calm) + 1.05 * felt) * (1 + .4 * n3).clip(.1), .3, ln(13), fit_(3.4), .52, seed + 5, .11 + felt, wob=.25 + 1.3 * felt), pens[2], lambda X, Y: [at(P[0], X, Y) + .6 * at(P[2], X, Y), at(P[1], X, Y) + .3 * at(P[2], X, Y)])
    if comb:
        q = combed(f, B * comb * (.12 + calm) * (1 + .7 * n3).clip(.05) * (1 - felt), 18, 75, seed + 8, .05, on); S += [dict(s_, p=s_['p']) for s_ in dye(q, [pens[1][0], pens[1][1], pens[2][0], pens[1][2]], lambda X, Y: [at(P[0], X, Y) ** 1.2, at(P[1], X, Y) ** 1.2, .22 + 0 * X, .5 * at(P[2], X, Y)], 1)]
    g = h.shape(); shapely.prepare(g); z = unary_union([g] + [shapely.Point(a, b).buffer(r).intersection(g.buffer(over)) for a, b, r in _peaks(felt)]); S = clip(S, z.buffer(-.12))
    for q, (vert, n, L_, sp) in enumerate(pins):
        o = h.drawn_in(vert, n, L_, sp, seed + q); S += [line(p, *(((.5, pens[1][i % 2][0]) if i % 3 else (.3, pens[2][i % 2][0])) if i % 5 else (1.5, pens[0][i % 2][0])), .02) for i, p in enumerate(o)]
    return S, g, m
def _peaks(felt): j, i = np.unravel_index(np.argmax(felt), felt.shape); return [(i, j, 34.)] if felt.max() > .3 else []
def b(turn=0, box=(26, 22, 368, 550), sz=(420, 594), seed=103):
    h = hide_of(seed, turn, box); f = Field(sz); x, y = f.x, f.y; v = list(h.fix); xs = h.x[v]; n = cloud(f.shape, 50, seed, 2); c = h.scrap.centroid; pk = A([382., 200.]); print("pins", [(i, h.x[i].round().tolist()) for i in v][:60:6]); felt = np.exp(-(np.hypot((x - pk[0]) / 62, (y - pk[1]) / 78) + .22 * n).clip(0) ** 1.7); arcside = ease(np.clip(1.25 - (x - (150 + .26 * y)) / 120 - .25 * n, 0, 1)) * (y < 470); calm = (arcside * (1 - felt)).clip(0, 1)
    ends = [int(np.argmin(np.hypot(*(h.x - A(q)).T))) for q in ((258, 540), (30, 38))]; X, Y = h.X.T; e = lambda m: [ease(np.clip(.62 - (x - 200) / 330 - (y - 200) / 560 + .3 * n, 0, 1)), ease(np.clip(.30 + (x - 200) / 330 + (y - 200) / 500 - .3 * n, 0, 1)), .55 * np.exp(-((x - 235 + .35 * (y - 240)) / 48 + .8 * n) ** 2)]
    S, g, m = hairy2(h, f, e, seed, -2.2, calm, felt, pins=[(ends[0], 34, 90, .16), (ends[1], 20, 70, .2)]); return L.crop(S, (9, 9, sz[0] - 18, sz[1] - 18)), [(130, 110), (230, 210), (335, 170)], sz
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(crops("t4-" + n, r[0], r[2] if len(r) > 2 else L.A2, r[1]))
