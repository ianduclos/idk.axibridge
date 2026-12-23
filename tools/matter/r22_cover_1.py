"""e11, e12, e13. One thin, defined shape (or two that nearly touch); a skin grows in from its edges, fast from one side and slow from the other, so the two fronts meet off the middle.
python r22_cover_1.py plan | name | keep name"""
from r20_cover_forms import *
from r20_cover_forms import _gf0, _edt, _g1
T12 = "r22-cover"; WK = L18.OUT / T12 / "work"; Lz, St = (594, 420), (420, 594)
def look12(name, S, z, boxes=()):
    f = [L18.look(name + "-all", S, T12, z)] + [L18.look(f"{name}-{i}", S, T12, z, box=(*b, 90, 68)) for i, b in enumerate(boxes)]
    from PIL import Image
    i = Image.open(f[0]); i.thumbnail((260, 260)); i.save(WK / f"{name}-small.png"); print(*f, sep="\n")
SH = {
 # slow: one long lens of a bend, down to almost nothing, then out over the right edge
 "a1": (St, [soft((96, -40, 0, 0), (246, -40, -.10, 0), (268, 380, -.10, 0), (460, 420, 0, 0), (460, 592, .16, 0), (244, 404, .15, 0))]),
 "a2": (St, [soft((-40, 60, 0, 0), (-40, -40, 0, 0), (60, -40, .22, 0), (300, 420, -.14, 0), (460, 470, 0, 0), (460, 640, 0, 0), (420, 640, .10, 0), (284, 432, .17, 0))]),
 "a3": (Lz, [soft((-40, 130, .16, 0), (366, 168, -.10, 0), (640, 40, 0, 0), (640, 236, .12, 0), (352, 186, -.13, 0), (-40, 300, 0, 0))]),
 # stubborn: a heavy bar that has slipped along a fault and hangs together by a few millimetres
 "b1": (Lz, [soft((-40, 84, 0, 0), (322, 118, 0, 0), (302, 230, 0, 0), (640, 200, 0, 0), (640, 366, .06, 0), (282, 338, 0, 0), (291, 242, 0, 0), (-40, 262, 0, 0))]),
 "b2": (St, [soft((92, -40, 0, 0), (250, -40, 0, 0), (232, 262, 0, 0), (352, 250, 0, 0), (330, 640, 0, 0), (196, 640, .05, 0), (218, 274, 0, 0), (110, 290, 0, 0))]),
 "b3": (Lz, [soft((-40, 60, 0, 0), (250, 60, 0, 0), (262, 168, 0, 0), (430, 150, 0, 0), (424, 262, 0, 0), (640, 250, 0, 0), (640, 392, 0, 0), (404, 384, 0, 0), (412, 272, 0, 0), (244, 286, 0, 0), (250, 180, 0, 0), (-40, 196, 0, 0))]),
 # two: a long straight blade over the whole sheet and a heavy one whose point stops short of it
 "c1": (St, [soft((300, -40, 0, 0), (430, -40, 0, 0), (120, 640, 0, 0), (96, 640, 0, 0)), soft((283, 300, -.12, 0), (460, 214, 0, 0), (460, 592, 0, 0), (330, 520, .20, 50))]),
 "c2": (Lz, [soft((-40, 330, 0, 0), (640, 210, 0, 0), (640, 236, .02, 0), (-40, 440, 0, 0)), soft((262, 268, -.10, 0), (120, -40, 0, 0), (430, -40, .24, 0))]),
 "c3": (Lz, [soft((120, -40, 0, 0), (150, -40, -.05, 0), (352, 460, 0, 0), (222, 460, 0, 0)), soft((262, 196, -.16, 0), (480, 60, .20, 40), (640, 190, 0, 0), (640, 300, -.05, 0))]),
}
def grown(size, P, INK, fast=0., lean=.45, uneven=.35, deep=34., sd=4, long=((5, 24), (4, 18), (3, 15), (2.5, 12)), at=(.5, .36, .16), keep=None, calm=1., turn=False, W=(1.5, 1., 1., .7)):
    "INK: innermost to the edge. fast: the direction (rad) of the edge that grows fastest; lean: how much faster. deep: where it stops in wide places."
    M = Mat(size, 10.); shp = M.x.shape; g = unary_union(P); shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y); pd = 60; pad = lambda m: np.pad(m, pd, mode="edge"); cut = lambda F: F[pd:-pd, pd:-pd]; ON = pad(on); d = _edt(ON) * H; gy, gx = np.gradient(_gf0(_edt(ON) - _edt(~ON), 4)); outw = np.arctan2(-gy, -gx); edge = ON & (d < .8)
    v = np.exp(lean * np.cos(outw - fast) + uneven * pad(M.fract(150, sd + 40, 2))); q = np.clip(np.round((np.log(v) + 1.2) / .12), 0, 20).astype(int); arr = np.full(ON.shape, 1e3); own = np.zeros(ON.shape, int); ft = np.zeros((2,) + ON.shape, int)
    for k in np.unique(q[edge]): e, ix = _edt(~(edge & (q == k)), return_indices=True); t = e * H / np.exp(k * .12 - 1.2); m = t < arr; arr = np.where(m, t, arr); own = np.where(m, k, own); ft = np.where(m, ix, ft)
    from scipy.ndimage import maximum_filter
    jy, jx = np.mgrid[:ON.shape[0], :ON.shape[1]]; nrm = np.arctan2(jy - ft[0], jx - ft[1] + 1e-3); s2, c2 = _gf0(np.sin(2 * nrm) * ON, 5), _gf0(np.cos(2 * nrm) * ON, 5); near = np.minimum(maximum_filter(np.where(ON, d, 0), 61), 60.); r_ = int(26 / H / 3); small = np.where(ON, arr, 0)[::3, ::3]; top = maximum_filter(small, footprint=np.hypot(*np.mgrid[-r_:r_ + 1, -r_:r_ + 1]) <= r_); lb, _ = label(ON[::3, ::3]); m_ = ON[::3, ::3].astype(float); top = _gf0(top * m_, 5) / np.maximum(_gf0(m_, 5), .02); half = np.kron(top, np.ones((3, 3)))[:ON.shape[0], :ON.shape[1]]; arr = _gf0(np.where(ON, arr, 0), 3) / np.maximum(_gf0(ON.astype(float), 3), .05); d, arr, half, nrm = cut(d), cut(arr), cut(half), cut(.5 * np.arctan2(s2, c2))
    big, mid, fine = M.fract(120, sd, 2), M.fract(26, sd + 2, 3), M.fract(6, sd + 5, 3); full = np.clip(half, 4., deep * (1 + .16 * big)); f = arr / full * np.exp(-calm * (.10 * big + .10 * mid + .05 * fine)); f = f * (keep(M) if keep else 1.); b = lambda c, w: np.exp(-((f - c) / w) ** 2); spot = .5 * sig((fine + .5 * mid - 1.6) / .2) * (full > 14) * (f < .7); op = sig((1.04 - f) / .035); wide = np.clip((half - 9) / 12, 0, 1); a3, a2, a1 = at
    x = [.75 * sig((f - a3 - .12) / .08) * op, .84 * sig((f - a3) / .06) * sig((.98 - f) / .06) * (1 + .12 * mid), (.8 * b(a2, .17) + .14 * spot) * (1 + .12 * fine), .92 * np.exp(-(np.clip(f, 0, 9) / a1) ** 1.7) * (1 + .1 * fine) + .34 * b(a3 + .07, .04) * wide * np.clip(.6 + .7 * mid, 0, 1.3) + .34 * spot * b(.42, .2)]
    rim = np.arctan2(*np.gradient(_gf0(np.minimum(d, 12), 2))) + np.pi / 2; ang = [nrm + .35 * mid, nrm + .22 * mid, nrm + .18 * fine + .1 * mid, np.where(d < 1.5, rim, nrm + .14 * fine)]; S = []
    for i, ((c_, w), lg) in enumerate(zip(zip(INK, W), long)): S += long_(np.where(on & (d > .52 * w + .1), x[i], 0).clip(0, 1.05) * M.on, ang[i], w, c_, (400000, 600000, 700000, 1200000)[i], lg, .09, 3 + i, (2., 1.5, 1.4, 1.1)[i])
    S = crop(S, (10, 10, size[0] - 20, size[1] - 20)); return stand(S, size) if turn else (S, size)
if __name__ == "__main__" and sys.argv[1] == "plan":
    import r20_cover_forms as F; F.WK = WK; plainset(SH, "1-plan.png", 5)
RUN = {
 "e11": lambda: grown(*SH["a1"], ("#DCD8D2", "#B3AED6", "#CF8A2E", "#1C3640"), fast=np.pi, lean=-.75, uneven=.4, deep=58., sd=8, at=(.46, .32, .13)),
 "e12": lambda: grown(*SH["b1"], ("#DAD8CE", "#9DB9DB", "#B95F30", "#26282E"), fast=-np.pi / 2, lean=.75, uneven=.35, deep=30., sd=15, calm=.6),
 "e13": lambda: grown(*SH["c1"], ("#DCD9CC", "#D3B553", "#A8466A", "#25305C"), fast=0., lean=.6, uneven=.5, deep=40., sd=23, turn=True),
}
BX = {"e11": [(60, 200)], "e12": [(245, 170)], "e13": [(250, 170)]}
if __name__ == "__main__" and sys.argv[1] in RUN: S, z = RUN[sys.argv[1]](); look12(sys.argv[1], S, z, BX[sys.argv[1]])
WHY = {"e11": ("e11-slow-bend", "One slow bend that swells, comes down to almost nothing and swells again. The skin came in faster from one side, so the bare part lies off the middle."),
 "e12": ("e12-slipped", "One heavy bar that slipped along a fault and hangs together by a few millimetres. The skin grew in fastest from above."),
 "e13": ("e13-stops-short", "Two shapes: a straight blade over the whole sheet, and a heavy one hanging above it whose corner stops just short of touching.")}
if __name__ == "__main__" and sys.argv[1] == "keep": S, z = RUN[sys.argv[2]](); L18.save(WHY[sys.argv[2]][0], S, WHY[sys.argv[2]][1], T12, z)
