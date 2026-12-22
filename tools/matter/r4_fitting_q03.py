"""q03: the gaps of a crowded page, taken as things and crowded in their turn. Sheet = the paper the first page used, so what is empty is what was used."""
from r4_fitting_lib import *
def page0():
    d = pickle.load(open(W / "q01.pkl", "rb")); t = things("cloth|plate"); return [put(t[i]["poly"], *x, k=k) for i, k, x in zip(d["ix"], d["ks"], d["x"])], d["F"]
def gaps(G, F, least=14):
    g = box(0, 0, *F).difference(unary_union([q.buffer(.1) for q in G])).buffer(-.35).buffer(.35); return [q.simplify(.15) for q in polys(g) if q.area > least]
def lock(gs, F, seed, stop=.006, shrink=(.8, .56), roomy=1.):
    """leave the turn, scatter, tighten from two sides"""
    r = np.random.default_rng(seed); n = len(gs); c = [q.representative_point() if 0 else q.centroid for q in gs]; loc = [affinity.translate(q, -p.x, -p.y) for q, p in zip(gs, c)]; b = Bodies(loc, 1.6, .5); b.x = np.c_[[p.x for p in c], [p.y for p in c], np.zeros(n)] * [roomy, roomy, 1]; b.v = np.c_[r.normal(size=(n, 2)) * .8, r.normal(size=n) * .05]
    X, Y = F[0] * roomy, F[1] * roomy; b.run(30, (0, 0, X, Y), damp=.97); tot = sum(q.area for q in gs)
    for k in range(700):
        X, Y = X - shrink[0], Y - shrink[1]; b.run(5, (0, 0, X, Y), mu=.2, damp=.6)
        if k % 5 == 4:
            pen = tot - unary_union([b.geo(i) for i in range(n)]).area
            if pen / tot > stop: break
    return b, (X, Y)
if __name__ == "__main__":
    import time; G, F = page0(); s = time.time(); P = [q for q in gaps(G, F)]; print("gaps", len(P), "share", sum(q.area for q in P) / F[0] / F[1], "largest", sorted([round(q.area) for q in P])[-8:]); gen = [(P, None, F)]
    for k in range(3):
        b, f = lock(P, gen[-1][2], 5 + k); A = sum(q.area for q in P); print("generation", k + 1, "frame", np.round(f), "fill", round(A / f[0] / f[1], 3), "s", round(time.time() - s), flush=True); geo = [b.geo(i) for i in range(len(P))]; gen.append((geo, b.x.copy(), f)); P = gaps(geo, f, 5); print("  gaps", len(P), "area", round(sum(q.area for q in P)))
    pickle.dump(gen, open(W / "q03.pkl", "wb")); o = []
    for q in gen[1][0]: o += rings(q)
    draw(o, gen[1][2], 1400).save(W / "q03-look.jpg")
