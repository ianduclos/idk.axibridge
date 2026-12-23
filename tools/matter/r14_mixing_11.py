"""Q11: one pen, one line, never lifted. It goes to and fro across a road that loops; where the road turns or comes back the same ink lies deeper and is another colour."""
from r14_mixing_lib import *
def never_lifted(step=6.1):
    road = smooth([(95, 330), (110, 170), (230, 95), (350, 170), (330, 300), (200, 310), (215, 180), (380, 110), (500, 190), (470, 320)], False); L = np.r_[0, np.cumsum(np.hypot(*np.diff(road, axis=0).T))]; g = np.gradient(road, axis=0); g = nd.gaussian_filter1d(g, 60, axis=0, mode="nearest"); g /= np.hypot(*g.T)[:, None]; N = np.c_[-g[:, 1], g[:, 0]]
    s = np.linspace(0, L[-1], int(L[-1] / step * 260)); ph = np.pi * s / step; amp = 62 + 16 * np.sin(s / 95.) ; tri = np.arcsin(.995 * np.sin(ph)) / (np.pi / 2) ; i = np.interp(s, L, np.arange(len(L)))
    at1 = lambda M: np.c_[np.interp(i, np.arange(len(M)), M[:, 0]), np.interp(i, np.arange(len(M)), M[:, 1])]
    lean = 14 * tri                                              # the to and fro is not square to the road
    return pen([at1(road) + at1(N) * (amp * tri)[:, None] + at1(g) * lean[:, None]], "o200", 5.)
def coil():
    "One pale pen, one line. It coils along a road; where the coils crowd at their edges the same ink goes from peach to scarlet."
    road = smooth([(125, 250), (150, 160), (260, 130), (330, 220), (400, 285), (480, 235), (455, 150)], False); L = np.r_[0, np.cumsum(np.hypot(*np.diff(road, axis=0).T))]; s = np.linspace(0, L[-1], 60000); t = s / L[-1]
    c = np.c_[np.interp(s, L, road[:, 0]), np.interp(s, L, road[:, 1])]; a = 2 * np.pi * s / 13.5; tilt = -.5 + 2.2 * t; R1, R2 = 96 - 26 * np.sin(5 * t), 44 + 34 * np.sin(4.1 * t + .6)
    u, v = R1 * np.cos(a), R2 * np.sin(a); return pen([c + np.c_[u * np.cos(tilt) - v * np.sin(tilt), u * np.sin(tilt) + v * np.cos(tilt)]], "o200", 5.)
