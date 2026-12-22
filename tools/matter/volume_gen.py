"""THROWN. Solids nobody draws are hurled, dropped or set adrift among other solids nobody draws. The lines are
the ways a few of their points went. Offline, deterministic; the seed decides whatever is not set
(or, with wander=0, the defaults do).

    volume_gen.py --seed 7 --count 12 --set release=dropped --set things=20
    from volume_gen import generate; strokes, size = generate(7, things=1, gaps="writing")

Its sister, volume_laid_gen.py, lays a chaotic drawing over furniture that is not there."""
from volume_h import *

PARAMS = {
    "release": dict(default="hurled", choices=["hurled", "dropped", "adrift"], help="Thrown sideways, let fall, or left spinning without weight in a closed room."),
    "things": dict(default=1, min=1, max=40, help="How many solids; one makes a beast or a sail, many small ones make a crowd."),
    "points": dict(default=4, min=1, max=9, help="How many points of each solid leave a line."),
    "crowding": dict(default=.3, min=0, max=1, help="0 follows unrelated corners, 1 follows a row of points crowded towards one corner, so lines run as ribs that swell and shut."),
    "repeats": dict(default=1, min=1, max=16, help="The same throw made again a hair differently: one line that frays at every knock."),
    "obstacles": dict(default=0, min=0, max=7, help="Hidden solids standing on the floor, known only from what bounces off them."),
    "seen": dict(default=0, min=0, max=7, help="At how many of its hardest knocks the solid itself is caught, opaque."),
    "shadow": dict(default=0, min=0, max=1, help="1 also draws, finer, the shadow the points cast on the floor."),
    "gaps": dict(default="empty", choices=["empty", "crates", "writing"], help="The foreign regime that moves into the room left over: crates of every size, or rows of one tiny throw that slowly changes."),
    "depth": dict(default=.6, min=0, max=1, help="How strongly a near line interrupts a far one; 0 leaves all crossings whole."),
    "pen": dict(default=.35, min=.2, max=.8, help="Line width of the main lines, mm."),
    "wander": dict(default=1., min=0, max=1, help="1 lets the seed choose every parameter you did not set; 0 holds them at the defaults listed here."),
}

def settle(seed, given, params=PARAMS):
    bad = set(given)-set(params)
    if bad: raise ValueError(f"unknown parameter {sorted(bad)}; there are {list(params)}")
    for k, v in given.items():
        q = params[k]
        if "choices" in q and v not in q["choices"]: raise ValueError(f"{k}: one of {q['choices']}")
        if "min" in q and not q["min"] <= v <= q["max"]: raise ValueError(f"{k}: {q['min']} to {q['max']}")

def roll(r):
    """what a seed is, before anything is held fixed"""
    rel = str(r.choice(["hurled", "dropped", "adrift"], p=[.45, .27, .28])); p = {"release": rel}
    p["things"] = {"hurled": int(r.choice([1, 1, 1, 2, 3, 6])), "dropped": int(r.integers(8, 34)), "adrift": int(r.choice([1, 1, 2]))}[rel]
    many = p["things"] > 5
    p["repeats"] = 1 if many or r.random() < .72 else int(r.integers(5, 14)); fr = p["repeats"] > 1
    p["points"] = int(r.integers(1, 3)) if many or fr else int(r.integers(3, 9)); p["crowding"] = float(np.round(r.choice([0, .25, .7, 1]), 2)) if rel != "adrift" else float(np.round(r.uniform(.3, 1), 2))
    p["obstacles"] = int(r.integers(1, 7)) if rel == "dropped" or r.random() < .35 else 0
    p["seen"] = int(r.integers(2, 7)) if not many and r.random() < .33 else 0
    p["shadow"] = int(rel == "hurled" and not p["seen"] and r.random() < .5)
    p["gaps"] = str(r.choice(["empty", "crates", "writing"], p=[.66, .14, .2])); p["depth"] = float(np.round(r.choice([0, .4, .7, 1]), 2)); p["pen"] = float(np.round(.55-.03*min(p["things"]*p["points"]*p["repeats"], 9)+r.uniform(-.05, .12), 2))
    return p

def choose(r, roll, given, params):
    w = given.get("wander", 1); base = {k: q["default"] for k, q in params.items()}; rolled = roll(r)
    p = {**base, **{k: v for k, v in rolled.items() if r.random() < w}, **given}; return p

def tiny(r):
    """a word: one small throw, and how fast it changes from place to place"""
    cor = box8(*(r.uniform([24, 14, 4], [40, 32, 14]))); q = r.normal(size=4); w = r.normal(0, 4.5, 3); v = (r.uniform(60, 130), r.uniform(-90, 0), 0); pk = r.permutation(8)[:int(r.integers(2, 5))]; n = int(r.integers(260, 560)); dw = r.choice([.0004, .0009, .002])
    def word(i):
        O = toss(r, cor, [FLOOR(190)], (40, 60, 0), v, n, w=w*(1+dw*i), q=q); return [cam(way(O, cor[j]), .5, .45)[:, :2] for j in pk]
    a = np.vstack(word(0)); lo, hi = a.min(0), a.max(0); return word, (lo+hi)/2, (hi-lo).max()

def writing(r, S, size, clear_=.6):
    word, mid, big = tiny(r); st = r.uniform(7.5, 11.5); k = st*.82/big; D = dist(S, size); T = []; i = 0; W, H = size
    for y in np.arange(4+st*.6, H-3-st*.4, st):
        for x in np.arange(4+st*.6, W-3-st*.4, st):
            i += 1; L = [resample(np.c_[(t-mid)*k, t[:, 0]*0], .15)[:, :2]+[x, y] for t in word(i)]; L = [l for l in L if len(l) > 2]
            if not L: continue
            p = np.vstack(L); ix = np.clip((p*2).astype(int), 0, [W*2-1, H*2-1])
            if D[ix[:, 1], ix[:, 0]].min() > clear_: T += [{"p": l, "w": .2} for l in L]
    return S+T

def generate(seed, **given):
    settle(seed, given); r = np.random.default_rng([seed, 5]); p = choose(r, roll, given, PARAMS); r = np.random.default_rng([seed, 6]); rel, N = p["release"], int(p["things"]); big = 40*N**-.55+(3 if N > 5 else 0)
    span = min(60+N*16, 260); size = [(300, 218), (218, 300)][int(r.random() < .4)] if N < 6 else [(300, 218), (300, 150)][int(r.random() < .5)]
    ay, ax = (r.uniform(.15, .7), r.uniform(.2, .55)) if rel != "dropped" else (r.uniform(0, .3), r.uniform(.05, .35))
    if rel == "adrift": B = ROOM(0, 0, *r.uniform([85, 75, 70], [130, 105, 100])); c0 = np.zeros(3)
    else:
        B = [FLOOR(200), body(0, (-320, 0, 0), np.eye(3), (150, 900, 900), 0), body(0, (span+320, 0, 0), np.eye(3), (150, 900, 900), 0), body(0, (0, 0, -290), np.eye(3), (900, 900, 180), 0), body(0, (0, 0, 290), np.eye(3), (900, 900, 180), 0)]; c0 = np.array([span/2, 100, 0])
    for _ in range(int(p["obstacles"])):
        s = r.uniform(12, 34); k = int(r.choice([0, 0, 1, 2, 3])); x = c0+[r.uniform(-.5, .5)*span, 0, r.uniform(-30, 30)]; x[1] = 200-s*r.uniform(.3, 1.1) if rel != "adrift" else r.uniform(-50, 50)
        B.append(body(k, x, rotm(r), {0: s*r.uniform([.6, .3, .3], [1, 1, .8]), 1: s*r.uniform([.7, .4, .4], [1, .8, .8]), 2: (s, 0, s*.35), 3: (s, 0, s*.28)}[k], 2 if k == 0 else 0))
    A, G, K = [], [], []; grav = {"hurled": r.uniform(350, 700), "dropped": r.uniform(250, 500), "adrift": 0}[rel]; damp = r.uniform(2, 9)
    ln = {"hurled": (450, 1200), "dropped": (190, 360), "adrift": (1300, 3300)}[rel]; frays = r.normal(0, 1, 16)*r.choice([.003, .008, .02]); frays[0] = 0
    dim0 = np.array([1, r.uniform(.4, .95), r.uniform(.1, .45)]); vel = r.uniform([50, -120, -20], [130, 0, 20])*[r.choice([-1, 1]), 1, 1]
    for i in range(N):
        d = big*dim0*r.uniform(.8, 1.2, 3)*(1.3 if rel == "adrift" else 1); d = np.maximum(d, 2.5); cor = box8(*d); q = r.normal(size=4); n = int(r.uniform(*ln)); clear_ = False
        w = r.normal(0, {"hurled": 5, "dropped": 10, "adrift": 1.8}[rel], 3)
        for _ in range(200):
            if rel == "adrift": x = r.uniform(-25, 25, 3)
            elif rel == "hurled": x = np.array([span/2-np.sign(vel[0])*r.uniform(0, .5)*span, r.uniform(20, 110), r.uniform(-20, 20)])
            else: x = np.array([r.uniform(0, span*1.15), r.uniform(70, 110), r.uniform(-30, 30)])
            if sd(np.array(B), *x) > np.linalg.norm(d)*.9: break
        v = {"adrift": vel*[1, .8, 1.5], "hurled": vel*r.uniform(.8, 1.2, 3), "dropped": r.normal(0, 4, 3)}[rel]; pk = r.permutation(8); a = cor[pk[0]]; b = -a*r.uniform([.4, -.9, -1], [1, .8, -.2]); m = int(p["points"]); c = p["crowding"]
        P = [cor[pk[j % 8]]*(1-c)+(a+(b-a)*(j/max(m-1, 1))**2.1)*c for j in range(m)]
        for f in range(int(p["repeats"])):
            O = toss(r, cor, B, x, v, n, g=grav, w=w*(1+frays[f]), q=q, damp=damp, mu=.3)
            for u in P:
                t = resample(way(O, u)); A.append(cam(t, ay, ax, c0))
                if p["shadow"] and rel != "adrift": s = t.copy(); s[:, 0] += (200-s[:, 1])*.35; s[:, 1] = 200; G.append(cam(s, ay, ax, c0))
            if f == 0 and p["seen"]: K += [cam(np.array([o[:3]+qm(o[3:7])@z for z in cor]), ay, ax, c0) for o in O[bangs(O, int(p["seen"]))]]
    C, *_ = fit(A+G+K, size, 10 if p["gaps"] == "empty" else r.uniform(12, 40)); na, ng = len(A), len(G); hk = dict(g0=.3+.6*p["depth"], g1=.04*p["depth"], cap=1+2.5*p["depth"])
    S = S_(C[:na], size, p["pen"], h=p["depth"] > 0, hk=hk)+(S_(C[na:na+ng], size, max(.2, p["pen"]*.5), h=False) if ng else [])
    for c8 in sorted(C[na+ng:], key=lambda c: c[:, 2].mean()): S = minus(S, hull(c8).buffer(.6))+[{"p": e[:, :2], "w": min(.9, p["pen"]*1.9)} for e in solid_edges(c8)]
    if p["gaps"] == "crates": S = stuff(r, S, size, int(r.integers(30, 260)), most=r.uniform(16, 60), least=1.6, gap=.7, w=p["pen"], wmin=.2, margin=4)
    if p["gaps"] == "writing": S = writing(r, S, size)
    generate.last = p; return S, size

def main(gen, params, name):
    import argparse
    a = argparse.ArgumentParser(description=gen.__doc__); a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[], metavar="name=value")
    a.add_argument("--tag", default=name, help="image names start with this"); a.add_argument("--params", action="store_true", help="list the parameters"); a = a.parse_args()
    if a.params:
        for k, q in params.items(): print(f"{k:10} {q.get('choices') or (q['min'], q['max'])}  default {q['default']}\n           {q['help']}")
        return
    g = {}
    for s in a.set:
        k, v = s.split("=", 1); q = params.get(k)
        if q is None: raise SystemExit(f"unknown parameter {k}; there are {list(params)}")
        g[k] = v if "choices" in q else type(q["default"])(float(v))
    for s in range(a.seed, a.seed+a.count):
        S, z = gen(s, **g); print(gen.last); out(f"{a.tag}-{s:03d}", S, z, s, gen.last)
if __name__ == "__main__": main(generate, PARAMS, "thrown")
