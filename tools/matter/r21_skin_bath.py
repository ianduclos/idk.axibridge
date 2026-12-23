"""Dye baths with wax between them (r18 a03), for any division. stage: 0 waxed before the first bath (bare paper), 1 after the first (plain colour), 2 after the second, 3 never.
fill: 'marks' long marks in the cloth's own two directions; 'form' the cloth lies in a fold: marks follow it, dye is thin where it is lifted; 'dabs' short dabs of wide pens."""
from r21_skin_div import *
from r20_skin_fills import bil
def merge(C, stage, size, rs=(5., 3., 5.)):
    "Neighbours that were waxed at the same moment are one area. Snags where two lines met go to the neighbour; corners stay sharp."
    pa = shapely.box(-40, -40, size[0] + 40, size[1] + 40); A_ = {}
    for k, g in enumerate(C): A_.setdefault(stage.get(k, 3), []).append(g.intersection(pa).buffer(.25, join_style=2))
    P = [[q, s] for s, gs in A_.items() for q in shapely.get_parts(unary_union(gs)) if q.geom_type == "Polygon" and q.area > 40]; P = [[p[0].buffer(-.25, join_style=2), p[1]] for p in P]
    for r in rs:
        for i in range(len(P)):
            g = P[i][0]; q = g.buffer(-r, join_style=2, mitre_limit=9).buffer(r, join_style=2, mitre_limit=9).intersection(g); q = [z for z in shapely.get_parts(q) if z.geom_type == "Polygon" and z.area > 40]
            if not q: continue
            q = max(q, key=lambda z: z.area); left = [z for z in shapely.get_parts(g.difference(q.buffer(.02))) if z.geom_type == "Polygon" and z.area > .2]; P[i][0] = q
            for z in left:
                b = z.buffer(.6); o = [(b.intersection(P[k][0]).area, k) for k in range(len(P)) if k != i]; a, k = max(o)
                if a > 0: P[k][0] = unary_union([P[k][0], z.buffer(.5, join_style=2).difference(unary_union([P[m][0] for m in range(len(P)) if m != k]))]).buffer(.3, join_style=2).buffer(-.3, join_style=2); P[k][0] = max(shapely.get_parts(P[k][0]), key=lambda v: v.area)
    return P
def bath(C, stage, size, ink, w=(1.5, 1., .7, .5), sd=2, fill="marks", trim_=(.80, .62, .62, .34), dip=(.25, 1., .62, 40), nap=(1.40, -.10), seam=.8, long=1., boxes=(), relief_=54, sun=(-.75, -.55), lift=.6, thin=None, creep=1., rs=(5., 3., 5.), share=.22):
    pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); P_ = merge(C, stage, size, rs); M = Mat(size, 9.); x, y = M.x, M.y; low, mid, fine = M.fract(140, 1 + sd, 3), M.fract(32, 11 + sd, 4), M.fract(4.5, 21 + sd, 3); sh = [(g.buffer(-seam, join_style=2, mitre_limit=4), s) for g, s in P_ if g.intersects(pa)]; print([(round(g.intersection(pa).area), s) for g, s in sh])
    lab = np.full(x.shape, 9); 
    for g, s in sh: lab[M.inside(g) > .5] = s
    def free(k):
        w_ = unary_union([g for g, s in sh if s <= k]) if any(s <= k for _, s in sh) else shapely.Polygon(); m = M.inside(w_) if not w_.is_empty else np.zeros_like(x); d = (EDT(m > .5) - EDT(m < .5)) * .5 if m.any() else np.full_like(x, -9.); lam = (.7, 1.1, .7)[k] * creep * np.exp(.9 * M.fract(40, 61 + k + sd, 3)); return np.where(d <= 0, 1., np.exp(-(np.maximum(d, 0) / np.minimum(lam, 2.)) ** 1.3)), w_
    F_ = [free(k) for k in range(3)]; f0, f1, f2 = (a for a, _ in F_); dp = sig(((dip[0] * x + dip[1] * y) - dip[2] * (abs(dip[0]) * size[0] + abs(dip[1]) * size[1]) + 34 * low) / dip[3]); a0, a1 = nap[0] + .16 * M.noise(90, 5) + .10 * mid, nap[1] + .16 * M.noise(90, 6) + .08 * mid; lt = np.zeros_like(x)
    if thin: lt = np.exp(-(((x - thin[0]) * np.cos(thin[4]) + (y - thin[1]) * np.sin(thin[4])) / thin[2]) ** 2 - ((-(x - thin[0]) * np.sin(thin[4]) + (y - thin[1]) * np.cos(thin[4])) / thin[3]) ** 2) * (1 + .2 * mid)
    if fill == "form":
        h = relief(M, relief_, rough=.0); L_ = lit(M, h, sun, .42); lo, hi = np.percentile(L_[lab >= 2], (3, 97)); L_ = gaussian_filter(np.clip((L_ - lo) / (hi - lo), 0, 1), 3); lt = np.maximum(lt, L_); h = gaussian_filter(h, 40); gy, gx = np.gradient(h); an = np.arctan2(gy, gx) + np.pi / 2; c, s = gaussian_filter(np.cos(2 * an), 60), gaussian_filter(np.sin(2 * an), 60); an = .5 * np.arctan2(s + .9 * np.sin(2 * nap[0]), c + .9 * np.cos(2 * nap[0])); a0, a1 = an, an + .16
    k3 = 1 - .55 * lt * lift; t = trim_; T = [t[0] * f0 * (1 + .10 * mid) * (1 - .22 * (lab == 3)), f1 * (t[1] + .16 * low + .05 * mid + .06 * fine) * (1 - lift * lt), f2 * (t[2] + .10 * low + .04 * fine) * (1 - .55 * lift * lt), f2 * np.clip(.03 + t[3] * (.35 + .65 * dp) + .06 * mid + .05 * fine - .35 * lift * lt, 0, 1)]
    if fill == "dabs":
        ar = (lab < 9); T = [T[0] * np.where(lab == 3, .30, 1.) * ar, T[1] * np.where(lab == 3, .72, 1.) * ar, T[2] * .62 * ar, T[3] * .92 * ar]
    reg = [pa.difference(F_[k][1].buffer(-q)) for k, q in ((0, .2), (1, .7), (2, .5), (2, .4))]; S = []
    bd = EDT((lab == np.roll(lab, 1, 0)) & (lab == np.roll(lab, 1, 1))) * .5; gy, gx = np.gradient(gaussian_filter(bd, 4)); tan = np.arctan2(gy, gx) + np.pi / 2
    if fill == "dabs":
        A_ = nap[0] + .8 * M.noise(17, 5); ed = np.exp(-(bd / 4.) ** 2); LN = ((6, 24), (6, 22), (6, 22), (6, 24)); TH = (.2, .2, .2, .2); AN = [mix(A_ + q, tan, ed) for q in (.6, .3, 0, -.4)]; TU = (.3,) * 4
    else: LN = ((24, 130), (16 * long, 100 * long), (14 * long, 90 * long), (10 * long, 60 * long)); TH = (.3, .26, .22, .2); ed = np.exp(-(bd / 1.8) ** 2); AN = [a0, a1, a0 + (.5 if fill == "marks" else .30), a1 - (.5 if fill == "marks" else .34)]; AN = [mix(q, tan, ed * .8 * (lab >= 1)) for q in AN]; TU = (.1, .14, .14, .2)
    for k in range(4): S += clip(lay(np.clip(T[k], 0, 1.) * (T[k] > .04) * M.on, AN[k], w[k], ink[k], 500000, LN[k], TU[k], 60 + k + sd, thr=TH[k]), reg[k].buffer(-w[k] * .5 + .15))
    # dye standing in the seams: one line, only between waxed areas
    dry = unary_union([g for g, s in sh if s < 3]).intersection(pa); done = []
    if fill == 'dabs':                                                              # the seam itself, drawn once with the dark pen
        done = [line(res(A(z.coords), .6), w[3], ink[3], .02) for z in shapely.get_parts(shapely.line_merge(unary_union([g.intersection(pa.buffer(3)).boundary for g, s in P_ if s < 3]).intersection(pa.buffer(-w[3] * .5)).difference(unary_union([g for g, s in P_ if s == 3]).buffer(1.2)).simplify(.3))) if z.geom_type == 'LineString' and z.length > 4]
    S = [s for s in S if along(s["p"])[-1] > (2.2 if fill != "dabs" else 1.2)]; return done + trim(S, size, 4, share), size, boxes
def div(s): z = LY if s % 2 else ST; return film(s, z, 5 + s % 5), z
def turn(C, z): return [F.rotate(g, 180, origin=(z[0] / 2, z[1] / 2)) for g in C]
def d1(): C, z = div(148); return bath(C, CAND[2][1], z, ("#C6D79E", "#7E4E98", "#BC6A2C", "#1E1B2C"), rs=(5., 14., 14.), nap=(.35, 1.02), trim_=(.80, .50, .54, .32), long=1.8, dip=(-.3, 1., .45, 46), thin=(178, 290, 46, 130, .3), boxes=((150, 60), (190, 230), (90, 170)))
def d2(): C, z = div(183); return bath(C, CAND[4][1], z, ("#E3BC45", "#B53C49", "#22616F", "#1B192A"), (3., 2., 2., 2.), share=.10, rs=(5., 10., 10.), fill="dabs", trim_=(.78, .60, .66, .62), dip=(.6, 1., .50, 60), thin=(300, 190, 190, 34, .05), boxes=((140, 90), (290, 100), (400, 200)))
def d3(): C, z = div(202); return bath(C, CAND[5][1], z, ("#A8D2CC", "#D65A3C", "#5C4C8C", "#221F2D"), rs=(6., 10., 10.), share=.15, nap=(1.2, .2), dip=(1., .2, .5, 40), thin=(330, 230, 60, 30, .5), boxes=((130, 60), (250, 140), (340, 60)))
def d4(): C, z = div(133); return bath(turn(C, z), CAND[14][1], z, ("#B7C3E6", "#6C8A3C", "#9C3A52", "#211F2A"), nap=(-.5, .6), dip=(.3, -1., -.3, 40), thin=(200, 70, 60, 60, 0), boxes=((130, 80), (60, 200), (250, 150)))
def d5(): C, z = div(206); return bath(C, {6: 2, 4: 0, 5: 3, 0: 1}, z, ("#DCCDA2", "#C5632E", "#2D5F54", "#182A30"), fill="form", nap=(.7, .9), long=1.4, dip=(.4, 1., .75, 40), boxes=((120, 130), (230, 230), (200, 420)))
if __name__ == "__main__":
    for n in sys.argv[1:]: S, z, b = globals()[n](); L8.check(S, z); show(n, S, T21, z, [(x, y, 60, 45) for x, y in b])
