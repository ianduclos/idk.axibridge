"Paper covers nearly everything. Three cuts in it show one drawing that goes on below."
from r17_cover_lib import *
from r17_cover_6 import combed
def a(C=("#D3B4BE", "#C9502E", "#26313F"), seed=4):
    r = np.random.default_rng(seed); S = []
    def cut(p0, p1, kn):                                         # one flank is ruled, the other swells
        a, b = A(p0, float), A(p1, float); t = np.linspace(0, 1, 900)[:, None]; q = a + (b - a) * t; u = (b - a) / np.hypot(*(b - a)); n = A([-u[1], u[0]]); return Polygon(np.vstack([q, (q - n * prof(q, kn)[:, None])[::-1]])).buffer(0), (a, u, n)
    cuts = [cut((116, 14), (176, 406), [(0, .4), (.2, 2), (.44, 20), (.62, 9), (.8, 3), (1, .3)]), cut((214, 14), (318, 406), [(0, 5), (.12, 1), (.3, 7), (.5, 40), (.64, 52), (.8, 17), (.92, 2), (1, 6)]), cut((424, 40), (512, 372), [(0, .3), (.2, 1), (.42, 16), (.56, 5), (.7, 1), (1, .3)])]
    q = curve([(-40, 330), (90, 250), (200, 210), (300, 262), (390, 250), (470, 120), (600, 60)]); K1 = [(0, 40), (.25, 26), (.5, 46), (.7, 20), (1, 40)]; limb = body(q, prof(q, K1)); upper = Polygon(np.vstack([q, [(640, -20), (-60, -20)]])).buffer(0)
    for g, (o, u, n) in cuts:
        lim = combed(q, prof(q, K1), prof(q, K1), .95, (3, 3), 2)
        for k, p in lim:
            for m in shapely.get_parts(LineString(p).intersection(g.buffer(-.5))):
                if m.length > 1.5: S.append(line(shapely.get_coordinates(m), .7, C[2]))
        ang = np.arctan2(u[1], u[0])
        for area, c, w, pt in ((g.difference(limb.buffer(.6)).intersection(upper), C[0], .7, 1.0), (g.difference(limb.buffer(.6)).difference(upper), C[1], .7, .95)): S += inside(rows((8, 8, 580, 404), pt, w, c, -.32), area)
        # shadow: strokes start at the ruled flank and let go, each on its own
        L = 400; x = 0.
        while x < L:
            p = o + u * x; y = x / L; w_ = 5 + 15 * r.beta(1.4, 3) * (1 + .5 * np.sin(x / 31)); v = -n * np.cos(.3) + u * np.sin(.3); m = LineString([p, p + v * w_]).intersection(g.buffer(-.4)); x += .95
            for z in shapely.get_parts(m):
                if z.length > .8: S.append(line(shapely.get_coordinates(z), .7, C[2]))
    return S
if __name__ == "__main__":
    if "a" in sys.argv: go("11a", a(), L.A2, [(260, 170, 130, 100), (110, 130, 130, 100)])
    if "keep" in sys.argv: __import__("r14_lib").save("a07-three-cuts-in-the-paper", a(), "Paper covers nearly everything. Three long cuts, one flank ruled and one swelling, show one drawing that goes on below; the paper's shadow lets go stroke by stroke.", T)
