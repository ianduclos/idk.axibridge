"""Q3: same lines, same ink everywhere; only the register changes. Where three inks fall on each other: dark lines and bare paper. Where they miss: closed bright colour."""
from r14_mixing_lib import *
def register(seed=4, w=1.5):
    pitch = 3 * (w * 1.04 + .06); shared = field(scale=170, seed=seed) * 14; S = []; X, Y = mesh()
    for i, (c, a) in enumerate((("y200", .9), ("m300", .8), ("c400", 1.))):
        own = field(scale=230, seed=seed * 10 + i) * pitch * a; S += pen(cut(rows(pitch, 62, lambda q: at(shared, q) + at(own, q)), None, edge=16), c, w)
    return S
def steps(f, soft=.12):
    "A field that rests on whole numbers and hurries between them."
    k = np.floor(f); t = np.clip((f - k - .5) / soft / 2 + .5, 0, 1); return k + t * t * (3 - 2 * t)
def shunted(seed=2, w=3.):
    "Each pen rests on one of three tracks and changes track at its own places."
    pitch = 3 * (w * 1.04 + .06); shared = field(scale=260, seed=seed) * 16; S = []
    for i, (c, a) in enumerate((("y200", 1.), ("m300", 1.1), ("b400", .9))):
        own = steps(field(scale=150, seed=seed * 10 + i) * a) * pitch / 3; S += pen(cut(rows(pitch, 78, lambda q: at(shared, q) + at(own, q)), None, edge=18), c, w)
    return S
if __name__ == "__main__": keep("a02-three-tracks", shunted(), "The same lines three times. Each pen rests on one of three tracks and changes at its own places: together they are dark and leave paper, apart they close it.", boxes=[(200, 140, 140, 100)])
