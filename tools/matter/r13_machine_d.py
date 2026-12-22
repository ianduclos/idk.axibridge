"Matter r13, machine, D: one walk that would have left this picture behind."
from r13_machine_traffic import *
from r13_machine_c import cut, inside
def along(q, n, pens): k = len(q) // n + 1; return [dict(p=q[i * k:(i + 1) * k + 1], pen=pens[i]) for i in range(n)]
def d01_one_walk():
    """The roads are the lines of a tangle over a loose ruling. One walk, never lifted, that has gone over each road as often as a picture of two dark bodies needs. The pen changes colour after each sixth of the way."""
    W, H = 720, 520; r = np.random.default_rng(2); T_ = hand("matisse", 9, 7, (-20, -20, 760, 560)) + hand("river_oxbow", 4, 6, (-10, -10, 740, 540)); R = []
    for i in range(70): a = r.uniform(0, np.pi); c = A([r.uniform(0, W), r.uniform(0, H)]); d = A([np.cos(a), np.sin(a)]); R.append(res([c - 900 * d, c + 900 * d], 4.))
    S = [p for q in T_ + R for p in cut(res(q, 1.), W, H, 16)]; E, pos = roads(S); f = lambda q: 5 * np.maximum(ease(1.4 - np.hypot((q[:, 0] - 250) / 150, (q[:, 1] - 300) / 210)), ease(1.3 - np.hypot((q[:, 0] - 540) / 90, (q[:, 1] - 160) / 130))) + .35
    out, c = walk(E, A([f(p).mean() for *_, p in E])); q = route(E, out, c, .6)
    show("d01-one-walk", along(q, 6, "ybgrmk"), {k: dict(c=v, w=.6, wet=0.) for k, v in dict(y=YELLOW, b=BLUE, g=CYAN, r=RED, m=MAGENTA, k=INK).items()}, (W, H), d01_one_walk.__doc__)
def d02_three_walkers():
    """The marker sheet b03 again, but by three walkers with fine pens on a net of the same three directions. Each walks one unbroken line for its colour, up to five passes a road, and has to cross the others' ground to reach its own."""
    from r13_machine_b import straight, rooms
    W, H = 720, 520; im = np.asarray(Image.open(WORK / "b03-rooms-by-whole-lines.jpg").convert("RGB"), float) / 255; st = []
    net = [s["p"] for a, g in ((0, 9.), (np.pi / 2, 9.), (1.02, 9.)) for s in straight(W, H, a, g, 1., 0, 14)]; E, pos = roads(net); mid = [p for *_, p in E]
    for pen, c in (("p", "#E8B7C8"), ("r", "#D14D41"), ("b", "#2F5FA8"), ("k", INK)):
        if pen == "p": continue
        G = Grid(np.exp(-((im - rgb(c)) ** 2).sum(2) / .05), W, H, blur=1.5); w = 4.6 * A([G.at(p).mean() for p in mid]); out, n = walk(E, np.where(w < .3, 0, w)); st.append(dict(p=route(E, out, n, .7, spread=1.05, round_=1.2), pen=pen))
    show("d02-three-walkers", st, dict(r=dict(c="#D14D41", w=.7, wet=0.), b=dict(c="#2F5FA8", w=.7, wet=0.), k=dict(c=INK, w=.7, wet=0.)), (W, H), d02_three_walkers.__doc__)
def d03_few_roads():
    """The same walk on a map of few roads, with a marker, up to five times over each road, more towards one corner. At every crossing all the passes squeeze through one point and come out in another order. Six pens, one after another along the way; the last is black."""
    W, H = 900, 640; r = np.random.default_rng(11); T_ = hand("marden", 7, 5, (10, -30, 880, 700)) + hand("ingres", 2, 3, (300, 60, 560, 520)); R = [res([[x, -10], [x + d, 650]], 4.) for x, d in ((95, 60), (610, -190), (640, 120))]
    S = [p for q in T_ + R for p in cut(res(q, 1.), W, H, 18)]; E, _ = roads(S); f = lambda q: 1.2 + 4.2 * ease((q[:, 0] * .5 + q[:, 1] - 150) / 700); out, c = walk(E, A([f(p).mean() for *_, p in E])); q = route(E, out, c, 2.6, spread=1.12, round_=3.)
    show("d03-few-roads", along(q, 6, "ygbmrk"), {k: dict(c=v, w=2.6, wet=0.) for k, v in dict(y="#E3B23C", b="#6BA3D0", g="#A9C98F", r=RED, m="#E7A9C0", k=INK).items()}, (W, H), d03_few_roads.__doc__)
if __name__ == "__main__": run(globals())
