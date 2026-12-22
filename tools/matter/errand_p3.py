from errand_hands import *; from errand_push import job, shape
size = (300, 218)
def world(r, n=7, big=(12, 34)):
    w = World(size)
    for i in range(n): w.blob(r.uniform([35, 30], [265, 188]), r.uniform(*big), r, k=int(r.integers(4, 9)), squash=r.uniform(.4, 1))
    w.done(); return w
for seed in (1, 2):
    r = np.random.default_rng(seed); w = world(r)
    while True:
        p = r.uniform([10, 10], [290, 208])
        if w.sdf[int(p[1]+w.pad), int(p[0]+w.pad)] > 5: break
    t, tc, f = grope(w, r, p, int(r.integers(7)), n=14)
    print("grope", f, len(t)); ink.save("errand", f"p03-grope-{seed}", [{"p": q, "w": .5} for q in cut(t, size, 2)], size, seed)
for seed in (1, 2):
    r = np.random.default_rng(seed); posts = r.uniform([40, 30], [260, 190], (11, 2)); jobs = r.uniform([15, 15], [285, 203], (9, 2))
    t, ti = leash(r, np.array([150., 109]), posts, jobs, 230)
    print("leash", len(t), len(ti)); ink.save("errand", f"p04-leash-{seed}", [{"p": t, "w": .9}] + [{"p": x, "w": .3} for x in ti], size, seed)
for seed in (1, 2):
    r = np.random.default_rng(seed); hand = (250, 190); S = []
    pr = []
    for i in range(7):
        shp = shape(r, r.uniform(6, 12)); t, P, sp, _ = job(shp, (*r.uniform([170, 30], [280, 90]), r.uniform(0, 6)), (195+i*14, 150, 0), r, hand, gap=2.5, maxp=10, tol=3)
        hand = t[-1]; pr.append(t)
    t = np.concatenate(pr); E = elbow(t, np.array([-40., 240 if seed == 1 else -30]), 190, 175, 1 if seed == 1 else -1)
    E2 = elbow(E, np.array([60., 330 if seed == 1 else -60]), 150, 130, -1)
    S = [{"p": soft(t, .8), "w": .35}] + [{"p": x, "w": 1.1} for x in cut(soft(E, 1.5), size)]
    ink.save("errand", f"p05-elbow-{seed}", S, size, seed)
