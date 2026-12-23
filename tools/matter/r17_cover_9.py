"A veil with no ink of its own: under it every heavy stroke is only a hair."
from r17_cover_lib import *
from r17_cover_6 import combed, normal
from r14_lib import crop
def a(K="#15110F", seed=5):
    F = rect(14, 14, 580, 406); r = np.random.default_rng(seed); S = []
    q = curve([(-60, 420), (40, 300), (150, 190), (290, 150), (400, 220), (470, 330), (560, 350), (680, 250)]); kl = [(0, 90), (.25, 76), (.45, 100), (.62, 34), (.75, 44), (1, 90)]; kr = [(0, 40), (.2, 62), (.42, 88), (.6, 70), (.75, 24), (1, 40)]
    cut = curve([(216, -20), (150, 60), (176, 160), (260, 236), (250, 330), (300, 440)]); veil = Polygon(np.vstack([cut, [(900, 440), (900, -20)]])).buffer(0)
    for k, p in combed(q, prof(q, kl), prof(q, kr), 3.1, (5, 5), 3):
        end = 330 + 120 * vd(k) + 60 * np.sin(k * .21)            # where the heavy pen comes back
        hid = shapely.contains_xy(veil, *p.T) & (p[:, 0] < end); e = np.flatnonzero(np.diff(np.r_[-1, hid.astype(int), -1]))
        for i, j in zip(e[:-1], e[1:]):
            if j - i < 6: continue
            for m in shapely.get_parts(LineString(p[i:j]).intersection(F)):
                if m.length > 3: S.append(line(shapely.get_coordinates(m), .3 if hid[i + 2] else 2., K))
    return S
def vd(k): return (k * .6180339887) % 1
if __name__ == "__main__":
    if "a" in sys.argv: go("9a", a(), L.A2, [(170, 120, 130, 100), (360, 200, 130, 100)])
def b(K="#15110F", pitch=3.05, W=2., seed=5):
    "Strict heavy stripes. Where they think they are covered they become hairs, let go of their places and crowd together."
    r = np.random.default_rng(seed); S = []; ys = np.arange(16, 578.1, .5)
    veil = blob([(120, 70), (232, 44), (330, 110), (322, 210), (262, 292), (300, 392), (290, 486), (180, 528), (96, 458), (118, 350), (72, 250), (62, 150)]); shapely.prepare(veil); E = veil.exterior
    c = curve([(196, 20), (226, 100), (270, 170), (196, 262), (170, 330), (214, 410), (190, 500), (196, 590)]); xc = np.interp(ys, c[:, 1], c[:, 0]); R = np.interp(ys, *A([(16, 10), (110, 14), (178, 58), (250, 30), (318, 9), (408, 40), (500, 12), (580, 10)]).T); R = gaussian_filter1d(R, 40)
    for k, x in enumerate(np.arange(18, 404, pitch)):
        u = x - xc; d = gaussian_filter1d(ease(np.clip(shapely.distance(shapely.points(np.c_[np.full(len(ys), x), ys]), E), 0, 38) / 38) * shapely.contains_xy(veil, x, ys), 8); a_ = .93 * d
        X = xc + u * (1 - a_ * np.exp(-(u / (R * 1.5)) ** 2)); p = np.c_[X, ys]; hid = shapely.contains_xy(veil, x, ys)
        e = np.flatnonzero(np.diff(np.r_[-1, hid.astype(int), -1]))
        for i, j in zip(e[:-1], e[1:]):
            if hid[i]: i0 = i; j0 = j; S.append(line(p[i:j], .3, K)); continue
            g = int(abs(r.normal(0, 1)) * 0); S.append(line(p[i:j], W, K))
        top = [i for i in e[:-1] if hid[i]]                       # at the lower side the heavy pen is back too early, each stroke at its own moment
        for i, j in zip(e[:-1], e[1:]):
            if hid[i] and j < len(ys): b = int((1 - vd(k)) ** 3 * 70 / .5); b = min(b, j - i - 4); S.append(line(p[j - b - 1:j + 1], W, K)) if b > 2 else None
    return S
if __name__ == "__main__" and "b" in sys.argv: go("9b", b(), (420, 594), [(200, 140, 110, 90), (90, 440, 110, 90)])
def c(K="#15110F", pitch=3.05, W=2.):
    "The same thought, the veil comes in from the right and leaves below as a slit."
    S = []; ys = np.arange(16, 578.1, .5); up = curve([(470, 30), (380, 34), (262, 72), (150, 96), (62, 178), (52, 286), (112, 372), (128, 452), (104, 530), (112, 600)]); lo = curve([(470, 250), (390, 262), (300, 232), (214, 262), (172, 330), (158, 400), (141, 460), (120, 530), (122, 600)])
    veil = Polygon(np.vstack([up, lo[::-1]])).buffer(0); shapely.prepare(veil); E = veil.boundary
    cc = curve([(400, 40), (372, 90), (262, 130), (150, 178), (104, 262), (142, 346), (143, 430), (116, 520), (117, 600)]); xc = np.interp(ys, cc[:, 1], cc[:, 0]); R = gaussian_filter1d(np.interp(ys, [16, 70, 140, 200, 262, 330, 430, 600], [20, 34, 70, 46, 24, 52, 8, 4]), 40)
    for k, x in enumerate(np.arange(18, 404, pitch)):
        P = shapely.points(np.c_[np.full(len(ys), x), ys]); hid = shapely.contains_xy(veil, x, ys); u = x - xc
        d = gaussian_filter1d(ease(np.clip(shapely.distance(P, E), 0, 34) / 34) * hid, 8); X = xc + u * (1 - .94 * d * np.exp(-(u / (R * 1.5)) ** 2)); p = np.c_[X, ys]; h = hid.copy(); e = np.flatnonzero(np.diff(np.r_[-1, hid.astype(int), -1]))
        for i, j in zip(e[:-1], e[1:]):
            if hid[i] and j < len(ys): h[j - min(int((1 - vd(k)) ** 3.2 * 150), max(0, j - i - 12)):j] = False
        e = np.flatnonzero(np.diff(np.r_[-1, h.astype(int), -1]))
        for i, j in zip(e[:-1], e[1:]):
            if j - i > 3: S.append(line(p[i:min(j + 1, len(ys))], .3 if h[i] else W, K))
    return S
if __name__ == "__main__" and "c" in sys.argv: go("9c", c(), (420, 594), [(100, 150, 110, 90), (90, 320, 110, 90)])
if __name__ == "__main__" and "keep" in sys.argv: __import__("r14_lib").save("a05-heavy-until-nobody-looks", c(), "Strict heavy strokes. Under a veil that has no ink of its own they become hairs, let go of their places and crowd into one line; on the way out the heavy pen comes back too early, each stroke at its own moment.", T, (420, 594))
