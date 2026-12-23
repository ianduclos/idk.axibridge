from r18_skin_cut import *
C4 = ("#D3CE7E", "#E07F6B", "#2F7C8A", "#41264F")
def history(M, C=C4, sd=0, on=None):
    "What was done to the whole pelt: a pale ground, coral rubbed into it, petrol over one side, a wide blade that carries, aubergine worked into what the blade left."
    x, y = M.x, M.y; low, mid, fine = M.fract(110, 1 + sd, 3), M.fract(30, 11 + sd, 4), M.fract(5, 21 + sd, 3); W = Wall(M); M.on = np.ones_like(x) if on is None else on; cold = sig((x * .42 - y * .62 + 20 + 62 * low + 26 * mid) / 42)
    W.paint(.80 + .10 * mid, M.curl(90, 5), 1.5, C[0], (14, 70), .35); W.paint(.10 + .82 * (1 - cold) + .22 * mid, M.curl(34, 7), .7, C[1], (6, 34), .6)
    W.paint(.04 + .86 * cold + .2 * mid + .12 * fine, .7 + .6 * M.noise(60, 8), .7, C[2], (6, 30), .5)
    t, a, r, g = sweep(M, [(-60, 330), (120, 262), (330, 214), (660, 150)], 46, 1.3, 40 + sd, .95, 90, rag=8); W.blade(t, a, 110, .5, .9, g)
    W.paint((.10 + .55 * sig((mid + .5 * low - .3) / .25) * (.4 + .6 * cold) + .35 * r + .14 * fine) * sig((1.05 - .6 * t + .4 * fine) / .14), M.curl(60, 9) + .6, .5, C[3], (4, 22), .6); return W
def a1():
    size = L.A2; M = Mat(size, 9.); out = cad((-60, -60, 0), (430, -60, 0), (556, 190, .0), (470, 372, .10), (190, 392, .05), (-60, 300, 0)); cuts = [crack((214, -70), (300, 176), ("jag", 322, 214), (322, 214, .16), (520, 312), seed=2), crack((262, 66, -.2), (-70, 176), seed=3), crack((318, 206, .06), (250, 420), seed=5)]
    nails = [(-60, -60), (214, -62), (430, -60), (556, 190), (470, 372), (-60, 176), (-60, 300), (190, 392), (262, 66), (322, 214), (250, 395)]; P = Pelt(size, out, cuts, nails, .80); print([round(g.area) for g in P.rest], [len(h.X) for h in P.H]); P.spring(); W = history(M); return L.crop(P.carry(M, W.stack), (9, 9, 576, 402)), size, [(290, 190), (120, 130), (430, 230)]
D4 = ("#AFC9D8", "#D4566A", "#7F8A2E", "#2C2350")
def history2(M, C=D4, sd=0, stroke=((-80, 300), (110, 232), (330, 176), (680, 128)), half=44, nap=None):
    "Sky ground, rose over the left, olive over the right, violet-black rubbed in low; then one wide blade through everything, down to the ground, carrying what it takes."
    x, y = M.x, M.y; low, mid, fine = M.fract(150, 1 + sd, 3), M.fract(36, 11 + sd, 4), M.fract(5, 21 + sd, 3); W = Wall(M); M.on = np.ones_like(x); side = sig((x * .8 - y * .35 - 170 + 74 * low + 14 * mid) / 30); deep = sig((y * .9 - x * .25 - 150 + 80 * M.fract(120, 51 + sd, 3) + 16 * mid) / 34)
    W.paint(.86 + .06 * mid, (nap if nap is not None else M.curl(120, 5)), 1.5, C[0], (16, 80), .3); W.paint(.06 + .92 * (1 - side) * (1 - .35 * deep) + .12 * mid, (nap + .35 * M.noise(22, 7) if nap is not None else M.curl(60, 7)), .7, C[1], (8, 40), .45); W.paint(.03 + .86 * side + .14 * mid + .1 * fine, (nap + .5 + .4 * M.noise(30, 8) if nap is not None else .9 + .5 * M.noise(80, 8)), .7, C[2], (7, 34), .45)
    W.paint((.05 + .82 * deep + .10 * mid + .12 * fine) * (.55 + .45 * sig((fine + mid) / .5)), (nap - .35 + .5 * M.noise(18, 9) if nap is not None else M.curl(70, 9) + .5), .5, C[3], (5, 26), .5)
    t, a, r, g = sweep(M, list(stroke), half, 3.4, 40 + sd, .55, 130, rag=9, grain=.8); W.blade(np.minimum(t, 3.05), a, 120, .42, .95, g); W.stack[3]["T"] = np.clip(W.stack[3]["T"] + .6 * r * (.4 + .6 * sig(mid / .4)), 0, 1.1); return W
def b1(sd=0):
    size = L.A2; M = Mat(size, 9.); out = cad((-60, -60, 0), (452, -60, 0), (562, 216, 0), (486, 330, .06), (262, 408, .05), (-60, 338, 0)); H1 = shapely.Point(200, 60)
    cuts = [crack((250, -70), (352, 222), ("jag", 372, 266), (372, 266, .13), (600, 268), seed=2), crack((352, 222, -.16), (236, 430), seed=5), crack((-80, 246, .10), (322, 306), seed=3), crack((344, 200), (396, 232), (372, 266), seed=9)]
    row = [(250 + 102 * k, -70 + 292 * k, 0, 0, (120, 60)) for k in np.linspace(.2, .97, 26)]; nails = [(-60, -60), (452, -60), (562, 216), (486, 330), (262, 408), (-60, 246), (-60, 338), (250, -60), (396, 232, 2, -3), (372, 266), (322, 306)] + row
    P = Pelt(size, out, cuts, nails, .78); print([(k, round(g.area), len(h.fix)) for k, (g, h) in enumerate(zip(P.rest, P.H))]); P.spring(); print([len(h.fix) for h in P.H]); W = history2(M, sd=sd); return L.crop(P.carry(M, W.stack, comb=.95), (9, 9, 576, 402)), size, [(330, 190), (90, 210), (440, 90)]
def c1(sd=0, boxes=((330, 180), (60, 170), (440, 90)), hist={}):
    size = L.A2; M = Mat(size, 9.); out = cad((-60, -60, 0), (452, -60, 0), (562, 216, 0), (486, 330, .06), (262, 408, .05), (-60, 338, 0))
    cuts = [crack((250, -70), (352, 222), ("jag", 372, 268), (372, 268, .10), (610, 262), seed=2), crack((-80, 252, .10), (372, 268), seed=5), crack((344, 200), (398, 226), (372, 268), seed=9)]
    row = [(250 + 102 * k, -70 + 292 * k, 0, 0, (120, 60)) for k in np.linspace(.2, .97, 26)]; big, right, low, chip = (120, 60), (440, 60), (200, 330), (372, 230)
    nails = [(-60, -60), (-60, 252), (-60, 338), (250, -70, 0, 0, right), (452, -60), (562, 216, 10, -26, right), (398, 226, 0, 0, right), (372, 268, 2, 4, low), (372, 268, 0, -6, chip), (398, 226, -1, 0, chip), (546, 250, 34, 88, low), (262, 408, 4, 0, low), (486, 330, 0, 0, low)] + row
    P = Pelt(size, out, cuts, nails, .74); ix = {n: next(k for k, g in enumerate(P.rest) if g.buffer(1).contains(shapely.Point(q))) for n, q in dict(big=big, right=right, low=low, chip=chip).items()}; print(ix, [round(g.area) for g in P.rest]); P.spring(slacks={ix["big"]: .80, ix["right"]: .72, ix["low"]: .70, ix["chip"]: .9}); nap = -.28 + .5 * M.noise(95, 77) ; W = history2(M, sd=sd, nap=nap, **hist); return L.crop(P.carry(M, W.stack, comb=1.), (9, 9, 576, 402)), size, boxes
def history3(M, C=D4, nap=-.28, spot=(372, 250), stroke=((-80, 300), (110, 236), (330, 180), (680, 128)), half=40):
    """Sky ground; an older blade has already thinned the rose in long pale lanes; rose turns to olive over a hand's width of brown; one wide blade through everything; violet-black gathers where the cuts will meet
    and runs out along the bottom; the lower left has dried and lost its edge."""
    x, y = M.x, M.y; low, mid, fine = M.fract(150, 1, 3), M.fract(36, 11, 4), M.fract(5, 21, 3); W = Wall(M); M.on = np.ones_like(x); lane = M.noise(70, 31, 9., -.34); side = sig((x * .9 - y * .30 - 268 + 40 * M.fract(120, 3, 3) + 12 * mid) / 34)
    r = np.hypot((x - spot[0]) / 1.15, y - spot[1]); deep = np.clip(1.05 * np.exp(-(r / 74) ** 1.6 + .25 * mid) + .85 * sig((y * .95 - x * .12 - 268 + 26 * low + 12 * mid) / 22), 0, 1); dry = sig((34 - .62 * x + .9 * (y - 262) - 8 + 26 * mid + 10 * fine) / 7) * sig((190 - x) / 30)
    W.paint((.88 + .05 * mid) * (1 - .97 * dry * sig((mid + .35) / .2)), nap + .15 * mid, 1.5, C[0], (18, 90), .22); W.paint((.95 * (1 - side) * (1 - .45 * deep) * (.80 + .22 * lane + .10 * fine) + .05 * mid) * (1 - dry), nap + .30 * M.noise(24, 7), .7, C[1], (9, 46), .38)
    W.paint((.90 * side * (.88 + .14 * lane) + .10 * sig((mid - 1.1) / .2) + .05 * fine) * (1 - dry), nap + .42 + .35 * M.noise(30, 8), .7, C[2], (8, 38), .4); W.paint((.92 * deep * (.70 + .5 * sig((fine + .8 * mid) / .4)) + .03) * (1 - dry * .8), nap - .4 + .5 * M.noise(18, 9), .5, C[3], (5, 26), .45)
    t, a, rr, g = sweep(M, [(-90, 90), (150, 40), (420, -30)], 34, 1.6, 71, .8, 60, rag=12, grain=.9); W.blade(t * .8, a, 130, .5, .95, g)
    t, a, rr, g = sweep(M, list(stroke), half, 3.3, 40, .55, 150, rag=9, grain=.85); W.blade(np.minimum(t, 3.04), a, 130, .42, .95, g); W.stack[3]["T"] = np.clip(W.stack[3]["T"] + .55 * rr * (.3 + .7 * sig(mid / .4)), 0, 1.1); return W
def c2(boxes=((335, 185), (60, 250), (440, 90))):
    size = L.A2; M = Mat(size, 9.); out = cad((-60, -60, 0), (452, -60, 0), (562, 216, 0), (486, 330, .06), (262, 408, .05), (-60, 338, 0))
    cuts = [crack((250, -70), (352, 222), ("jag", 372, 268), (372, 268, .10), (610, 262), seed=2), crack((-80, 252, .10), (372, 268), seed=5), crack((344, 200), (398, 226), (372, 268), seed=9)]
    row = [(250 + 102 * k, -70 + 292 * k, 0, 0, (120, 60)) for k in np.linspace(.2, .97, 26)]; big, right, low, chip = (120, 60), (440, 60), (200, 330), (372, 230)
    nails = [(-60, -60), (-60, 252), (-60, 338), (250, -70, 0, 0, right), (452, -60), (562, 216, 10, -26, right), (398, 226, 0, 0, right), (372, 268, 2, 4, low), (372, 268, 0, -6, chip), (398, 226, -1, 0, chip), (546, 250, 38, 92, low), (262, 408, 4, 0, low)] + row
    P = Pelt(size, out, cuts, nails, .74); P.pullgain = 2.3; ix = {n: next(k for k, g in enumerate(P.rest) if g.buffer(1).contains(shapely.Point(q))) for n, q in dict(big=big, right=right, low=low, chip=chip).items()}; P.spring(slacks={ix["big"]: .78, ix["right"]: .70, ix["low"]: .68, ix["chip"]: .9}); W = history3(M, nap=-.28 + .45 * M.noise(95, 77)); return L.crop(P.carry(M, W.stack, comb=1., long=1.15), (9, 9, 576, 402)), size, boxes
def history4(M, C=D4, nap=-.28, spot=(372, 250), stroke=((-80, 300), (110, 236), (330, 180), (680, 128)), half=40):
    """Sky ground; an older blade has already thinned the rose in long pale lanes; rose turns to olive over a hand's width of brown; one wide blade through everything; violet-black gathers where the cuts will meet
    and runs out along the bottom; the lower left has dried and lost its edge."""
    x, y = M.x, M.y; low, mid, fine = M.fract(150, 1, 3), M.fract(36, 11, 4), M.fract(5, 21, 3); W = Wall(M); M.on = np.ones_like(x); lane = M.noise(70, 31, 9., -.34); side = sig((x * .9 - y * .30 - 318 + 52 * M.fract(120, 3, 3) + 16 * mid) / 50)
    r = np.hypot((x - spot[0]) / 1.15, y - spot[1]); deep = np.clip(1.05 * np.exp(-(r / 74) ** 1.6 + .25 * mid) + .85 * sig((y * .95 - x * .12 - 268 + 26 * low + 12 * mid) / 22), 0, 1); dry = sig((34 - .62 * x + .9 * (y - 262) - 8 + 26 * mid + 10 * fine) / 7) * sig((190 - x) / 30)
    W.paint((.88 + .05 * mid) * (1 - .97 * dry * sig((mid + .35) / .2)), nap + .15 * mid, 1.5, C[0], (18, 90), .22); W.paint((.95 * (1 - side) * (1 - .45 * deep) * (.80 + .22 * lane + .10 * fine) + .05 * mid) * (1 - .97 * dry), nap + .30 * M.noise(24, 7), .7, C[1], (9, 46), .38)
    W.paint((.90 * side * (.80 + .20 * lane + .16 * fine) + .05 * fine) * (1 - dry), nap + .42 + .35 * M.noise(30, 8), .7, C[2], (8, 38), .4); W.paint((.92 * deep * (.70 + .5 * sig((fine + .8 * mid) / .4)) + .02) * (1 - np.clip(dry * 1.6, 0, 1)), nap - .4 + .5 * M.noise(18, 9), .5, C[3], (5, 26), .45)
    t, a, rr, g = sweep(M, [(-90, 90), (150, 40), (420, -30)], 34, 1.6, 71, .8, 60, rag=12, grain=.9); W.blade(t * .8, a, 130, .5, .95, g)
    t, a, rr, g = sweep(M, list(stroke), half, 3.3, 40, .55, 150, rag=9, grain=.85); W.blade(np.minimum(t, 3.04), a, 130, .42, .95, g); W.stack[3]["T"] = np.clip(W.stack[3]["T"] + .55 * rr * (.3 + .7 * sig(mid / .4)), 0, 1.1)
    for q in W.stack[1:]: q["T"] = q["T"] * (1 - np.clip(dry * 1.5, 0, 1))
    return W
def c3(boxes=((335, 185), (60, 250), (440, 90))):
    size = L.A2; M = Mat(size, 9.); out = cad((-60, -60, 0), (452, -60, 0), (562, 216, 0), (486, 330, .06), (262, 408, .05), (-60, 338, 0))
    cuts = [crack((250, -70), (352, 222), ("jag", 372, 268), (372, 268, .10), (610, 262), seed=2), crack((-80, 252, .10), (372, 268), seed=5), crack((344, 200), (398, 226), (372, 268), seed=9)]
    row = [(250 + 102 * k, -70 + 292 * k, 0, 0, (120, 60)) for k in np.linspace(.2, .97, 26)]; big, right, low, chip = (120, 60), (440, 60), (200, 330), (372, 230)
    nails = [(-60, -60), (-60, 252), (-60, 338), (250, -70, 0, 0, right), (452, -60), (562, 216, 10, -26, right), (398, 226, 0, 0, right), (372, 268, 2, 4, low), (372, 268, 0, -6, chip), (398, 226, -1, 0, chip), (546, 250, 40, 84, low), (262, 408, -58, -4, low)] + row
    P = Pelt(size, out, cuts, nails, .74); P.pullgain = 2.3; P.thin = .16; P.loose = .55; ix = {n: next(k for k, g in enumerate(P.rest) if g.buffer(1).contains(shapely.Point(q))) for n, q in dict(big=big, right=right, low=low, chip=chip).items()}; P.spring(slacks={ix["big"]: .78, ix["right"]: .70, ix["low"]: .68, ix["chip"]: .9}); W = history4(M, nap=-.28 + .45 * M.noise(95, 77)); return ease_off(L.crop(P.carry(M, W.stack, comb=1., long=1.15), (9, 9, 576, 402)), size, 5, .22), size, boxes
def c4(boxes=((335, 185), (60, 250), (440, 90))):
    size = L.A2; M = Mat(size, 9.); out = cad((-60, -60, 0), (452, -60, 0), (562, 216, 0), (486, 330, .06), (262, 408, .05), (-60, 338, 0))
    cuts = [crack((250, -70), (352, 222), ("jag", 372, 268), (372, 268, .10), (610, 262), seed=2), crack((-80, 252, .10), (372, 268), seed=5), crack((344, 200), (398, 226), (372, 268), seed=9)]
    row = [(250 + 102 * k, -70 + 292 * k, 0, 0, (120, 60)) for k in np.linspace(.2, .995, 30)]; big, right, low, chip = (120, 60), (440, 60), (200, 330), (372, 230)
    nails = [(-60, -60), (-60, 252), (-60, 338), (250, -70, 0, 0, right), (452, -60), (562, 216, 10, -26, right), (398, 226, 0, 0, right), (372, 268, 1, -3, low), (372, 268, 0, -6, chip), (398, 226, -1, 0, chip), (546, 250, 40, 84, low), (262, 408, -58, -4, low)] + row
    P = Pelt(size, out, cuts, nails, .74); P.pullgain = 2.3; P.thin = .16; P.loose = .5; P.lip = .92; ix = {n: next(k for k, g in enumerate(P.rest) if g.buffer(1).contains(shapely.Point(q))) for n, q in dict(big=big, right=right, low=low, chip=chip).items()}; P.spring(slacks={ix["big"]: .78, ix["right"]: .70, ix["low"]: .68, ix["chip"]: .9}); W = history4(M, nap=-.28 + .45 * M.noise(95, 77)); return ease_off(L.crop(P.carry(M, W.stack, comb=1., long=1.15), (9, 9, 576, 402)), size, 5, .12), size, boxes
def c5(boxes=((335, 185), (60, 250), (440, 90))):
    size = L.A2; M = Mat(size, 9.); out = cad((-60, -60, 0), (452, -60, 0), (562, 216, 0), (486, 330, .06), (262, 408, .05), (-60, 338, 0))
    cuts = [crack((250, -70), (352, 222), ("jag", 372, 268), (372, 268, .10), (610, 262), seed=2), crack((-80, 252, .10), (372, 268), seed=5), crack((344, 200), (398, 226), (372, 268), seed=9)]
    row = [(250 + 102 * k, -70 + 292 * k, 0, 0, (120, 60)) for k in np.linspace(.2, .995, 30)]; big, right, low, chip = (120, 60), (440, 60), (200, 330), (372, 230)
    nails = [(-60, -60), (-60, 252), (-60, 338), (250, -70, 0, 0, right), (452, -60), (562, 216, 10, -26, right), (398, 226, 0, 0, right), (372, 268, 1, -3, low), (372, 268, 0, -6, chip), (398, 226, -1, 0, chip), (546, 250, 40, 84, low), (262, 408, -58, -4, low)] + row
    P = Pelt(size, out, cuts, nails, .74); P.pullgain = 2.3; P.thin = .16; P.loose = .5; P.lip = .92; ix = {n: next(k for k, g in enumerate(P.rest) if g.buffer(1).contains(shapely.Point(q))) for n, q in dict(big=big, right=right, low=low, chip=chip).items()}; P.spring(slacks={ix["big"]: .78, ix["right"]: .70, ix["low"]: .68, ix["chip"]: .9}); z = shapely.Polygon(np.vstack([curve((343, -12), (350, 14), (357, 38), (363, 62), (368, 84), (374, 106), (380, 132), (382, 152)), [(300, 152), (300, -12)]])); P.G[ix['right']] = P.G[ix['right']].difference(z); P.G[ix['right']] = max(shapely.get_parts(P.G[ix['right']]), key=lambda q: q.area); W = history4(M, nap=-.28 + .45 * M.noise(95, 77)); return ease_off(L.crop(P.carry(M, W.stack, comb=1., long=1.15), (9, 9, 576, 402)), size, 5, .12), size, boxes
def go(n): S, size, b = globals()[n](); L8.check(S, size); from PIL import Image; f = show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]); print(f)
if __name__ == "__main__": [go(n) for n in sys.argv[1:]]
