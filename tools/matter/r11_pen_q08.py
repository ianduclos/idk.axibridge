"""Five habits as far apart as they go, a late one, and land nobody takes."""
from r11_pen_worm import *
W, H = 900, 640; age, who = ground(W, H, 18)
ws = [dict(c=RED, w=.8, at=(90, 560), head=-.75, gap=3., tight=.012, loose=60., near=.5, lands=34, pace=3000, leap="far"),       # nearly never turns
      dict(c=BLUE, w=.65, at=(610, 420), head=1., gap=1.7, run=7, lands=1500, pace=260),                                          # can hardly move
      dict(c=YELLOW, w=.8, at=(300, 250), head=3., gap=2.6, run=210, lands=45, pace=420),                                        # goes far, comes back
      dict(c=INK, w=.65, at=(380, 90), head=2.4, gap=1.9, run=0, near=2., lands=900, leap="far", pace=900, start=int(sys.argv[3]))]             # comes late, thin, and goes round what it finds
t = time.time(); g, n = graze(age, who, ws, int(sys.argv[2]), least=5, secs=55, seed=int(sys.argv[4])); s = [dict(p=q, w=w["w"], c=w["c"]) for w, q in g]; print(n, len(s), round(time.time() - t, 1), {w["c"]: (w["left"], round(sum(arc(q)[-1] for v, q in g if v is w) / 1000, 1)) for w in ws}); draw(s, (W, H), 1500).save(WORK / "try-q08.jpg")
if sys.argv[1] == "save": put("q08-latecomer", s, (W, H), "one pen can hardly turn, one can hardly move, one goes far and comes back, and a thin black one comes when most of the land is gone; some land stays nobody's")
