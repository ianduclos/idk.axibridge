"""d01, d02. Bent metal sheets under one lamp again (the light of r19 b03, laid with long marks), but the outlines have a temper: calm for very long, then a few centimetres where everything happens, a dead straight run, a tight arc, an end that does something.
python r21_cover_1.py plan [names] | a name | keep1 | keep2"""
from r20_cover_forms import *
from r20_cover_forms import _gf0, _edt, _g1
T11 = "r21-cover"; WK = L18.OUT / T11 / "work"
def look11(name, S, z, boxes=()):
    f = [L18.look(name + "-all", S, T11, z)] + [L18.look(f"{name}-{i}", S, T11, z, box=(*b, 90, 68)) for i, b in enumerate(boxes)]; print(*f, sep="\n")
# outline | cone's point | where the lamp sits (rad) | bend | curl | how dark the room is | warm
BIG = rect(-60, -60, 660, 660)
HEAPS = {
 # one huge sheet with a straight back; where the straight ends it all happens at once, then one calm arc takes it off the paper. A claw comes down and stops a hair short
 "a": ((594, 420), [(BIG, (700, -300), 2.25, 3.2, .0004, .10, .3),
    (soft((-40, 368, 0, 0), (268, 182, -.22, 0), (304, 196, .04, 0), (330, 104, -.16, 0), (344, 160, .34, 1), (378, 150, -.1, 0), (372, 120, .24, 2), (566, 470, 0, 0), (-40, 470, 0, 0)), (300, -60), 1.72, 2.6, .0010, .16, .1),
    (soft((430, -40, -.12, 0), (384, 100, .5, 0), (398, 106, -.2, 0), (408, 84, -.15, 0), (640, -40, 0, 0)), (520, 330), -1.86, 3.0, -.0012, .22, .6)]),
 "a2": ((594, 420), [(BIG, (700, -300), 2.25, 3.2, .0004, .10, .3),
    (soft((-40, 326, 0, 0), (344, 214, .3, 0), (330, 180, -.1, 0), (396, 120, -.14, 0), (384, 176, .4, 1), (412, 182, 0, 0), (420, 160, .26, 2), (520, 470, 0, 0), (-40, 470, 0, 0)), (260, -60), 1.60, 2.6, .0010, .16, .1),
    (soft((150, -40, .02, 0), (376, 108, -.3, 0), (352, 112, 0, 0), (40, -40, 0, 0)), (120, 330), -.98, 3.4, -.0012, .24, .6)]),
 # standing: a straight edge from top to bottom, the other side one calm arc that breaks into points low down; a long spike comes in from the right and nearly meets one of them
 "c": ((420, 594), [(BIG, (560, 760), -2.3, 3.0, .0004, .1, .4),
    (soft((92, -40, 0, 0), (270, -40, .18, 0), (330, 356, -.12, 2), (272, 392, -.2, 0), (352, 430, .1, 0), (306, 436, -.4, 1), (300, 462, .2, 0), (268, 452, 0, 0), (190, 640, 0, 0), (146, 640, 0, 0)), (-120, 260), .04, 4.2, .0006, .18, .1),
    (soft((460, 250, -.1, 0), (357, 427, 0, 0), (460, 356, 0, 0)), (300, 640), -1.15, 3.0, .001, .24, .8)]),
 "c2": ((420, 594), [(BIG, (-160, 720), -.9, 3.0, .0004, .1, .4),
    (soft((40, 640, 0, 0), (118, 250, -.2, 0), (76, 226, .12, 0), (128, 168, -.16, 0), (116, 204, .36, 1), (148, 214, 0, 0), (150, 186, .2, 2), (460, 60, 0, 0), (460, 640, 0, 0)), (520, 330), 3.06, 3.6, -.0008, .16, .1),
    (soft((-40, 40, .04, 0), (124, 158, -.12, 0), (-40, 120, 0, 0)), (200, 400), -2.1, 3.2, .001, .24, .8)]),
 "a3": ((594, 420), [(BIG, (700, -300), 1.93, 2.7, .0004, .12, .3),
    (soft((-40, 334, 0, 0), (330, 226, .28, 0), (322, 196, -.08, 0), (424, 108, -.12, 0), (398, 178, .34, 1), (424, 188, 0, 0), (440, 158, .25, 2), (536, 470, 0, 0), (-40, 470, 0, 0)), (230, -80), 1.52, 2.7, .0010, .12, .1),
    (soft((96, -40, .02, 0), (352, 116, -.3, 0), (326, 116, 0, 0), (-30, -40, 0, 0)), (120, 330), -.62, 3.0, -.0012, .26, .6)]),
 "a4": ((594, 420), [(BIG, (700, -300), 1.90, 2.4, .0004, .12, .3),
    (soft((-40, 372, 0, 0), (392, 231, -.16, 0), (414, 236, 0, 0), (418, 210, -.13, 0), (338, 146, -.09, 0), (430, 178, .10, 0), (456, 186, 0, 0), (462, 200, .20, 2), (548, 480, 0, 0), (-40, 480, 0, 0)), (230, -80), 1.46, 2.7, .0010, .12, .1),
    (soft((90, -40, .03, 0), (344, 112, 0, 0), (350, 126, .02, 0), (-40, 30, 0, 0)), (160, 420), -.72, 3.0, -.0012, .26, .6)]),
 "a5": ((594, 420), [(BIG, (700, -300), 1.98, 2.4, .0004, .12, .3),
    (soft((-40, 300, 0, 0), (300, 262, .2, 0), (296, 240, 0, 0), (322, 244, -.2, 0), (282, 150, -.12, 0), (356, 226, .3, 1), (384, 216, -.1, 0), (396, 178, .16, 2), (536, 480, 0, 0), (-40, 480, 0, 0)), (230, -80), 1.46, 2.7, .0010, .12, .1),
    (soft((150, -40, .04, 0), (276, 116, 0, 0), (268, 124, .03, 0), (20, -40, 0, 0)), (160, 420), -.72, 3.0, -.0012, .26, .6)]),
 "cp": ((420, 594), [(soft((92, -40, 0, 0), (270, -40, .18, 0), (330, 356, -.12, 2), (272, 392, -.2, 0), (352, 430, .1, 0), (306, 436, -.4, 1), (300, 462, .2, 0), (268, 452, 0, 0), (190, 640, 0, 0), (146, 640, 0, 0)), (-140, 330), -.17, 3.6, .0006, .18, .1),
    (soft((460, 250, -.1, 0), (357, 427, 0, 0), (460, 356, 0, 0)), (300, 640), -1.15, 3.0, .001, .24, .8)]),
 "cq": ((420, 594), [(soft((58, -40, 0, 0), (250, -40, .19, 0), (336, 330, -.10, 2), (262, 372, -.24, 0), (372, 416, .08, 0), (318, 428, -.42, 1), (306, 462, .24, 0), (262, 446, 0, 0), (212, 640, 0, 0), (150, 640, 0, 0)), (-150, 420), -.40, 3.4, .0007, .14, .1),
    (soft((460, 196, -.12, 0), (378, 412, 0, 0), (460, 330, 0, 0)), (300, 640), -1.12, 3.0, .001, .24, .8)]),
 # on bare paper: a dead straight edge, and an arc pulled so tight that it nearly touches it and then breaks up; a thin blade from below points at the place
 "e": ((420, 594), [(soft((-40, -40, 0, 0), (150, -40, 0, 0), (242, 364, -.2, 0), (206, 362, 0, 0), (212, 392, -.1, 0), (120, 398, -.13, 0), (-40, 590, 0, 0)), (330, 700), -1.95, 3.4, .0008, .14, .1),
    (soft((356, -40, 0, 0), (460, -40, 0, 0), (460, 404, 0, 0), (330, 446, .3, 1), (318, 428, -.07, 0), (214, 500, -.09, 0), (298, 404, .3, 1), (278, 390, .222, 2)), (60, 420), -1.75, 1.7, -.0010, .16, .7),
    (soft((460, 540, .02, 0), (460, 566, 0, 0), (250, 552, 0, 0)), (330, 760), -2.1, 2.0, .001, .1, .2)]),
 "g": ((420, 594), [(soft((-40, 40, .10, 0), (196, 236, 0, 0), (186, 268, -.2, 0), (222, 262, -.1, 0), (190, 318, 0, 0), (172, 306, -.10, 0), (-40, 460, 0, 0)), (330, 700), -2.12, 3.4, .0008, .14, .1),
    (soft((300, -40, 0, 0), (460, -40, 0, 0), (460, 640, 0, 0), (330, 640, 0, 0), (232, 290, -.12, 0), (238, 262, 0, 0), (214, 250, -.10, 0)), (60, 420), -1.42, 2.1, -.0010, .1, .5),
    (soft((-40, 552, .02, 0), (204, 400, 0, 0), (-40, 584, 0, 0)), (60, 760), -2.6, 2.0, .001, .1, .2)]),
 "f": ((420, 594), [(soft((-40, -40, 0, 0), (300, -40, 0, 0), (182, 300, -.26, 0), (150, 288, .2, 1), (142, 316, -.1, 0), (120, 290, 0, 0), (110, 344, -.12, 0), (-40, 420, 0, 0)), (-160, 520), -.86, 3.2, .0008, .14, .1),
    (soft((460, 120, 0, 0), (460, 640, 0, 0), (120, 640, .20, 0), (204, 330, -.3, 0), (236, 340, -.1, 0), (226, 296, 0, 0)), (470, 60), 2.05, 2.8, -.0010, .18, .7),
    (soft((40, 640, .03, 0), (92, 470, 0, 0), (76, 640, 0, 0)), (-60, 560), .06, 3.0, .001, .22, .2)]),
}
def light(key):
    size, P = HEAPS[key]; M = Mat(size, 10.); shp = M.x.shape; own = np.zeros(shp, int); L = np.ones(shp) * 2; an = np.zeros(shp); occ = np.zeros(shp); warm = np.zeros(shp); lit = np.zeros(shp)
    for q, (g, c, t0, k, curl, room, wa) in enumerate(P, 1):
        shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y); dx, dy = M.x - c[0], M.y - c[1]; r = np.hypot(dx, dy); th = np.angle(np.exp(1j * (np.arctan2(dy, dx) - t0))); s = k * (th + curl * (r - 260) + .03 * M.fract(170, 10 * q, 2))
        glow = .8 * np.exp(-np.clip(s - .15, 0, 9) / .5) * (s > 0) + .62 * np.exp(-np.clip(-.15 - s, 0, 9) / .16) * (s < 0); back = .4 * np.exp(-((s + 1.25) / .18) ** 2) + .26 * np.exp(-((s - 1.8) / .45) ** 2); l = np.clip(room * (1 + .5 * np.sin(1.3 * s + q)) + glow + back, 0, .97); l = np.where(np.abs(s) < .15, 1.6, l)
        di = _edt(np.pad(on, 20, mode="edge"))[20:-20, 20:-20] * H; gy, gx = np.gradient(_gf0(np.where(on, np.minimum(di, 12), 0), 2)); face = -(gx * -.45 + gy * -.9) / np.maximum(np.hypot(gx, gy), 1e-6); lit = np.where(on, (di < 1.5) * (face < -.35) * (q > 1 or key in ("d", "cp", "cq", "e", "f", "g")), lit)
        w, w2 = _gf0(on.astype(float), 22), _gf0(on.astype(float), 6); occ = np.where(on, 0, np.maximum(occ, np.clip(1.15 * w + .5 * w2, 0, 1))) if own.any() and key not in ("e", "f", "g") else occ; L = np.where(on, l, L); an = np.where(on, np.arctan2(dy, dx), an); own = np.where(on, q, own); warm = np.where(on, wa * sig((np.abs(s) - .9) / .25), warm)
    full = (L > 1.2) | (own == 0); L = np.clip(L, 0, 1) * (1 - .82 * occ); return size, M, own, np.where(full, 1, L), full | (lit > 0) & (occ < .4), an, warm, occ
INK = {"a5": (("#7488A6", 1.), ("#4E2A35", .7)), "g": (("#8E8B66", .7), ("#2C2948", .7)), "a4": (("#7488A6", 1.), ("#4E2A35", .7)), "a3": (("#7488A6", 1.), ("#4E2A35", .7)), "e": (("#8E8B66", .7), ("#2C2948", .7))}
def a(key, long=((14, 150), (12, 120))):
    size, M, own, L, white, an, warm, occ = light(key); D = 1 - L; wear = M.fract(80, 91, 3); E = np.min([np.where(own == q, _edt(np.pad(own == q, 20, mode="edge"))[20:-20, 20:-20] * H, 1e3) for q in range(own.max() + 1)], 0); ok = (own > 0) & ~white; S = []
    x = [np.interp(D, [.03, .12, .3, .5, .75, 1], [.04, .12, .42, .74, .92, .8]) * (1 - .5 * warm * sig((D - .55) / .06)) * (1 + .05 * wear), np.interp(D, [.16, .34, .52, .72, .88, 1], [0, .08, .28, .62, .92, 1.1]) * (1 + .07 * wear)]
    for i, ((c, w), lg) in enumerate(zip(INK[key], long)): S += long_(np.where(ok & (E > .5 * w), x[i], 0).clip(0, 1.1) * M.on, an + (.07, 0)[i], w, c, (500000, 900000)[i], lg, .025, 3 + i, (1.8 if w > .8 else 1.3, 1.3)[i])
    S = crop(S, (10, 10, size[0] - 20, size[1] - 20))
    if key == "g": S = [dict(q, p=np.c_[q["p"][:, 1], size[0] - q["p"][:, 0]]) for q in S]; size = size[::-1]
    return S, size
if __name__ == "__main__" and "plan" in sys.argv:
    from PIL import Image
    ims = []
    for k_ in (sys.argv[2:] or HEAPS): v = light(k_); im = Image.fromarray((np.where(v[4], 1., .08 + .74 * v[3]) * 255).astype(np.uint8)); im.thumbnail((760, 760)); ims.append(im)
    cols = 2; W_ = 770; hs = [max(i.height for i in ims[j:j + cols]) + 10 for j in range(0, len(ims), cols)]; Z = Image.new("L", (cols * W_, sum(hs)), 128); y = 0
    for j, h_ in zip(range(0, len(ims), cols), hs):
        for i, m in enumerate(ims[j:j + cols]): Z.paste(m, (i * W_, y))
        y += h_
    Z.save(WK / "1-plan.png")
if __name__ == "__main__" and sys.argv[1] in INK: S, z = a(sys.argv[1]); look11("1-" + sys.argv[1], S, z, [{"a3": (340, 130), "a4": (350, 130), "a5": (260, 130), "g": (200, 170), "e": (190, 330)}[sys.argv[1]]])
W1 = "Three bent metal sheets under one lamp. The big one has a dead straight back; where the straight ends a thorn leans back over it into the light, then one long arc carries it off the paper. A blade from the left stops short of it."
W2 = "Heavy dark metal hangs from above, a straight run on one side and an arc on the other; between them, in one small place, it breaks up and nearly meets what comes from below. Two inks on bare paper."
if __name__ == "__main__" and sys.argv[1] == "keep1": S, z = a("a4"); L18.save("d01-the-thorn", S, W1, T11, z)
if __name__ == "__main__" and sys.argv[1] == "keep2": S, z = a("g"); L18.save("d02-nearly-meeting", S, W2, T11, z)
