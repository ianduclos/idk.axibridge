from r18_free_lib import *
ST = (420, 594)
def half(g, p, deg):
    "g cut by a straight line through p: (left of the way, right of it)."
    a = np.radians(deg); u = A([np.cos(a), np.sin(a)]); n = A([-u[1], u[0]]); p = A(p, float); H = Polygon([p - u * 2000, p + u * 2000, p + u * 2000 + n * 2000, p - u * 2000 + n * 2000]); return g - H, g & H
def slid(g, deg, d): a = np.radians(deg); return shapely.transform(g, lambda q: q + d * A([np.cos(a), np.sin(a)]))
def bite(g, h, at, deg=0.):
    "h takes a piece out of g at the nearest place on its edge; the piece lies at `at`."
    from shapely.ops import nearest_points
    c = h.centroid; n = nearest_points(g.boundary, c)[0]; h = shapely.transform(h, lambda q: q + A([n.x - c.x, n.y - c.y])); return whole(g - h), move(whole(g & h), at, deg)
def l1():   # huge upper left cut by two sides, its bitten piece far lower right, a needle between pointing at it
    g = con(2201, 640, (170, 130), 12); b, c = bite(g, con(2834, 120, (345, 250), 20), (505, 352), 34); return [b, c, con(2411, 190, (455, 70), 58)], L.A2
def l2():   # one body cut straight; the small end slid along the cut to the far corner; a third lies parallel, thin
    g = con(2332, 560, (250, 210), -8); a, b = half(g, (330, 150), 58); a, b = sorted([a, b], key=lambda q: -q.area); return [slid(a, 58, -40), slid(b, 58, 190), con(2465, 150, (500, 60), 58)], L.A2
def l3():   # standing: a mass hangs in from the top, a small one stands at the foot under its point
    return [con(2826, 520, (190, 120), 170), con(1924, 92, (300, 520), 10), con(2567, 210, (90, 430), -20)], ST
def l4():   # two large from opposite corners, points past each other, a crumb in the line of both
    return [con(2293, 420, (60, 330), 30), con(2844, 430, (520, 110), 200), con(1987, 46, (318, 218), 40)], L.A2
def l5():   # a long straight edge comes in from the right; far left a small one has the same edge
    a, b = half(con(2576, 620, (470, 250), 0), (400, 190), -17); c, d = half(con(2014, 200, (90, 300), 25), (92, 283.7), -17); return [a if a.area > b.area else b, c if c.area > d.area else d, con(2782, 70, (232, 90), 0)], L.A2
def l6():   # standing: nearly everything at the left edge, one bite of it far right
    g = con(2860, 640, (70, 300), -6); b, c = bite(g, con(1801, 150, (190, 250), 70), (330, 480), -50); return [b, c, con(2389, 120, (350, 90), -60)], ST
def l7():   # four: a file of unequal ones, all leaning the same way but the last
    return [con(1996, 330, (150, 150), 95), con(2533, 190, (355, 190), 25), con(2852, 90, (468, 235), 60), con(2300, 34, (543, 330), 200)], L.A2
def l8():   # the piece slid down a vertical cut, off the foot of a big one leaving above
    a, b = half(con(2293, 560, (230, 160), 200), (205, 200), 96); a, b = sorted([a, b], key=lambda q: -q.area); return [slid(a, 96, -70), slid(b, 96, 230), con(2411, 130, (355, 400), 20)], ST
def l9():   # big low, cut by paper below and right; tiny high left; a thin one hanging between, nearer to neither
    return [con(2014, 700, (420, 390), -12), con(2834, 44, (70, 66), 10), con(2465, 210, (205, 170), 75)], L.A2
def l10():
    g = con(2332, 760, (330, 60), 176); b, c = bite(g, con(2869, 170, (240, 190), 0), (120, 345), 62); return [b, c, con(2203, 66, (505, 372), 25)], L.A2
def l11():
    g = con(2826, 760, (70, 470), 12); b, c = bite(g, con(2897, 130, (240, 330), 40), (338, 96), 100); return [b, c, con(2411, 175, (330, 270), -82), ], ST
def l12():
    a, b = half(con(2201, 560, (300, 210), 90), (300, 190), 20); return [slid(a, 20, -120), slid(b, 20, 150), con(1987, 40, (110, 330), 0)], L.A2
ALL = [l1, l2, l3, l4, l5, l6, l7, l8, l9, l10, l11, l12]
def draw(fs, out, cols=4, w=560):
    F = []
    for f in fs: g, s = f(); g = [paper(q, s) for q in g]; F.append(R.plain(f.__name__, g, T, s)); d = [round(a.distance(b)) for i, a in enumerate(g) for b in g[i + 1:]]; print(f.__name__, "gaps", d, "areas", [round(q.area / 100) for q in g])
    board(F, out, cols, w)
if __name__ == "__main__": draw(ALL, SC + "plain.png")
