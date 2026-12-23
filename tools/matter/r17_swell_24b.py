from r17_swell_24 import *
if __name__ == "__main__":
    t0 = time.time(); size = L.A2
    pens = [dict(c="#E3BC55", w=1.5, off=.7, len=2.2, bend=.006, size=1.3, start=.6, lmin=5, turn=.5), dict(c="#D4656B", w=1., off=0., len=1.8, bend=.012, start=.6, lmin=5, turn=.6), dict(c="#5F97B5", w=1., off=-.5, len=1.8, bend=.012, start=.6, lmin=5, turn=.6), dict(c="#4A2340", w=.4, off=.3, len=1.2, bend=.03, size=.8, crack=1, stop=.05, start=.4, lmin=3.5)]
    #            deep left low      hot left        middle         raw top right    right low       low middle       ember           bare places
    P = [(90, 320), (165, 130), (330, 190), (500, 70), (545, 330), (300, 385), (236, 292), (24, 30), (590, 170), (430, 415), (12, 200)]
    val = [(.2, .5, .75, .95, .7, .3, .5, -.3, -.2, -.35, -.1), (.25, 1.05, .6, .14, .3, .55, 1.25, -.3, -.4, -.35, .1), (1.05, .1, .3, .05, .85, .85, .06, -.2, -.2, -.35, .1), (.55, .12, .2, .03, .3, .5, .02, -.3, -.1, -.3, -.1)]
    am = [[(x, y, v) for (x, y), v in zip(P, q)] for q in val]
    S = surface(size, pens, am, [(90, 330, 8), (165, 120, 38), (330, 200, 20), (520, 60, 58), (540, 350, 14), (300, 380, 10)], [(90, 330, .2), (165, 130, -.6), (330, 200, .7), (520, 60, 1.2), (540, 350, 2.), (300, 380, 1.4)], mixin=.2, medium=.3)
    print(len(S), round(time.time() - t0, 1)); S = [{**q, "p": np.c_[420 - q["p"][:, 1], q["p"][:, 0]]} for q in S]; size = (420, 594); show("t4b", S, size, boxes=[(75, 215), (240, 400), (60, 60)]); print(round(time.time() - t0, 1))
    if len(sys.argv) > 1: L.save(sys.argv[1], S, "Touches of three light pens, each with its own direction and pressure, from a hand's width down to crumbs; the dark pen went only into the cracks they left. No shape was drawn.", T, size)
