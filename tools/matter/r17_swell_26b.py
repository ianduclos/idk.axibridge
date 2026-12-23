from r17_swell_26 import *
def hem(pins, pens, seed, n=7, spread=.45, short=.35):
    "threads from pin to pin, each pulled a little differently; some let go before the end"
    r = np.random.default_rng(seed); S = []
    for pn in pens:
        for (x0, y0, b, s), (x1, y1, _, _) in zip(pins, pins[1:] + pins[:1]):
            l = np.hypot(x1 - x0, y1 - y0); m = n if l > 90 else 3 if l > 40 else 2
            for q in np.sort(r.normal(0, spread, m)):
                h = b + s * (pn["tight"] + q) + (0 if s else r.normal(0, .0015)); c = A([x1 - x0, y1 - y0], float); nn = A([c[1], -c[0]]) / l; t = np.linspace(0, 1, max(3, int(l / 1.2)))[:, None]
                if abs(h) < 1e-4: p = A([x0, y0]) + t * c
                else:
                    R = l * (1 + h * h) / (4 * abs(h)); sg = np.sign(h); ap = h * l / 2; o = A([x0, y0]) + c / 2 + nn * (ap - sg * R); th = 4 * np.arctan(abs(h)); ph = (t - .5) * th; p = o + sg * R * (nn * np.cos(ph) + (c / l) * np.sin(ph) * sg)
                if r.random() < short: k = int(len(p) * r.uniform(.35, .85)); p = p[:k] if r.random() < .5 else p[-k:]
                if len(p) > 2: S.append(dict(p=p, w=pn["w"], c=pn["c"]))
    return S
PINS = [(40, 152, .15, .10), (300, 44, 0, 0), (311, 70, -.5, .1), (336, 50, 0, 0), (331, 84, .4, .1), (354, 94, .13, .12), (374, 470, 0, 0), (350, 556, -.30, .12), (206, 498, 0, 0), (222, 318, 0, 0), (74, 396, -.13, .12), (30, 176, .7, .1)]
def cut(S, size): return L.crop(S, (9, 9, size[0] - 18, size[1] - 18))
def full(nm, size, pins, pens, seed, soft, tot, curl, boxes, holes=1.5, save=None, why="", **k):
    t0 = time.time(); G = Grid2(size); S = cut(hem(pins, pens, seed), size)
    for i, (pn, (v, st, a)) in enumerate(zip(pens, fields(G, pins, pens, seed, soft, tot, curl, holes))): s, d = eat(v, st, pn["w"], pn["c"], seed=i + 1, ang=a, pull=.2, start=.4, stop=.06, lost=.8); S += s
    print(len(S), round(time.time() - t0, 1)); show(nm, S, size, boxes=boxes); print(round(time.time() - t0, 1))
    if save: L.save(save, S, why, T, size)
if __name__ == "__main__": full("t6b", (420, 594), PINS, PENS, 5, [(200, 250, 2)], .5, 2., [(296, 38), (200, 300), (300, 230)])
