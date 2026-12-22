"""Four grazing pens with different habits share one field."""
from r11_pen_worm import *
W, H = 820, 580; age, who = ground(W, H); t = time.time()
ws = [dict(c=INK, w=.7, at=(260, 200), head=.3, run=130, lands=400, pace=300), dict(c=RED, w=.7, at=(600, 150), head=2., run=0, side=-1, curl=.02, lands=400, pace=300),
      dict(c=BLUE, w=.7, at=(520, 420), head=1., run=40, lands=400, pace=300), dict(c=YELLOW, w=.7, at=(120, 470), head=5., run=300, tight=.25, lands=400, pace=300)]
g, n = graze(age, who, ws, int(sys.argv[2])); s = [dict(p=q, w=w["w"], c=w["c"]) for w, q in g]; print(n, len(s), round(time.time() - t, 1)); draw(s, (W, H), 1500).save(WORK / "try-worm.jpg")
if sys.argv[1] == "save": put("q03-grazers", s, (W, H), "four pens graze one field in turns; each stays beside whatever is already drawn, never touches it, and turns back after its own distance")
