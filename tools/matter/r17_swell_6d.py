"All ink goes one way. The line is felt from one side; its other edge exists only where ink from further back runs into it."
from r17_swell_6 import *
def go(nm, p, m, big, lx, ly, size, base=.12, ang=0., kk=1., drift=.8, top=1.5, boxes=(), pitch=.35, w=.3, view=True):
    q, g = gap(p, m, .8, kk); a, b, d = edges(p, q, 0); k = base + np.clip(np.abs(d) / big, 0, top); n = normal(p) * np.sign(d)[:, None]; u = A([np.cos(ang), np.sin(ang)]); f = n @ u; src = []
    for e, s_ in ((a, 1), (b, -1)):
        i = s_ * f > .12
        if i.any(): src.append((e[i], (k * np.clip(s_ * f * 1.6, 0, 1))[i]))
    s = Seep(g, src, size, ang, lx, ly, drift=drift); S = outside(give_up((10, 10, size[0] - 20, size[1] - 20), pitch, w, INK, ang, s.at), g)
    if view: show(nm, S, T, size, boxes)
    return S
if __name__ == "__main__":
    p = silk(fit(hand("mime_monkey_hands", 3, 1.3, (0, 0, 100, 100)), (20, 14, 480, 392))[0], 3)
    go("q6d", p, 70, 26, 30, 7, L.A2, ang=.1, boxes=[(90, 180, 90, 90)])
    go("q6e", p, 70, 26, 34, 7, L.A2, ang=np.pi / 2 + .25, boxes=[(90, 180, 90, 90)])
