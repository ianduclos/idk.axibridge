from r18_free_body import *
C = ("#9DB8A0", "#D98A94", "#3B4A8C", "#4C4226"); W_ = (2., 1., .7, .5)
def layout():
    w = con(2844, 452, (508, 104), 199); h = con(2293, 470, (74, 300), 34); wedge, crumb = bite(w, con(1987, 74, (352, 232), 200), (236, 196), -52); c0 = whole(w).difference(wedge); c0 = whole(c0).centroid.coords[0]; return [h, wedge, crumb, (c0, crumb.centroid.coords[0], -52)], L.A2
def make(sd=0):
    gs, size = layout(); from_ = gs[3:]; gs = [whole(paper(g, size, 9.5)) for g in gs[:3]]; M = Mat(size, 9.); f = fields(M, sd); x, y = M.x, M.y; low, mid, fine, wide, rub = (f[k] for k in ("low", "mid", "fine", "wide", "rub"))
    hollow, wedge, crumb = gs; bl, ridge, ba = scrape(M, [(-60, 372), (150, 300), (330, 206), (660, 20)], 34, 30, sd)
    w = Wall(M); keep = (1 - .85 * bl).clip(0)
    T1, t1, d1 = edge(M, hollow, temper(M, [(20, 120, 0., 46)]), 3, 9, 34); T2, t2, d2 = edge(M, wedge, temper(M, [(585, 60, 0., 60)]), 5, 9, 30); T3, t3, d3 = edge(M, crumb, temper(M, []), 7, 5, 8)
    hot = sig((1.1 * low + .8 * mid + (300 - y) / 130) / .4); cold = sig((1.1 * wide + .8 * mid - .1) / .45); r = sig((rub + .2) / .35); lip = lambda d, k: np.exp(-((d - k) / 1.1) ** 2)
    # the hollow: broad pale daubs, pink rubbed over them, blue only where the pink stayed away
    a1 = t1(mix(M.curl(210, 6 + sd) * .5 + .9 + .5 * mid, ba, np.clip(bl * 1.3, 0, .95)))
    w.paint(T1 * (.72 + .15 * mid), a1, W_[0], C[0], (14, 80), .3); w.paint(T1 * (.1 + .85 * hot * (.35 + .75 * r)) * keep + T1 * .3 * ridge, a1 + .4, W_[1], C[1], (6, 42), .4)
    w.paint(T1 * ((1 - hot) * (.4 + .6 * r) * keep + .2 * lip(d1, 1.)), a1 - .5, W_[2], C[2], (5, 26), .45); w.paint(T1 * (.6 * sig((mid + (y - 330) / 90 - .7) / .3) * (.4 + .6 * r) * keep + .55 * ridge * r), a1 + .1, W_[3], C[3], (3, 16), .5)
    # the wedge: dark, drawn out towards its point; the pale pen is nearly absent, only the scrape opens it
    to = np.arctan2(330 - y, 388 - x); a2 = t2(mix(mix(M.curl(60, 9 + sd), to, .75), ba, np.clip(bl * 1.4, 0, .9)))
    w.paint(T2 * (.12 + .75 * bl * (.6 + .4 * r)), a2, W_[0], C[0], (12, 70), .25); w.paint(T2 * ((.18 + .55 * (1 - cold)) * keep + .25 * bl * r), a2 + .3, W_[1], C[1], (6, 40), .35)
    w.paint(T2 * (.35 + .62 * cold * (.5 + .5 * r)) * keep, a2 - .25, W_[2], C[2], (8, 46), .3); w.paint(T2 * ((.12 + .55 * sig((low - .4 * mid + (330 - y) / 260 - .3) / .5) * (.4 + .7 * r)) * keep + .5 * ridge + .35 * lip(d2, 1.)), a2 + .2, W_[3], C[3], (4, 24), .4)
    # the crumb: the densest place of the sheet, short stubborn marks
    (cx, cy), (ax, ay), dg = from_[0]; q = np.radians(dg); X, Y = x - ax, y - ay; ox, oy = X * np.cos(q) + Y * np.sin(q) + cx, -X * np.sin(q) + Y * np.cos(q) + cy; look_ = lambda z: map_coordinates(z, [oy / H - .5, ox / H - .5], order=1, mode="nearest")
    b3 = look_(bl); k3 = (1 - .95 * b3).clip(0); a3 = t3(mix(M.curl(7, 21), look_(ba) + q, np.clip(b3 * 1.5, 0, .95))); w.paint(T3 * (.35 + .5 * b3), a3, W_[0], C[0], (4, 12), .5); w.paint(T3 * .75 * k3, a3 + .8, W_[1], C[1], (3, 10), .7); w.paint(T3 * .3 * k3, a3, W_[2], C[2], (3, 9), .7); w.paint(T3 * ((.6 + .3 * fine) * k3 + .5 * look_(ridge)), a3 - .7, W_[3], C[3], (2, 8), .8)
    # one pen after the other, not one shape after the other
    st = w.stack; w.stack = [q for c in C for q in st if q["c"] == c]; return clean(w.draw(260000), gs, size), size
if __name__ == "__main__" and "plain" in sys.argv: g, s_ = layout(); print(R.plain("a01", [paper(q) for q in g[:3]], T)); sys.exit()
if __name__ == "__main__" and "keep" in sys.argv: S, size = pickle.loads(Path(SC + "a01.pkl").read_bytes()); R.save("a01-the-scrape-goes-on", S, "one scrape goes through two far shapes as if the paper between them were painted too; the piece missing from one lies on the way to the hollow of the other", T, size); sys.exit()
if __name__ == "__main__":
    t = time.time(); S, size = make(); Path(SC + "a01.pkl").write_bytes(pickle.dumps((S, size))); see("a01", S, size, [(30, 320, 60, 45), (360, 200, 60, 45), (206, 170, 60, 45)]); print(round(time.time() - t), "s")
