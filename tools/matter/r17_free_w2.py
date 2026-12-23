from r17_free_w1 import *
from scipy.interpolate import PchipInterpolator as PC
def hang(tops, pitch, tight, reach, bends, lens, rng, pen, c, top=(210, 24), tip=150., N=900, jitter=.18, power=.62, only=None):
    "bends: per bundle, [(mm along, degrees)]: the heading of its middle. Down is 0, right is positive."
    x = np.arange(0, N, 1.); Y = wet(tops, pitch, tight, reach, rng, x, jitter, power); e = np.r_[0, np.cumsum(tops)]; S = []
    for b, (a, z) in enumerate(zip(e[:-1], e[1:])):
        th = np.radians(gaussian_filter1d(PC(*A(bends[b], float).T)(np.clip(x, 0, bends[b][-1][0])), 14)); mid = (Y[a][0] + Y[z - 1][0]) / 2
        cx = top[0] + mid + np.cumsum(np.sin(th)); cy = top[1] + np.cumsum(np.cos(th)); m = (z - a - 1) / 2
        for i in range(a, z):
            o = Y[i] - mid; p = np.c_[cx + o * np.cos(th), cy - o * np.sin(th)]; u = abs(i - a - m) / max(m, 1); L_ = lens[b] - tip * min(1, (z - a) / 60) ** .5 * (u ** 1.5 * .9 + rng.beta(1, 5) * .35); S.append(dict(p=p[:int(L_)], w=pen, c=c, b=b))
    return S
if __name__ == "__main__":
    rng = np.random.default_rng(11)
    tops = [13, 128, 34, 6, 41]
    bends = [[(0, 0), (120, 0), (260, 10), (420, -14)], [(0, 0), (140, 2), (300, 30), (430, 12), (520, -40), (640, -120), (720, -170)], [(0, 0), (150, -4), (300, -26), (430, -8), (540, 30)], [(0, 0), (200, 4), (330, -22), (460, -60)], [(0, 0), (130, -3), (280, -30), (420, -44), (560, -10)]]
    S = hang(tops, 1.62, .36, 330, bends, [360, 700, 470, 420, 500], rng, .4, "#17150F")
    P = np.vstack([s["p"] for s in S]); print(P.min(0), P.max(0))
    S = [{k: v for k, v in s.items() if k != "b"} for s in S]
    print(show("w2", crop(S, (12, 12, 396, 570)), T, size=(420, 594), boxes=[(150, 200, 90, 80), (180, 380, 90, 80)]))
