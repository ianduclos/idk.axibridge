"What the sun didn't get. Things lay on a dyed cloth; the cloth faded around them; the things are gone."
import pickle
from r18_cover_body import *
TA = pickle.loads((L18.OUT / "r18-cover/work/tauts.pkl").read_bytes())
def thing(sd, size, deg, at, flip=False):
    q = A(TA[sd]); m = (q.min(0) + q.max(0)) / 2; q = (q - m) * size / np.ptp(q, 0).max() * ([-1, 1] if flip else [1, 1]); c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg)); return max(shapely.get_parts(shapely.make_valid(Polygon(q @ A([[c, s], [-s, c]]) + at))), key=lambda g: g.area)
def shade(M, g, touch, high, sun=(1., .35), n=9):
    "How much of the light a thing kept off, if it lies on the cloth at `touch` and stands `high` mm off it at the far end."
    shapely.prepare(g); d = np.hypot(M.x - touch[0], M.y - touch[1]); h = high * np.clip(d / 260, 0, 1.4) ** 1.5; o = 0.
    for s in np.linspace(-1, 1, n): o = o + shapely.contains_xy(g, M.x + s * h * sun[0], M.y + s * h * sun[1])
    return o / n
def a(size=(594, 420), PENS=(("#D9C76A", 1.5), ("#C65F78", .7), ("#3D5A80", .7))):
    M = Mat(size, 10.); x, y = M.x, M.y; big, mv = thing(687, 560, 14, (420, 190)), thing(529, 330, -24, (190, 236)); mv2 = AF_(mv, (52, -58), .42); bar = Polygon([(66, 8), (80, 8), (214, 414), (194, 414)]); nail = thing(583, 34, 40, (330, 352))
    keep = [(big, (585, 120), 52., 1.), (mv, (300, 330), 9., .56), (mv2, (330, 60), 22., .44), (bar, (70, 12), 9., .3), (nail, (330, 352), 0., 1.)]
    dark = np.ones(M.x.shape)
    E = 1 - sum(0 for _ in ())   # light received: the two places of the moved thing share the years between them
    t1 = np.maximum.reduce([shade(M, big, *keep[0][1:3]), shade(M, nail, *keep[4][1:3])]); first = np.maximum(t1, shade(M, mv, *keep[1][1:3])); second = np.maximum(t1, shade(M, mv2, *keep[2][1:3])); b = shade(M, bar, *keep[3][1:3])
    light = .5 * (1 - first) * (1 - .8 * b) + .5 * (1 - second) * (1 - .45 * b); slub = 1 + .22 * M.noise(1.2, 3, across=60, angle=.03) + .12 * M.fract(40, 5, 3); wear = np.clip(.03 + .07 * M.fract(70, 9, 4), 0, 1)
    left = lambda life, floor: np.clip((np.exp(-(light + wear) / life) - floor) / (1 - floor), 0, 1); w1, w2, w3 = left(.3, np.exp(-1 / .3) + .08), left(.62, np.exp(-1 / .62) + .06), left(1.1, np.exp(-1 / 1.1) + .04); drift = .03 * M.noise(50, 7)
    S = lay(M.on * w1 * .95 * slub, .02 + drift, PENS[0][1], PENS[0][0], 260000, (50, 240), .05, 1); S += lay(M.on * w2 * .74 * (1 + .2 * M.noise(1.2, 13, across=60, angle=np.pi / 2)), np.pi / 2 + drift, PENS[1][1], PENS[1][0], 260000, (24, 150), .05, 2); S += lay(M.on * w3 * .8 * slub, -.03 + drift, PENS[2][1], PENS[2][0], 260000, (18, 130), .06, 3)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
def AF_(g, d, t): from shapely import affinity as Q; return Q.translate(Q.rotate(g, t, use_radians=True), *d)
if __name__ == "__main__":
    if "a" in sys.argv: S, z = a(); look("3a", S, z, [(250, 180), (90, 200), (430, 100)])
    if "keep" in sys.argv: S, z = a(); L18.save("a02-what-the-sun-did-not-get", S, "Things lay on a dyed cloth for years; one was moved halfway. The things are gone. Only what they kept the light off is left, and each dye faded at its own speed.", T8, z)
