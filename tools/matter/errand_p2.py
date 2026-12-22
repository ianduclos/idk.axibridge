from errand_push import *
# a: one large thing; b: many things put in a row; c: same things, moved again and again
def go(seed, mode):
    r = np.random.default_rng(seed); S = []; size = (300, 218)
    if mode == "a":
        shp = shape(r, 45); t, P, sp, com = job(shp, (80, 70, 0), (215, 140, 2.4), r, (20, 200))
        S += [{"p": soft(t, 1), "w": .5}, {"p": at(P, shp[0]), "w": 1.6}]
    if mode == "b":
        hand = (290, 20); 
        for i in range(9):
            s = r.uniform(7, 15); shp = shape(r, s)
            t, P, sp, com = job(shp, (*r.uniform([40, 25], [270, 130]), r.uniform(0, 6)), (35 + i*28, 185, 0), r, hand, gap=2.5)
            hand = t[-1]; S.append({"p": soft(t, .8), "w": .4})
            print(i, len(sp))
    if mode == "c":
        hand = (20, 110); shp = shape(r, 24); q = (70, 110, 0)
        for i, g in enumerate([(230, 110, 3.1), (70, 110, 0), (230, 110, 3.1), (70, 110, 0), (150, 60, 1.5)]):
            t, P, sp, com = job(shp, q, g, r, hand); hand = t[-1]; q = P[-1]
            S.append({"p": soft(t, .8), "w": .4, "c": ink.INK}); print(len(sp))
            S.append({"p": at(P, shp[1]), "w": 1.2, "c": "#AF3029"})
    ink.save("errand", f"p02-push-{mode}{seed}", S, size, seed=seed, params={"mode": mode})
for m, s in (("a", 1), ("a", 4), ("b", 2), ("c", 3)): go(s, m)
