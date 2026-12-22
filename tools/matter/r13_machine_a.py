"Matter r13, machine, A: checks of the press, and the pen with no ink of its own."
from r13_machine_press import *
def check():
    P = dict(k=dict(c="#808080", w=2., wet=0.), y=dict(c=YELLOW, w=2., wet=.3, lift=.8), k2=dict(c=INK, w=2., wet=1.), o=dict(c=ORANGE, w=2., cover=1.))
    h = lambda y, pen: dict(p=[[5, y], [95, y]], pen=pen); v = lambda x, pen: dict(p=[[x, 5], [x, 55]], pen=pen)
    at = lambda im, x, y: np.array(im)[int(y * im.width / 100), int(x * im.width / 100)] / 255. / rgb(PAPER)
    im = press([h(20, "k")], P, (100, 60), 1000, most=None); one = at(im, 50, 20)[0]
    im = press([h(20, "k"), v(50, "k"), v(50, "k")], P, (100, 60), 1000, most=None, clock=[A([0, 3.]), A([10, 12.]), A([20, 22.])]); print("one pass", one, "three passes", at(im, 50, 20)[0], "should be", one ** 3)
    a = at(press([h(20, "k2"), v(50, "o")], P, (100, 60), 1000), 50, 20); b = at(press([v(50, "o"), h(20, "k2")], P, (100, 60), 1000), 50, 20); print("opaque last", a, "opaque first", b, "orange", rgb(ORANGE))
    for wait in (1, 25, 100): 
        im = press([h(20, "k2"), v(50, "y")], P, (100, 60), 1000, clock=[A([0, 3.]), A([3. + wait, 5. + wait])]); print("yellow 5 mm past black, after", wait, "s", at(im, 50, 26).round(2), "before it", at(im, 50, 14).round(2))
    c = plan([dict(p=res([[0, 0], [200, 0]], 1.))])[0]; print("200 mm line takes", c[-1], "s; by hand", (200 / 55 + 55 / 762))
check() if __name__ == "__main__" and "check" in sys.argv else None

# ---- the pen with no ink of its own: a colourless blender. It can only move what is still wet.
def order_of(strokes, start=(0, 0)):
    "Greedy nearest next stroke, either way round: how a plotter would sort them."
    from scipy.spatial import cKDTree
    E_ = A([[s["p"][0], s["p"][-1]] for s in strokes]); left = np.ones(len(strokes), bool); at = A(start, float); o = []
    for _ in strokes:
        d = np.hypot(*(E_ - at).transpose(2, 0, 1)); d[~left] = 1e9; i, e = np.unravel_index(d.argmin(), d.shape); left[i] = False; s = strokes[i]; o.append(s if e == 0 else {**s, "p": s["p"][::-1]}); at = E_[i][1 - e]
    return o
WATER = dict(c="#F1EEE2", w=1.6, wet=.0, lift=.95, load=.6)
def a01_nothing_but_water():
    """Black, red and blue lines by three hands; then a pen with only water goes over them once, in one long line. It shows only where it met ink that was still wet, and what it drags is the age of the line."""
    W, H = 420, 300; S = []; r = np.random.default_rng(4)
    marks = [q for j, y in enumerate(np.arange(24, H - 14, 9.)) for q in [res([[18, y], [W - 18, y + 3 * np.sin(j)]], .8)]]
    w = res(hand("loop", 3, 9, (20, 18, W - 40, H - 36))[0], .8) if False else None
    zig = []
    for j, q in enumerate(marks): S.append(dict(p=q if j % 2 == 0 else q[::-1], pen="krb"[j * 7 % 3]))
    x = np.arange(22, W - 20, 5.5); z = np.vstack([A([[a, 16], [a, H - 12]]) if i % 2 == 0 else A([[a, H - 12], [a, 16]]) for i, a in enumerate(x)]); S.append(dict(p=res(z, .8), pen="water"))
    show("a01-nothing-but-water", S, dict(k=dict(c=INK, w=.8, wet=.9), r=dict(c=RED, w=.8, wet=.9), b=dict(c=BLUE, w=.8, wet=.9), water=WATER), (W, H), a01_nothing_but_water.__doc__, dry=260., carry=26.)
if __name__ == "__main__": run(globals())
