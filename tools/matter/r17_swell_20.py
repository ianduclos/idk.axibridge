"An open hand, closed wrongly by each pen. The hand is a hair where every pen changes its mind."
from r17_swell_lib import *
import sys
def closed(p, tail): return side_(p, tail)
def dice(seed, size, k=(1, 3)):
    r = np.random.default_rng(seed); W, H = size
    return [[(r.uniform(-.5, 1.5) * W, r.uniform(-.5, 1.5) * H) for _ in range(r.integers(*k))] for _ in range(3)]
def go(nm, p, hair, tails, pens, size, boxes=(), view=True, extra=()):
    B = (9, 9, size[0] - 18, size[1] - 18); g = body(p, hair, 1.2) if hair is not None else shapely.Point(-9, -9).buffer(1); S = []
    for (c, w, pitch, ang), t in zip(pens, tails): S += outside(inside(rows(B, pitch, w, c, ang), closed(p, t)), g)
    S += list(extra)
    if view: show(nm, S, T, size, boxes)
    return S
PENS = [("#D0A215", .7, .98, .3), ("#CE5D97", .7, .98, .3), ("#4385BE", .7, .98, .3)]
if __name__ == "__main__":
    from PIL import Image
    hs = [("dancer_madeline", 1), ("dancer_amber", 11), ("hokusai", 1), ("dance_particles", 11), ("matisse", 6), ("dance_fluidity", 6)]; Z = Image.new("RGB", (2280, 1100), "#888")
    for i, (h, sd) in enumerate(hs):
        size = L.A2; p = silk(fit([hand(h, sd, 1.4, (0, 0, 100, 100))[0]], (30, -20, 534, 450), i * .5)[0], 2.5); r = swell(p, .1, .5, "breath", 40, 0, i)
        go(f"d{i}", p, r, dice(i + 3, size), PENS, size); a = Image.open(L.OUT / T / "work" / f"d{i}.jpg"); a.thumbnail((755, 545)); Z.paste(a, (i % 3 * 760, i // 3 * 550))
    Z.save(L.OUT / T / "work/sheet.jpg")
