"""The baths again, with what happened to the cloth before and during them:
ghost   an earlier division under the present one: wax that was melted out again left the cloth taking less or more of each dye
out     a bath that ran out: (index of the bath, angle, where it starts to fail, over how many mm)
twice   areas dyed a second time in another direction: [(point, index of the ink, angle, how much)]
window  the sheet is cut out of a larger cloth (offset of the sheet in it)"""
from r22_skin_div import *
import real_pen as RP
def thin(S, size, most=8):
    "By the report's own count, at both resolutions it is used with: in every spot with more than `most` passes the shortest mark goes."
    from shapely import STRtree
    S = list(S); gone = 0
    for turn_ in range(14):
        hot = []
        for pp in (4., 5.):
            tot = sum(RP.passes(S, size, pp, blot=0.).values()); j, i = np.nonzero(tot > most); o = np.argsort(-tot[j, i])[:400]; hot += [((i[k] + .5) / pp, (j[k] + .5) / pp) for k in o]
        if not hot: break
        G = [shapely.LineString(q["p"]) for q in S]; T = STRtree(G); out = set(); used = []
        for x, y in hot:
            if any(abs(x - a) + abs(y - b) < 1.5 for a, b in used): continue
            used.append((x, y)); c = shapely.Point(x, y); near = [int(k) for k in T.query(c.buffer(1.8)) if G[k].distance(c) <= S[k]["w"] / 2 + .2 and int(k) not in out]
            if near: curl = lambda k: G[k].length / (np.hypot(*(S[k]["p"][-1] - S[k]["p"][0])) + 1.); tight = [k for k in near if curl(k) > 2.5]; out.add(min(tight or near, key=lambda k: G[k].length))
        S = [q for k, q in enumerate(S) if k not in out]; gone += len(out)
    print("thinned", gone, "marks, rounds", turn_); return S
def label(M, C, st, none=9):
    lab = np.full(M.x.shape, none)
    for k, g in enumerate(C): lab[M.inside(g) > .5] = st[k]
    return lab
def dye(size, C, stage, ink, w=(1.5, 1., .7, .5), sd=2, fill="marks", t=(.80, .56, .56, .32), dip=(.25, 1., .62, 40), nap=(1.2, -.1), seam=.8, long=1.6, lift=.6, relief_=54, sun=(-.75, -.55), thin=None, rs=(5., 5.), share=.16, ghost=None, out=None, twice=(), raw=False, under=(.5, 1., 1.), seamt=1., blot=0., edgew=1.8):
    pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); P_ = merge(C, stage, size, rs) ; M = Mat(size, 9.); x, y = M.x, M.y; low, mid, fine = M.fract(140, 1 + sd, 3), M.fract(32, 11 + sd, 4), M.fract(4.5, 21 + sd, 3); sh = [(g.buffer(-seam, join_style=2, mitre_limit=4), s) for g, s in P_ if g.intersects(pa)]; print([(round(g.intersection(pa).area), s) for g, s in sh]); lab = label(M, [g for g, s in sh], [s for g, s in sh])
    def free(k):
        w_ = unary_union([g for g, s in sh if s <= k]) if any(s <= k for _, s in sh) else shapely.Polygon(); m = M.inside(w_) if not w_.is_empty else np.zeros_like(x); d = (EDT(m > .5) - EDT(m < .5)) * .5 if m.any() else np.full_like(x, -9.); lam = np.minimum((.7, 1.1, .7)[k] * np.exp(.9 * M.fract(40, 61 + k + sd, 3)), 2.); return np.where(d <= 0, 1., np.exp(-(np.maximum(d, 0) / lam) ** 1.3)), w_
    F_ = [free(k) for k in range(3)]; f0, f1, f2 = (a for a, _ in F_); dp = sig(((dip[0] * x + dip[1] * y) - dip[2] * (abs(dip[0]) * size[0] + abs(dip[1]) * size[1]) + 34 * low) / dip[3]); a0, a1 = nap[0] + .16 * M.noise(90, 5) + .08 * mid, nap[1] + .16 * M.noise(90, 6) + .08 * mid; lt = np.zeros_like(x)
    if thin: lt = np.exp(-(((x - thin[0]) * np.cos(thin[4]) + (y - thin[1]) * np.sin(thin[4])) / thin[2]) ** 2 - ((-(x - thin[0]) * np.sin(thin[4]) + (y - thin[1]) * np.cos(thin[4])) / thin[3]) ** 2) * (1 + .2 * mid)
    if fill == "form":
        h = relief(M, relief_, rough=.0); L_ = lit(M, h, sun, .42); lo, hi = np.percentile(L_[lab >= 2], (3, 97)); L_ = gaussian_filter(np.clip((L_ - lo) / (hi - lo), 0, 1), 3); lt = np.maximum(lt, L_); h = gaussian_filter(h, 40); gy, gx = np.gradient(h); an = np.arctan2(gy, gx) + np.pi / 2; c, s = gaussian_filter(np.cos(2 * an), 60), gaussian_filter(np.sin(2 * an), 60); an = .5 * np.arctan2(s + .9 * np.sin(2 * nap[0]), c + .9 * np.cos(2 * nap[0])); a0, a1 = an, an + .16
    in3 = lab == 3; T = [t[0] * f0 * (1 + .10 * mid) * np.where(in3, under[0], 1.), f1 * (t[1] + .14 * low + .05 * mid + .05 * fine) * (1 - lift * lt) * np.where(in3, under[1], 1.), f2 * (t[2] + .10 * low + .04 * fine) * (1 - .55 * lift * lt) * under[2], f2 * np.clip(.03 + t[3] * (.35 + .65 * dp) + .06 * mid + .05 * fine + blot * np.clip(mid - .4, 0, 2) - .35 * lift * lt, 0, 1)]
    if ghost:
        gC, gs, hard = ghost; gl = label(M, gC, [gs[k] for k in range(len(gC))], 1); body = (lab >= 1) & (lab < 9); same = (gl == np.roll(gl, 1, 0)) & (gl == np.roll(gl, 1, 1)); gd = EDT(same) * .5
        for k, tab in enumerate(((.7, 1.3, .8), (.35, .75, 1.45), (1.2, .40, .85), (.15, .55, 1.9))): f = np.choose(np.clip(gl, 0, 2), tab); f = gaussian_filter(f, .8); T[k] = np.where(body, T[k] * (1 + hard * (f - 1)), T[k])
        T[3] = T[3] + f2 * in3 * .45 * hard * np.exp(-(gd / 1.3) ** 2)
    TH_ = {}; level = None
    if out: k_, an_, s0, ln = out; level = np.clip(1 - (x * np.cos(an_) + y * np.sin(an_) - s0 + 10 * mid + 14 * low) / ln, 0, 1) ** 1.3
    T = [np.where(lab == 9, q * (0 if fill == 'dabs' and k else seamt), q) for k, q in enumerate(T)]; reg = [pa.difference(F_[k][1].buffer(-q)) for k, q in ((0, .2), (1, .7), (2, .5), (2, .4))]; S = []; bd = EDT((lab == np.roll(lab, 1, 0)) & (lab == np.roll(lab, 1, 1))) * .5; gy, gx = np.gradient(gaussian_filter(bd, 4)); tan = np.arctan2(gy, gx) + np.pi / 2
    if fill == "dabs": A_ = nap[0] + .8 * M.noise(17, 5); ed = np.exp(-(bd / 4.) ** 2); LN = ((6, 24),) * 4; TH = (.2,) * 4; AN = [mix(A_ + q, tan, ed) for q in (.6, .3, 0, -.4)]; TU = (.3,) * 4
    else: ed = np.exp(-(bd / edgew) ** 2); LN = ((24, 130), (16 * long, 100 * long), (14 * long, 90 * long), (10 * long, 60 * long)); TH = (.3, .24, .2, .18); q = (.5, .5) if fill == "marks" else (.30, .34); AN = [mix(z, tan, ed * .85 * (lab >= 1)) for z in (a0, a1, a0 + q[0], a1 - q[1])]; TU = (.1, .14, .14, .2)
    for k in range(4): S += clip(lay(np.clip(T[k], 0, 1.) * (T[k] > .04) * M.on, AN[k], w[k], ink[k], 500000, LN[k], TU[k], 60 + k + sd, thr=TH_.get(k, TH[k])), reg[k].buffer(-w[k] * .5 + .15))
    if out:                                                                           # the bath gives out: mark after mark is missing
        rr = np.random.default_rng(sd + 7); keep = []
        for q in S:
            m = q["p"][len(q["p"]) // 2] if len(q["p"]) > 2 else q["p"].mean(0)
            if q["c"] != ink[k_] or rr.random() < bil(level, m[None])[0]: keep.append(q)
        S = keep
    if fill == "dabs":                                                                # dye in the seams: long, soft, two inks, no gaps
        sm = (lab == 9) * M.on
        for k, m in ((1, .75), (2, .6), (3, .7)): S += clip(lay(np.clip(sm * m * (f1 if k == 1 else f2), 0, 1), tan, w[k], ink[k], 200000, (25, 140), .1, 80 + k + sd, thr=.2), pa.buffer(-w[k] * .5))
    for n, (pt, k, an_, much) in enumerate(twice):
        g = next(g for g, s in sh if g.contains(shapely.Point(pt))); S += clip(lay(M.inside(g) * np.clip(much * (1 + .2 * low + .12 * mid), 0, 1) * M.on, an_ + .1 * mid, w[k], ink[k], 300000, (20, 130), .1, 90 + n + sd, thr=.2), g.intersection(pa).buffer(-w[k] * .5))
    S = [s for s in S if along(s["p"])[-1] > (2.2 if fill != "dabs" else 1.2)]; return S if raw else trim(S, size, 4, share)
def d(f): z, C, st = f(); return z, C, st
def e01(): z, C, st = d(e1); return dye(z, C, st, PAL["e1"], fill="form", nap=(.8, .95), relief_=54, dip=(-.4, 1., .5, 60), t=(.86, .84, .62, .46), rs=(1.,), edgew=5., lift=.62, under=(.6, .9, 1.)), z, ((130, 60), (240, 250), (170, 450))
def e02(): z, C, st = d(e2); return dye(z, C, st, PAL["e2"], (3., 2., 2., 2.), fill="dabs", t=(.78, .58, .44, .50), under=(.30, .70, 1.), share=.10, nap=(.4, 0), dip=(-.2, 1., .3, 70), thin=(470, 150, 60, 90, .4)), z, ((250, 60), (330, 80), (260, 290))
def e03(): z, C, st = d(e3); return dye(z, C, st, PAL["e3"], nap=(.5, -.55), dip=(.3, 1., .6, 60), rs=(1.5,), thin=(330, 330, 60, 110, .2)), z, ((230, 140), (60, 60), (250, 380))
def e04(): z, C, st = d(e4); q, gC, gs = g4(); return dye(z, C, st, PAL["e4"], nap=(.38, -.42), t=(.80, .52, .56, .30), dip=(0, 1., .6, 80), ghost=(gC, gs, 1.), under=(.62, 1., 1.), long=2.2), z, ((130, 180), (200, 330), (300, 110))
def e05(): z, C, st = d(e5); return dye(z, C, st, PAL["e5"], (2., 1.5, 1., .7), nap=(.35, 1.05), t=(.85, .70, .60, .40), out=(1, -.5, -90, 400), twice=[((150, 330), 0, -.5, .55)]), z, ((330, 180), (120, 220), (500, 30))
def e06():
    "The finished cloth, dyed whole and larger than the sheet, is cut once, straight through, and put back shifted along the cut; every seam and every mark breaks there."
    pad = 60; z = ST; big = (z[0] + 2 * pad, z[1] + 2 * pad); C, st = areas(z, [l((70, -140), (24, 740)), l((-40, 150), (560, 40), .05), l((20, 196), (560, 150), .10), l((20, 430), (560, 470), -.10), l((352, 130), (420, 500), .12), l((120, 400), (200, 740), -.08)], {(-20, 300): 0, (200, 30): 2, (200, 130): 3, (150, 300): 1, (470, 300): 0, (70, 560): 0, (350, 560): 3}, pad=130); C = [F.translate(g, pad, pad) for g in C]
    S = dye(big, C, st, PAL["e6"], nap=(.9, -.2), dip=(.2, 1., .45, 80), thin=(300 + pad, 540 + pad, 110, 50, .2), t=(.80, .60, .54, .40), raw=True); a, b, dd = A((322 + pad, -20 + pad), float), A((150 + pad, 620 + pad), float), 58.; u = (b - a) / np.hypot(*(b - a)); v = A([-u[1], u[0]]); R = 1500; half = lambda s, q: shapely.Polygon([a - u * R + s * v * q, a + u * R + s * v * q, a + u * R + s * v * R, a - u * R + s * v * R]); O = []
    for wd in sorted({s["w"] for s in S}):
        W = [s for s in S if s["w"] == wd]; O += [{**s, "p": s["p"] - pad} for s in clip(W, half(1, wd / 2 + .15))] + [{**s, "p": s["p"] - pad + u * dd} for s in clip(W, half(-1, wd / 2 + .15))]
    O = L.crop(O, (9, 9, z[0] - 18, z[1] - 18)); return trim([s for s in O if along(s["p"])[-1] > 2], z, 4, .16), z, ((240, 90), (190, 340), (170, 430))
if __name__ == "__main__":
    for n in sys.argv[1:]: S, z, b = globals()[n](); S = thin(L8.check(S, z)[0], z, 8); show(n, S, T22, z, [(x, y, 60, 45) for x, y in b])
