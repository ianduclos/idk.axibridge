"""probes B: something thrown, only its corners' ways"""
from volume_tumble import *
Z = (300, 218); V = (218, 300)
def corners(cor, O, which, size, w=.35, h=True, cam_=(.5, .3), hk={}):
    C = [resample(cam(trace(O, cor[i]), *cam_, about=(size[0]/2, size[1]/2, 0))) for i in which]
    ok = halo(C, size, **hk) if h else [np.ones(len(c), bool) for c in C]
    ws = w if isinstance(w, (list, tuple)) else [w]*len(C)
    return [{"p": q, "w": ww} for c, o, ww in zip(C, ok, ws) for q in runs(c[:, :2], o & inside(c, size))]
r = np.random.default_rng(1); c, O = run(r, (38, 24, 9), (60, 40, 0), (90, 0, 20), n=1200)
out("b01-suitcase-8-corners", corners(c, O, range(8), Z), Z, 1)
out("b02-suitcase-1-corner", corners(c, O, [3], Z, .5), Z, 1)
r = np.random.default_rng(2); c, O = run(r, (30, 20, 12), (30, 20, 0), (60, 0, 10), n=1500, kind=1, prm=(70, 48, 34, 60, 5), wall=(-50, 330, -60, 60))
out("b03-stairs", corners(c, O, range(8), Z), Z, 2)
# floating, no gravity, bouncing off the paper's sides, slowly
r = np.random.default_rng(3); c, O = run(r, (60, 34, 10), (109, 150, 0), (14, 25, 3), n=2600, g=0, kind=0, prm=(290, 0, 1, 1, 0), wall=(10, 208, -80, 80), w=(.8, 1.7, .5))
out("b04-weightless", corners(c, O, [0, 3, 5], V, .4), V, 3)
# 5 a whole face of points: nine
r = np.random.default_rng(5); g = np.array([[a, b, 9] for a in np.linspace(-38, 38, 5) for b in np.linspace(-24, 24, 4)]); c, O = run(r, (38, 24, 9), (70, 30, 0), (120, 0, 0), n=420)
out("b05-face-short", corners(g, O, range(20), Z), Z, 5)
# 6 heavy lopsided wobble to rest: the settling
r = np.random.default_rng(6); c, O = run(r, (70, 40, 4), (150, 90, 0), (0, 0, 0), n=1500, w=(5, 1, 2), damp=1.5, mu=.1)
out("b06-settling", corners(c, O, range(8), Z, .3), Z, 6)
