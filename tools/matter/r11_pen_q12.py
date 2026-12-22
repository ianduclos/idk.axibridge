"""Two lives. One pen turns back at once when young and hardly ever when old; the other the reverse. They share the sheet from the first millimetre."""
from r11_pen_worm import *
W, H = 640, 900; age, who = ground(W, H, 18); N = int(sys.argv[2])
grow = lambda a, lo=6., hi=420.: lo * (hi / lo) ** a
ws = [dict(c=RED, w=.7, at=(210, 280), head=.9, gap=1.9, lands=1100, pace=600, life=lambda t: grow(t)), dict(c=INK, w=.7, at=(430, 610), head=-2.2, gap=1.9, lands=1100, pace=600, life=lambda t: grow(1 - t))]
t = time.time(); g, n = graze(age, who, ws, N, least=5, secs=55, seed=int(sys.argv[3])); s = [dict(p=q, w=w["w"], c=w["c"]) for w, q in g]; print(n, len(s), round(time.time() - t, 1), [w["left"] for w in ws]); draw(s, (W, H), 1500).save(WORK / "try-q12.jpg")
if sys.argv[1] == "save": put("q12-two-lives", s, (W, H), "two pens share a sheet from the first millimetre; the red one turns back at once when young and hardly ever when old, the black one the other way round")
