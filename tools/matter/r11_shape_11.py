from r11_shape_8 import *
W, H = 900, 640; r = np.random.default_rng(11); B = [(19, 1000), (24, 900), (20, 820)]; best = None; base = {}
for _ in range(1500):
    G = []; 
    for i, z in B:
        k = (i, int(r.integers(12)) * 30)
        if k not in base: base[k] = bodyno(i, z, 20, turn=k[1])
        G.append((k, r.uniform((.25 * W, .25 * H), (.75 * W, .75 * H))))
    m = [mask(aff.translate(base[k], *c), W, H, 10) for k, c in G]; n = np.sum(m, 0); f = [float((n == j).mean()) for j in range(4)]; only = min(float((x & (n == 1)).mean()) for x in m); s = min(f[3], .25) * 2 + min(f[0], .22) * 1.5 + min(only, .07) * 3 + min(f[2], .2)
    if best is None or s > best[0]: best = (s, f, only, G)
print(best[1], best[2]); G = [aff.translate(base[k], *c) for k, c in best[3]]; pt, an = 2.7, 1.2
level = [sbox(-99, -99, W + 99, H + 99)] + [shapely.Polygon()] * 2
for g in G: level = [level[j].difference(g).union(level[j - 1].intersection(g)) for j in range(3)]
out = [s for j in range(3) for s in cut(P(straight((-20, -20, W + 20, H + 20), pt, an, j * pt / 3), [INK, RED, BLUE][j], .8), level[j])]; out = cut(out, sbox(0, 0, W, H)); look("q11", out, (W, H))
if "put" in sys.argv: put("q11-erased-by-the-third", out, (W, H), "Three slabs over one straight ground. Under one, the lines move a third of a step and turn red; under two, two thirds and blue; under all three, a whole step, and the ground is back as if nobody lay there.", share=best[1])
