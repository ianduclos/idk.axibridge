"""First the errands, then one thread that lives beside them. The rooms the errands leave decide how long a lap is, and the lap decides the colour."""
from r11_pen_errands import *
from r11_pen_worm import ground, graze, R
def walls(age, lines, thick=.6):
    q = np.vstack([res(p, .3) for p in lines]); age[np.clip((q[:, 1] / R).astype(int), 0, age.shape[0] - 1), np.clip((q[:, 0] / R).astype(int), 0, age.shape[1] - 1)] = 1; return age
if __name__ == "__main__":
    W, H = 900, 640; seed = int(sys.argv[2]); r = np.random.default_rng(seed); pl = []
    while len(pl) < 11:
        q = r.uniform([50, 50], [W - 50, H - 50])
        if all(np.hypot(*(q - k)) > 150 for k in pl): pl.append(q)
    legs, wear = errands(A(pl), W, H, 75, seed, takes=3., refuse=.6, room=14., reach=200., easy=.6); E = [q for _, q in legs]
    age, who = ground(W, H, 20); walls(age, E)
    ws = [dict(c=RED, w=.8, at=(W / 2 + 40, H / 2), head=.4, gap=1.6, run=0, near=2.2, lands=int(sys.argv[4]), pace=4000, leap="near", start=10)]
    g, n = graze(age, who, ws, int(sys.argv[3]), least=5, seed=seed); P = float(sys.argv[5]); f = [(YELLOW, .26 * P), (RED, .24 * P), (None, .12 * P), (CYAN, .22 * P), (BLUE, .16 * P)]; L = 0.; s = []
    for _, p in g: s += [k for k in yarn(p, f, .85, L) if k["c"]]; L += arc(p)[-1]
    s += [dict(p=res(q, 1.), w=.4, c=INK) for q in E]; print(len(legs), n, len(g)); draw(s, (W, H), 1500).save(WORK / "try-q10.jpg")
    if sys.argv[1] == "save": put("q10-rooms", s, (W, H), "black errands leave rooms; one thread then lives in them, always beside its own last lap, and its colour depends only on how far it has gone, so each room makes its own rhythm")
