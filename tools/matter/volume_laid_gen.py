"""LAID. A restless drawing falls over furniture that is not there. The drawing was made flat, by hands shoving things
about (or by a throw, or it is writing); it knows nothing of what is under it. Where it climbs, the furniture shows.
Offline, deterministic; the seed decides whatever is not set (or, with wander=0, the defaults do).

    volume_laid_gen.py --seed 3 --count 12 --set furniture=2 --set drawing=thrown"""
from volume_gen import *
from scipy.ndimage import map_coordinates, median_filter
from errand_table import Thing, Table, Hand, drag, shape   # round 1's pushing hands, used as they are

PARAMS = {
    "drawing": dict(default="pushed", choices=["pushed", "thrown", "writing"], help="What was drawn before it was laid: traces of shoved things, flights seen from above, or rows of a tiny changing throw."),
    "lines": dict(default=14, min=3, max=26, help="How much drawing there is: things shoved, or flights, or rows of writing."),
    "furniture": dict(default=5, min=1, max=12, help="How many hidden solids stand on the floor."),
    "height": dict(default=60, min=5, max=150, help="Height of the tallest, mm; the drawing has to climb it."),
    "breadth": dict(default=26, min=8, max=60, help="Half-width of the broadest, mm."),
    "two_rooms": dict(default=0, min=0, max=1, help="1 stands the red lines on other furniture than the black ones, in the same place."),
    "slack": dict(default=0., min=0, max=1, help="0 drops straight down every wall, 1 hangs from edge to floor like cloth."),
    "opaque": dict(default=0, min=0, max=1, help="1 lets the furniture hide what is behind it, although it is not drawn."),
    "tilt": dict(default=.85, min=.3, max=1.35, help="How low you stand: small looks down on a plan, large sees mostly walls."),
    "turn": dict(default=0., min=-.7, max=.7, help="Turn of the room before it is seen, radians."),
    "wander": PARAMS["wander"],
}
def roll(r):
    d = str(r.choice(["pushed", "thrown", "writing"], p=[.6, .25, .15])); w = d == "writing"
    n = int(r.choice([1, 2, 3, 5, 7, 10])); b = int(r.uniform(12, 50))
    if w: n, b = max(n, 3), max(b, 26)                     # rows need something broad to climb
    return dict(drawing=d, lines={"pushed": int(r.integers(4, 20)), "thrown": int(r.integers(9, 26)), "writing": int(r.integers(16, 27))}[d], furniture=n, height=int(r.choice([18, 45, 70, 100, 140])),
        breadth=b, two_rooms=int(not w and r.random() < .4), slack=float(np.round(r.choice([0, 0, .3, .8]), 2)), opaque=int(r.random() < (.6 if w else .3)), tilt=float(np.round(r.uniform(.55, 1.2), 2)), turn=float(np.round(r.choice([0, r.uniform(-.6, .6)]), 2)))

def shoved(r, N, size):
    W, H = size; k = r.uniform(.8, 1.6); Th = [Thing(shape(r, k*r.uniform(5, 17)), (*r.uniform([25, 25], [W-25, H-25]), r.uniform(0, 6)), r) for _ in range(N)]; T = Table(Th, size)
    a, b, c = r.uniform([40, 40, 0], [W-40, H-40, 6]); A = Hand(r.uniform([5, 5], [W-5, H-5]), {i: (a+r.normal(0, 14), 30+(H-60)*i/N, 0) for i in range(N)}, r, gap=r.uniform(2, 6)); C = Hand(r.uniform([5, 5], [W-5, H-5]), {i: (W/2+35*math.cos(i*.9+c), b+35*math.sin(i*.9+c), i) for i in range(0, N, 2)}, r, gap=4, turn=1)
    for i in range(int(N*r.uniform(1.6, 2.6))): A.act(T); C.act(T) if i % 3 == 0 else 0
    return [{"p": A.line(), "w": .35}, {"p": C.line(), "w": .7}]+[{"p": x, "w": .28, "c": RED} for x in (drag(b, b.shp[0]) for b in Th) if x is not None]

def flights(r, N, size):
    W, H = size; S = []
    for i in range(N):
        cor = box8(*(r.uniform(15, 45)*np.array([1, r.uniform(.3, .9), r.uniform(.1, .5)]))); O = toss(r, cor, ROOM(0, 0, W/2-4, H/2-4, 60), r.uniform([-W/3, -H/3, -20], [W/3, H/3, 20]), r.uniform(-110, 110, 3), int(r.integers(400, 1100)), g=0, damp=3, spin=3)
        for j in r.permutation(8)[:int(r.integers(1, 5))]: S.append({"p": way(O, cor[j])[:, :2]+[W/2, H/2], "w": .6 if i % 4 == 0 else .3, "c": RED if i % 3 == 2 else ink.INK})
    return S

def rooms(r, n, size, h, b):
    B = []; W, H = size
    for i in range(n):
        s = 1 if i == 0 else r.uniform(.25, 1); x, y = r.uniform([W*.2, H*.2], [W*.8, H*.8]); hh = max(4, h*(1 if i == 0 else r.uniform(.15, 1))); k = r.random()
        if k < .25: B.append(stand(hh, x, y, b*s*.8))
        elif k < .37: B.append(body(1, (x, y, 0), up(r.uniform(0, 3)), (b*s*1.2, b*s*.8, hh), 0))
        elif k < .47: B.append(body(3, (x, y, hh*.5), rotm(r), (b*s, 0, b*s*.25), 0))
        else: B.append(crate(x, y, r.choice([0, r.uniform(-.8, .8)]), b*s, b*s*r.uniform(.3, 1), hh))
    return np.array(B)

def drape(T, slack, k=2):
    """the drawing cannot fall faster than a slope: a cone let down over the heights"""
    if slack <= 0: return T
    H = T.copy(); st = 1/(slack*1.6+.05)/k                  # mm of fall per cell
    for _ in range(900):
        P = np.pad(H, 1, mode="edge"); N = np.maximum.reduce([P[:-2, 1:-1], P[2:, 1:-1], P[1:-1, :-2], P[1:-1, 2:]])-st; G = np.maximum(H, N)
        if (G-H).max() < 1e-3: break
        H = G
    return H

def climb(T, q, k=4):
    """heights along a line, read between the cells; a chatter along a wall is taken out, a wall is not"""
    h = map_coordinates(T, [q[:, 1]*k-.5, q[:, 0]*k-.5], order=1, mode="nearest"); return median_filter(h, 11, mode="nearest") if len(h) > 11 else h

def generate(seed, **given):
    settle(seed, given, PARAMS); r = np.random.default_rng([seed, 11]); p = choose(r, roll, given, PARAMS); r = np.random.default_rng([seed, 12])
    size = [(300, 218), (218, 300)][int(r.random() < .55)]; W, H = size; N = int(p["lines"])
    if p["drawing"] == "pushed": S = shoved(r, max(N, 2), size)
    elif p["drawing"] == "thrown": S = flights(r, N, size)
    else:
        word, mid, big = tiny(r); st = H/(N+1); q = st*.86/big; S = []; i = 0
        for y in np.arange(st*.8, H-st*.3, st):
            for x in np.arange(st*.8, W-st*.3, st): i += 1; S += [{"p": resample(np.c_[(t-mid)*q, t[:, 0]*0], .15)[:, :2]+[x, y], "w": .22} for t in word(i)]
    n = int(p["furniture"]); R = [rooms(r, n, size, p["height"], p["breadth"]) for _ in range(1+int(p["two_rooms"]))]; about = (W/2, H/2, 0)
    e = cam(np.vstack([np.zeros(3), np.eye(3)]), p["turn"], -p["tilt"], (0, 0, 0)); view = e[1:, 2]-e[0, 2]                 # world direction towards the eye
    C, D = [], []
    for j, B in enumerate(R):
        T = np.maximum(np.nan_to_num(relief(B, 0., W, H, 4)[:, :, 0], nan=0.), 0); T = drape(T, p["slack"], 4)
        for s in S:
            if (s.get("c", ink.INK) == RED and len(R) > 1) != (j == 1): continue
            q = resample(np.asarray(s["p"], float), .25) if len(s["p"]) > 2 else s["p"]
            if len(q) < 4: continue
            w3 = resample(np.c_[q, climb(T, q)], .3)
            if len(w3) < 4: continue
            ok = lit(B, w3, view) if p["opaque"] else np.ones(len(w3), bool); C.append(cam(w3, p["turn"], -p["tilt"], about)); D.append((s, ok))
    C, *_ = fit(C, size, 9); generate.last = p
    return [{"p": q, "w": s.get("w", .35), "c": s.get("c", ink.INK)} for c, (s, ok) in zip(C, D) for q in runs(c[:, :2], ok & inside(c, size), 3)], size

@njit(cache=True)
def lit(B, P, v):
    ok = np.ones(len(P), np.bool_)
    for i in range(len(P)):
        t = 1.5
        while t < 400:
            f = sd(B, P[i, 0]+v[0]*t, P[i, 1]+v[1]*t, P[i, 2]+v[2]*t)
            if f < -.4: ok[i] = False; break
            t += max(abs(f), .4)
    return ok
if __name__ == "__main__": main(generate, PARAMS, "laid")
