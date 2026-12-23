"""d03. One thin shape across the sheet that carries everything (r18 a16 without its ground): nearly geometric, straight runs, one tight arc, a pinch, ends that do something. A skin grows in from both edges until the two meet in a dark seam; where it is too wide for them it stays open.
python r21_cover_2.py plan | name | keep"""
from r20_cover_forms import *
from r20_cover_forms import _gf0, _edt, _g1
from r21_cover_1 import look11, T11
WK = L18.OUT / T11 / "work"; Lz, St = (594, 420), (420, 594)
def band(pts, size):
    "A thin shape from its two edges, each a list of (x, y, b): down one side, back up the other."
    return soft(*[(*p, 0) if len(p) == 3 else p for p in pts])
SH = {
 "e": (St, soft((20, -40, 0, 0), (128, -40, 0, 0), (480, 150, 0, 0), (480, 236, 0, 0), (110, 352, .17, 0), (352, 640, 0, 0), (232, 640, .10, 0), (84, 346, 0, 0), (352, 190, 0, 0))),
 "f": (St, soft((250, -40, 0, 0), (372, -40, 0, 0), (150, 300, 0, 0), (480, 262, 0, 0), (480, 300, .12, 0), (196, 640, 0, 0), (96, 640, .03, 0), (300, 318, 0, 0), (58, 344, 0, 0))),
 "g": (Lz, soft((-40, 62, 0, 0), (330, 208, 0, 0), (322, -40, 0, 0), (420, -40, .06, 0), (354, 236, -.16, 0), (640, 330, 0, 0), (640, 400, .19, 0), (330, 252, 0, 0), (-40, 176, 0, 0))),
 "h": (Lz, soft((-40, 300, 0, 0), (240, 96, -.05, 2), (258, 292, 0, 0), (470, -40, 0, 0), (600, -40, .13, 0), (272, 372, 0, 0), (228, 372, .04, 0), (212, 156, 0, 0), (-40, 400, 0, 0))),
 "i": (St, soft((-40, 40, 0, 0), (480, 128, 0, 0), (480, 160, 0, 0), (168, 214, .0, 0), (262, 640, 0, 0), (150, 640, .09, 0), (140, 208, 0, 0), (-40, 150, 0, 0))),
 "j": (Lz, soft((-40, 196, 0, 0), (404, 46, 0, 0), (292, 238, -.21, 0), (640, 214, 0, 0), (640, 372, .185, 0), (268, 258, 0, 0), (336, 112, 0, 0), (-40, 300, 0, 0))),
}
def a(key="j", PENS=(("#D5D0C2", 1.5), ("#BC9C52", 1.), ("#558C90", 1.), ("#2A2D4F", .7)), deep=34., sd=4, long=((5, 22), (4, 18), (3, 15), (2.5, 12))):
    size, g = SH[key]; M = Mat(size, 10.); shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y); pad = lambda m: np.pad(m, 60, mode="edge"); d = _edt(pad(on)) * H; ds = _gf0(d, 1.5); gy, gx = np.gradient(ds, H); mid_ = (np.hypot(gx, gy) < .8) & (d > 1.5); jx = _edt(~mid_, return_distances=False, return_indices=True); half = d[jx[0], jx[1]]; seam = _edt(~mid_) * H; cut = lambda F: F[60:-60, 60:-60]; d, half, seam, gx, gy = map(cut, (d, half, seam, gx, gy)); half = _gf0(np.where(on, half, 0), 8) / np.maximum(_gf0(on.astype(float), 8), .02)
    big, mid, fine = M.fract(120, sd, 2), M.fract(26, sd + 2, 3), M.fract(6, sd + 5, 3); full = np.clip(half, 4., deep * (1 + .16 * big)); f = d / full * np.exp(-.13 * big - .10 * mid - .05 * fine); b = lambda c, w: np.exp(-((f - c) / w) ** 2); nrm = np.arctan2(gy, gx); sm = .5 * np.arctan2(_gf0(np.sin(2 * nrm) * on, 9), _gf0(np.cos(2 * nrm) * on, 9)); spot = sig((fine + .5 * mid - 1.25) / .22) * (full > 14) * (f < .8); open_ = sig((1.04 - f) / .035) * 1.
    wide = np.clip((half - 9) / 12, 0, 1)
    x = [(.75 * sig((f - .62) / .08) ) * open_, (.84 * sig((f - .5) / .06) * sig((.98 - f) / .06) + .12 * spot) * (1 + .12 * mid), (.8 * b(.36, .17) + .14 * spot) * (1 + .12 * fine), .92 * np.exp(-(np.clip(f, 0, 9) / .16) ** 1.7) * (1 + .1 * fine) + .34 * b(.57, .04) * wide * np.clip(.6 + .7 * mid, 0, 1.3) + .34 * spot * b(.42, .2) + .6 * np.exp(-(seam / .55) ** 2) * (half < 24) * (half > 6)]
    rim = nrm + np.pi / 2; ang = [nrm + .35 * mid, nrm + .2 * mid, nrm + .16 * fine, np.where(d < 1.4, rim, np.where((seam < 1.3) & (half > 6) & (half < 24), sm + np.pi / 2, nrm + .12 * fine))]; S = []
    for i, ((c_, w), lg) in enumerate(zip(PENS, long)): S += long_(np.where(on & (d > .52 * w + .1), x[i], 0).clip(0, 1.05) * M.on, ang[i], w, c_, (400000, 600000, 700000, 1200000)[i], lg, .09, 3 + i, (2., 1.5, 1.4, 1.1)[i])
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and sys.argv[1] in SH: S, z = a(sys.argv[1]); look11("2-" + sys.argv[1], S, z, [(290, 60), (250, 220)])
if __name__ == "__main__" and sys.argv[1] == "plan":
    import r20_cover_forms as F; F.WK = WK; plainset({k: (z, [g]) for k, (z, g) in SH.items()}, "2-plan.png", 4)
if __name__ == "__main__" and sys.argv[1] == "keep": S, z = a("j"); L18.save("d03-one-thin-shape", S, "One thin shape and nothing else: a long straight taper, a sharp elbow, almost nothing, then an arc that swells off the paper. A skin grew in from both edges until the two met; where the shape is too wide for them it stayed open.", T11, z)
