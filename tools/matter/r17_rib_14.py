"""Worn things pressed against each other under the paper, rubbed by four pens that reach to different depths: ridges, slopes and hollows of one surface get different mixtures."""
from r17_rib_rub import *
G = Field(seed=3); disc = lambda x, y, r: shapely.Point(x, y).buffer(r, quad_segs=64); P_ = shapely.Polygon
wood = disc(206, 306, 252).difference(disc(66, 56, 190)).intersection(P_([(-60, -60), (338, -60), (322, 210), (262, 500), (-60, 500)]))
stone = disc(446, 128, 158).intersection(P_([(250, -60), (560, -60), (640, 300), (560, 268), (240, 200)])).difference(wood.buffer(2.2))
hide = P_([(316, 216), (640, 306), (640, 500), (250, 500)]).difference(disc(452, 486, 122)).difference(wood.buffer(3)).difference(stone.buffer(2))
def piece(g, top, tex, amp, seed, lo=.6, hi=60.):
    d = G.mask(g.buffer(-1.5).buffer(1.5)); w = lo + (hi - lo) * ease(.36 + .75 * G.smooth(130, seed)) ** 2; return np.where(d > 0, top * ease(d / w) ** .7 + amp * tex * ease(d / 1.2), 0)
GR = -.62
H = piece(wood, 2.6, fibres(G, GR, 3, period=5.2, bend=34, knots=[(196, 236, 26)]), 1.6, 5) + piece(stone, 2.8, pits(G, 4, n=7000, hi=9, lo=1.), 1.5, 6) + piece(hide, 1.9, creases(G, 5, size=46), 4.6, 7)
H = H + .16 * G.smooth(1.6, 8) + .2 * G.smooth(6, 9); K = .62 * drape(H, 1.9, 3.4, G) + .46 * drape(gaussian_filter(H, 2), 3.6, 30, G); solidm = np.maximum.reduce([G.mask(g) for g in (wood, stone, hide)]) > .4; K = np.where(solidm, K, .23 + .05 * G.smooth(14, 12) + .045 * G.smooth(1.6, 13))
rim = np.minimum.reduce([G.x, G.y, 594 - G.x, 420 - G.y]) - 9; K = K * np.clip((rim + 7 * G.smooth(26, 61) + 9 * G.smooth(120, 62) + 6) / 14, 0, 1)      # the hand doesn't reach the edge of the table evenly
def level(v, seed, sway, tilt=(0, 0)):
    g = np.clip(v + sway * np.tanh(G.smooth(150, seed)) + tilt[0] * (G.x - 297) / 594 + tilt[1] * (G.y - 210) / 420, 0, 1); return lambda p: G.at(g, p)
inwood = G.mask(wood) > -3; inhide = G.mask(hide) > -2
def flow(seed, base, sway):
    g = np.where(inwood, GR + .25 * sway * G.smooth(60, seed), base + sway * G.smooth(110, seed + 1)); g = np.where(inhide, .32 + 1.15 * np.tanh(G.smooth(120, 77)) + .16 * (seed - 34), g); return lambda p: G.at(g, p)
S  = rub(G, K, 1., "#D9A35B", level(.80, 21, .08), 210, 1, flow(31, .5, .8), long=(30, 70), rows=(14, 30), spread=.2, least=2.)
S += rub(G, K, .7, "#B8504A", level(.60, 22, .16, (.42, -.2)), 260, 2, flow(33, -.7, .9), spread=.2, least=1.6)
S += rub(G, K, .5, "#3F6C78", level(.50, 23, .18, (-.55, .35)), 330, 3, flow(35, 1.7, .9), spread=.2, least=1.4)
S += rub(G, K, .4, "#2A1C22", level(.36, 24, .13, (.1, .15)), 330, 4, flow(37, .2, 1.), long=(18, 46), rows=(16, 40), spread=.2, least=1.2)
S = L.crop(S, (9, 9, 576, 402))
if __name__ == "__main__": show(sys.argv[1], S, T); close(sys.argv[1], S, [(150, 190), (290, 170), (420, 60), (330, 300)])
