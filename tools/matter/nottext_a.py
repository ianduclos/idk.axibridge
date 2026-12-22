from nottext_core import *
# a: raw probes with the original mechanism. which bodies, how much handling, what scale
def a1(seed=1):   # one of each, only the fussing, far apart
    r = np.random.default_rng(seed); S = []
    for i in range(7):
        t = Thing(body(r, 15, i), r); g = (30+i*40, 55+30*(i % 2), 0); T, _ = t.handle((g[0]+3, g[1]-4, .3), g, (g[0], g[1]-20), 45); S += [soft(q) for q in T]
    go("a01-seven", S, (300, 140), seed)
def a2(seed=2, k=0, n=260, nm="a02-one"):   # one enormous
    r = np.random.default_rng(seed); t = Thing(body(r, 80, k), r, gap=11); T, _ = t.handle((150, 100, .5), (150, 112, 0), (150, 10), n, tol=.1, wob=5); go(nm, [soft(q, 1.5) for q in T], (300, 218), seed, k=k)
def a3(seed=3):   # tiny page, uneven lines of them
    r = np.random.default_rng(seed); S = []; y = 14
    while y < 285:
        x = 14+r.exponential(6)
        while x < 196:
            s = r.choice([2.2, 3.2, 4.6], p=[.4, .45, .15]); t = Thing(body(r, s), r, gap=.7); T, _ = t.handle((x+s, y, r.normal(0, .5)), (x+s, y+r.normal(0, .5), 0), (x, y-s), int(r.integers(6, 34)), tol=.05); S += [soft(q, .5) for q in T]
            x += 2*s+1.3+(r.exponential(9) if r.random() < .18 else 0)
        y += r.uniform(9, 12)
    go("a03-tiny", S, (210, 297), seed, pen=.18)
def a4(seed=4):   # the thing turns a little under the hand all the time: strata
    r = np.random.default_rng(seed); S = []
    for i in range(3):
        t = Thing(body(r, 30), r, gap=4); c = (55+i*95, 75); T, _ = t.handle((*c, 0), (*c, 0), (c[0], 10), 170, tol=.1, goals=lambda k: (c[0]+k*.03, c[1]+8*math.sin(k/50), k*.006)); S += [soft(q) for q in T]
    go("a04-turning", S, (300, 150), seed)
if __name__ == "__main__":
    import time; t0 = time.time()
    a1(); print(time.time()-t0); a2(); a2(5, 1, 260, "a02-one-collar"); a3(); print(time.time()-t0); a4(); print(time.time()-t0)
    look(["a01-seven", "a02-one", "a02-one-collar", "a03-tiny", "a04-turning"], sys.argv[1])
