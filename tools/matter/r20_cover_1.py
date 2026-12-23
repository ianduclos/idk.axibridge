"c01. Rolled sheets under one lamp. The metal rolls over at every edge, so the lamp comes back as a swelling, tightening white along the edges that face it; where a sheet is bent inside, once more there."
from r20_cover_forms import *
from r20_cover_forms import _gf0, _edt, _g1
FLAT = (100, 14, 150, 20, 32); LAMP = np.radians(-118)
# outline, how wide the edge rolls (mm), a second bend inside: point, direction (deg), how fast, how strong; the sheet's own darkness
HEAPS = {
 "e": ((594, 420), [(rect(-60, -60, 660, 480), 60, (30, 30, 60, 170, .62), .05),
    (soft((96, 490, .02, 4), (70, 230, .40, 70), (300, 84, 0, 46), (670, 16, 0, 4), (670, 490, 0, 4)), 150, (190, 330, 20, 150, .34), .1),
    (soft((230, 490, -.16, 4), (322, 262, -.20, 3), (500, 300, .20, 50), (670, 190, 0, 4), (670, 490, 0, 4)), 96, (560, 470, 80, 150, .5), .3),
    (soft((-60, 330, -.10, 4), (110, 372, .42, 26), (120, 490, 0, 4), (-60, 490, 0, 4)), 50, (0, 420, 70, 130, .3), .2),
    (soft((372, -60, -.10, 4), (462, 142, .30, 34), (670, 30, 0, 4), (670, -60, 0, 4)), 64, (560, 10, 30, 110, .62), .2)]),
 "e1": ((594, 420), [(rect(-60, -60, 660, 480), 60, (30, 30, 60, 170, .62), .05),
    (soft((96, 490, .02, 4), (70, 230, .40, 70), (300, 84, 0, 46), (670, 16, 0, 4), (670, 490, 0, 4)), 150, (190, 330, 20, 150, .34), .1),
    (soft((230, 490, -.16, 4), (322, 262, -.20, 3), (500, 300, .20, 50), (670, 190, 0, 4), (670, 490, 0, 4)), 96, (560, 470, 80, 150, .5), .3),
    (soft((-60, 330, -.10, 4), (110, 372, .42, 26), (120, 490, 0, 4), (-60, 490, 0, 4)), 50, (0, 420, 70, 130, .3), .2),
    (soft((250, -60, .04, 4), (330, 60, .16, 30), (520, 128, .30, 60), (640, -60, 0, 4)), 70, (440, 30, 20, 110, .6), .26)]),
 "e2": ((594, 420), [(rect(-60, -60, 660, 480), 60, (30, 30, 60, 170, .62), .05),
    (soft((96, 490, .02, 4), (70, 230, .40, 70), (300, 84, 0, 46), (670, 16, 0, 4), (670, 490, 0, 4)), 150, (190, 330, 20, 150, .34), .1),
    (soft((230, 490, -.16, 4), (322, 262, -.20, 3), (500, 300, .20, 50), (670, 190, 0, 4), (670, 490, 0, 4)), 96, (560, 470, 80, 150, .5), .3),
    (soft((-60, 330, -.10, 4), (110, 372, .42, 26), (120, 490, 0, 4), (-60, 490, 0, 4)), 50, (0, 420, 70, 130, .3), .2),
    (soft((330, -60, .0, 4), (420, 120, .26, 60), (590, 128, .06, 60), (680, 40, 0, 4), (680, -60, 0, 4)), 70, (520, 40, 20, 110, .6), .26)]),
 "e3": ((594, 420), [(rect(-60, -60, 660, 480), 60, (30, 30, 60, 170, .62), .05),
    (soft((96, 490, .02, 4), (70, 230, .40, 70), (300, 84, 0, 46), (670, 16, 0, 4), (670, 490, 0, 4)), 150, (190, 330, 20, 150, .34), .1),
    (soft((230, 490, -.16, 4), (322, 262, -.20, 3), (500, 300, .20, 50), (670, 190, 0, 4), (670, 490, 0, 4)), 96, (560, 470, 80, 150, .5), .3),
    (soft((-60, 330, -.10, 4), (110, 372, .42, 26), (120, 490, 0, 4), (-60, 490, 0, 4)), 50, (0, 420, 70, 130, .3), .2),
    (soft((400, -60, .06, 4), (470, 176, .34, 16), (690, 150, 0, 4), (690, -60, 0, 4)), 80, (560, 60, 20, 120, .6), .26)]),
}
def tone(key, M=None):
    size, P = HEAPS[key]; M = M or Mat(size, 10.); shp = M.x.shape; own = np.zeros(shp, int); L = np.zeros(shp); an = np.zeros(shp); occ = np.zeros(shp); flat = np.zeros(shp); h = 2.; k = 4; up = lambda F: map_coordinates(F, [M.y / h - .5, M.x / h - .5], order=1, mode="nearest")
    for q, (g, R, (bx, by, bd, bl, ba), room) in enumerate(P):
        shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y); m = on.astype(int)
        if q: f = _gf0(seep(m, R), 1.2); gy, gx = np.gradient(f, h); n = np.hypot(gx, gy) + 1e-9; roll = up(np.exp(-1.25 * f) * np.clip(n * R, 0, 1)); face = -(up(gx / n) * np.cos(LAMP) + up(gy / n) * np.sin(LAMP)); tan = up(np.cos(2 * (np.arctan2(gy, gx) + np.pi / 2))), up(np.sin(2 * (np.arctan2(gy, gx) + np.pi / 2)))
        if q: deep_ = _edt(on) * H; ix = _edt(~(deep_ >= 7.5), return_distances=False, return_indices=True); near = on & (deep_ < 7.5); fix = lambda F: np.where(near, F[ix[0], ix[1]], F); sm_ = lambda F: _gf0(np.where(on, F, 0), 7) / np.maximum(_gf0(on.astype(float), 7), .02); roll, face, tan = fix(roll), fix(face), (fix(tan[0]), fix(tan[1])); roll, face = sm_(roll), sm_(face)
        else: roll = np.zeros(shp); face = np.zeros(shp); tan = (np.ones(shp), np.zeros(shp))
        c, s_ = np.cos(np.radians(bd)), np.sin(np.radians(bd)); u = ((M.x - bx) * c + (M.y - by) * s_) / bl; v = (-(M.x - bx) * s_ + (M.y - by) * c) / bl; bend = u + .35 * v ** 2                                  # a slow hollow across the sheet
        s = roll * face; lamp = s > .4; glow = np.exp(-np.clip(.4 - s, 0, 9) / .13); inner = ba * np.exp(-(bend / .3) ** 2) * np.exp(-(v / 1.1) ** 2) * (1 - np.clip(roll * 1.3, 0, 1)); back = .34 * np.exp(-((s + .62) / .13) ** 2)
        l = np.clip(room + .84 * glow + .8 * inner + back - .12 * np.clip(-s, 0, 1), 0, .97); l = np.where(lamp, 1.6, l)
        w = _gf0(on.astype(float), 34); w2 = _gf0(on.astype(float), 9); occ = np.where(on, 0, np.maximum(occ, np.clip(1.0 * w + .6 * w2, 0, 1))) if q else occ; L = np.where(on, l, L); own = np.where(on, q, own); flat = np.where(on, np.radians(FLAT[q]) + .22 * v, flat)
        a2 = np.radians(bd) + np.pi / 2 + .7 * v * 1; k_ = np.clip(roll * 2.2 - .25, 0, 1); bl_ = lambda F: _gf0(np.where(on, F, 0), 16) / np.maximum(_gf0(on.astype(float), 16), .02); an = np.where(on, .5 * np.arctan2(bl_(k_ * tan[1] + (1 - k_) * np.sin(2 * a2)), bl_(k_ * tan[0] + (1 - k_) * np.cos(2 * a2))), an)
    E = _edt(np.pad(np.zeros((1, 1), bool), 0)) if 0 else None; full = L > 1.2; L = np.clip(L, 0, 1) * (1 - .8 * occ); return size, M, own, L, full, an, flat
if __name__ == "__main__" and "plan" in sys.argv:
    from PIL import Image
    ims = []
    for k_ in (sys.argv[2:] or HEAPS): size, M, own, L, w, an, occ = tone(k_); v = np.where(w, 1., .1 + .72 * L); im = Image.fromarray((np.clip(v, 0, 1) * 255).astype(np.uint8)); im.thumbnail((900, 900)); ims.append(im)
    Z = Image.new("L", (1820, sum(max(i.height for i in ims[j:j + 2]) + 12 for j in range(0, len(ims), 2))), 128); y = 0
    for j in range(0, len(ims), 2):
        for i, m in enumerate(ims[j:j + 2]): Z.paste(m, (i * 912, y))
        y += max(i.height for i in ims[j:j + 2]) + 12
    Z.save(WK / "1-plan.png")
def a(key="e", PENS=(("#9D92AC", 1.), ("#27423E", .7)), long=((11, 80), (9, 46)), cw=True):
    size, M, own, L, white, an, occ = tone(key); E = np.min([np.where(own == q, _edt(np.pad(own == q, 20, mode="edge"))[20:-20, 20:-20] * H, 1e3) for q in range(own.max() + 1)], 0); D = 1 - L; wear = M.fract(80, 91, 3)
    x = [np.interp(D, [.02, .2, .45, .75, 1], [.1, .3, .7, .95, 1.]) * (1 + .05 * wear), np.interp(D, [.16, .32, .5, .7, .88, 1], [0, .08, .26, .58, .9, 1.1]) * (1 + .08 * wear)]; S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, long)): S += long_(np.where((E > .5 * w) & ~white, x[i], 0).clip(0, 1.1) * M.on, occ + (.1, 0)[i], w, c, (500000, 900000)[i], lg, (.05, .06)[i], 3 + i, (1.8, 1.5)[i])
    return stand(crop(S, (10, 10, size[0] - 20, size[1] - 20)), size, cw) if size[0] > size[1] else (crop(S, (10, 10, size[0] - 20, size[1] - 20)), size)
if __name__ == "__main__" and "a" in sys.argv: S, z = a(sys.argv[-1]); look10("1-" + sys.argv[-1], S, z, [(200, 250)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a("e3"); L18.save("c01-rolled", S, "Four bent metal sheets on a dark one, under one lamp. The metal rolls over at its edges, so the lamp comes back as one white shape that bulges, tightens and runs out taut. Two inks, few and long marks; the light is the bare paper.", T10, z)
