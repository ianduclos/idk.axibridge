"""Painting out with ink."""
from r13_marden_lib import *
def grid(W, H, g, x0=0, y0=0): return [A([[x, y0], [x, H]], float) for x in np.arange(x0 + g / 2, W, g)] + [A([[x0, y], [W, y]], float) for y in np.arange(y0 + g / 2, H, g)]
def test():
    "One known case: a 1.4 mm line, then its surroundings raised."
    T = Tone(200, 200); l = A([[100., 0], [100, 200]]); s = [dict(p=l, w=1.4, c=INK)]; T.ink(s); print("line alone", seen(T, l)); r = np.random.default_rng(1)
    for w in (.2, .35, .5, .62):
        T = Tone(200, 200).ink(s); o = T.cover(arm(200, 200, .35, r), w); print("wanted", w, "got", round(T.look()[200:600, 200:600].mean(), 3), "line stands out by", round(seen(T, l), 3), "strokes", len(o))
def n01_grid_painted_out():
    "A ruled grid, half of it painted out in its own ink: the strokes only touch paper that is lighter than a grid line."
    W, H = 500, 700; r = np.random.default_rng(3); G = [dict(p=res(p, 1.), w=1.2, c=INK) for p in grid(W, H, 25)]; T = Tone(W, H).ink(G); y, x = np.mgrid[:H, :W]
    want = np.where(x > 250 + 6 * np.sin(y / 60.), .6, 0) ; o = T.cover(arm(W, H, .33, r, long=(120, 420), box=(240, 0, W, H)), want)
    print("left", [round(seen(T, A([[125 + 12.5 * k, 50], [125 + 12.5 * k, 650]])), 3) for k in (-1, 1)], "right", [round(seen(T, A([[x0, 50], [x0, 650]])), 3) for x0 in (337.5, 412.5)]); return G + o, (W, H)
if __name__ == "__main__":
    if "test" in sys.argv: test()
    run(globals())
