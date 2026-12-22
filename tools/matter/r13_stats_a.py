"The pen that has been here before: sheets a.."
from r13_stats_lib import *
def a01_knit_remembers():
    "A pen that has only ever seen one knitted sheet with a hole in it draws on empty paper. Every step was once made there; it knits against its own knitting."
    l, (W, H) = lines_of("fill/fill_silt_gen-s112"); s = Seen(l, W, H, step=1.2, place=0.)
    return pen(s.go(34000, 600, 420, at=(300, 200), loyal=1.1, seed=2), INK, .4), (600, 420)
def a02_neglect():
    "The same pen that learned a strapped machine, but it no longer feels anything on its left."
    l, (W, H) = lines_of("contraption/run-108"); s = Seen(l, W, H, step=1.1, place=0.); c = np.r_[np.zeros(8), np.ones(8)]
    return pen(s.go(30000, 500, 500, at=(250, 250), loyal=1.2, seed=5, cut=c), INK, .4), (500, 500)
def a03_heirs():
    "Seven pens. The first learned an old drawing; each next one learned only the strip its forerunner drew, and draws beside it, feeling its ink."
    l, (W, H) = lines_of("liquid/b-melt"); w, Hh = 128, 420; S = []; sh = None; q = fit(l, (4, 4, w - 8, Hh - 8))
    for g in range(7):
        s = Seen(q, w, Hh, step=1.2, place=.6)
        if sh is None: sh = s.sheet(w * 7, Hh)
        n = max(3000, min(9000, len(s.F))); z = Seen.go(s, n, w * 7, Hh, sheet=sh, at=(w * g + w / 2, 30), box=(w * g - 14 if g else 4, 4, min(w * 7 - 4, w * (g + 1) + 14), Hh - 4), loyal=1.3, seed=g, place0=(w * g, w))
        S += pen(z, INK if g % 2 == 0 else BLUE, .4); q = [p - [w * g, 0] for p in z]
    return S, (w * 7, Hh)
def a04_two_memories():
    "Two pens take turns on one sheet. Black remembers a knitted sheet, red remembers a rope round a room. Each feels the other's ink and can only take it for something it knows."
    a, (W, H) = lines_of("fill/fill_silt_gen-s112"); b, (W2, H2) = lines_of("errand/p09-back-1"); s = Seen(a, W, H, step=1.2, place=0.); t = Seen(b, W2, H2, step=1.2, place=0.); sh = s.sheet(600, 420); S = []
    for i in range(12):
        S += pen(t.go(1300, 600, 420, sheet=sh, at=(60 + 45 * i, 80 + (i * 137) % 260), seed=i, loyal=1.4), RED, .6)
        S += pen(s.go(2100, 600, 420, sheet=sh, at=(540 - 42 * i, 60 + (i * 211) % 300), seed=i, loyal=1.1), INK, .4)
    return S, (600, 420)
if __name__ == "__main__": run(globals())
