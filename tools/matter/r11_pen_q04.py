"""One grazing pen goes round and round a black drawing until the paper is full; colour by distance travelled."""
from r11_pen_worm import *
W, H = 640, 860; mode = sys.argv[1]
seed = [res(q, .5) for q in hand("mime_mantis", 11, 2.2, (190, 270, 270, 300))]
wire = Wire(seed); age, who = ground(W, H, blocked=lambda q: wire.near(q)[0] < .5)
q = seed[0]; d = nd.distance_transform_edt(age == 0) * R; g = 1.7
x0 = A(shapely.convex_hull(shapely.multipoints(np.vstack(seed))).exterior.coords)[0]; c = np.vstack(seed).mean(0); at = x0 + (x0 - c) / np.hypot(*(x0 - c)) * g * 1.2; hd = np.arctan2(*(x0 - c)[::-1]) + np.pi / 2
w = [dict(c=RED, w=.7, at=at, head=hd, gap=g, run=0, near=1.6, lands=900, pace=2000)]
got, n = graze(age, who, w, 400000, least=3, secs=50); print(n, len(got))
runs = [(RED, 420), (YELLOW, 300), (None, 120), (CYAN, 420), (BLUE, 240)]; s = []; L = 0.
for _, p in got:
    s += [k for k in yarn(p, runs, .8, L) if k["c"]]; L += arc(p)[-1]
s += [dict(p=q, w=.8, c=INK) for q in seed]
draw(s, (W, H), 1500).save(WORK / "try-q04.jpg")
if mode == "save": put("q04-round-and-round", s, (W, H), "one pen circles a black drawing, always beside its own last lap, until the sheet is full; colour depends on how far it has gone")
