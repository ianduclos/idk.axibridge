"A black cover made of leaves that lock. A large coloured limb is behind it; only the openings between the leaves show it."
from r17_cover_lib import *
K, RD, PK, OX, BT = "#100F0F", "#C8402F", "#F2A596", "#7A2233", "#EFC75E"
def a():
    F = rect(26, 24, 568, 396)
    # five openings, top to bottom, all bending one way and each its own
    C = [([(60, 24), (92, 110), (58, 215), (104, 310), (84, 396)], [(0, .25), (.3, .5), (.55, 5), (.8, .8), (1, .2)]),
         ([(150, 24), (196, 100), (160, 200), (214, 305), (176, 396)], [(0, .3), (.22, 7), (.45, 15), (.62, 3), (.85, .6), (1, .3)]),
         ([(262, 24), (300, 90), (262, 195), (330, 300), (286, 396)], [(0, .3), (.2, 1), (.42, 9), (.66, 30), (.86, 6), (1, .5)]),
         ([(392, 24), (398, 100), (356, 190), (424, 290), (398, 396)], [(0, .6), (.15, 6), (.34, 20), (.52, 5), (.75, 1), (1, .3)]),
         ([(500, 24), (486, 120), (452, 200), (520, 280), (500, 396)], [(0, .3), (.4, .6), (.6, 4), (.72, 11), (.86, 2), (1, .3)])]
    O = unary_union([body(curve(p), prof(curve(p), k)) for p, k in C]).intersection(F)
    cover = F.difference(O)
    q = silk(hand("matisse", 14, 4., (70, 60, 460, 300))[0], 14); limb = body(q, swell(q, 9, 34, "bend", 40, 60))
    q2 = curve([(40, 330), (170, 260), (300, 330), (420, 250), (560, 90)]); arm = body(q2, prof(q2, [(0, 4), (.4, 30), (.7, 14), (1, 40)]))
    S = fat(cover, 3., .7, K, 0.); see = O.buffer(-.6)
    S += solid(limb.intersection(see), .7, RD, .0) + solid(see.intersection(arm).difference(limb.buffer(.7)), .7, PK, .0)
    return S
if __name__ == "__main__" and "a" in sys.argv[1:]:
    go("2a", a(), L.A2, [(240, 200, 130, 100), (330, 60, 110, 90)])
def b():
    "Openings gather in one corner; the limb crosses them all and comes out on the right, whole."
    F = Polygon(np.vstack([[(24, 24), (404, 24)], curve([(404, 24), (418, 120), (378, 215), (424, 320), (396, 396)]), [(24, 396)]])).buffer(0)
    C = [([(24, 372), (80, 250), (62, 130), (112, 24)], [(0, .2), (.3, 1.2), (.62, 8), (.8, 3), (1, .4)]),
         ([(30, 396), (130, 262), (150, 150), (236, 24)], [(0, .2), (.22, .8), (.5, 21), (.72, 5), (.9, .5), (1, .3)]),
         ([(40, 396), (190, 330), (262, 200), (300, 110), (404, 40)], [(0, .2), (.3, .6), (.5, 5), (.63, 13), (.8, 1.2), (1, .4)]),
         ([(60, 396), (230, 372), (330, 300), (402, 215)], [(0, .2), (.4, .5), (.7, 9), (.88, 3), (1, .3)])]
    O = unary_union([body(curve(p), prof(curve(p), k)) for p, k in C]); cover = F.difference(O)
    q = curve([(34, 150), (90, 196), (165, 170), (250, 200), (330, 262), (430, 262), (500, 190), (476, 104), (520, 60), (566, 84)])
    r = prof(q, [(0, 3), (.14, 13), (.3, 30), (.45, 22), (.6, 17), (.72, 41), (.82, 13), (.9, 2.2), (.97, 6), (1, .3)]); limb = body(q, r)
    n = np.gradient(q, axis=0); n = np.c_[-n[:, 1], n[:, 0]] / np.hypot(*n.T)[:, None]; core = body((q + n * (r * .35)[:, None])[60:-520], np.maximum(.05, (r * .13)[60:-520]))
    S = fat(cover, 3., .7, K, 0.); see = limb.difference(cover.buffer(.7)).difference(core)
    return S + solid(see, .7, RD, .5)
if __name__ == "__main__" and "b" in sys.argv[1:]: go("2b", b(), L.A2, [(110, 130, 130, 100), (400, 40, 170, 130)])
