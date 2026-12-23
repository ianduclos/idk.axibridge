from r17_swell_6 import *
def go(nm, h, sd, ln, box, turn, m, big, lx, ly, size, base=.12, ang=0., kk=1., other=.35, boxes=()):
    p = silk(fit(hand(h, sd, ln, (0, 0, 100, 100)), box, turn)[0], 3); q, g = gap(p, m, .8, kk); a, b, d = edges(p, q, 0); k = np.clip(np.abs(d) / big, 0, 1.5)
    s = Seep(g, [(a, base + k), (b, other * k)], size, ang, lx, ly)
    S = outside(give_up((10, 10, size[0] - 20, size[1] - 20), .35, .3, INK, ang, s.at), g); show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    go("q6b", "mime_monkey_hands", 3, 1.3, (40, 14, 500, 392), 0, 70, 24, 46, 10, L.A2, boxes=[(90, 180, 90, 90)])
    go("q6c", "mime_dragon", 4, 1.3, (60, 20, 300, 560), .4, 70, 24, 46, 10, UP, boxes=[(90, 180, 90, 90)])
