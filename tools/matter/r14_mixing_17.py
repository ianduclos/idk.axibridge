"""Q17: do thin lines still mix? Three sheaves of 0.7 mm lines leave three places packed tight, colour on colour, and open as they go until only the crossings are left."""
from r14_mixing_lib import *
V = (420, 594)
def sheaves():
    r = np.random.default_rng(4); S = []
    for c, (x, y), a0, spread, n, L, bow in (("m400", (70, 70), 62, 34, 92, 470, -26), ("y400", (345, 110), 112, 30, 86, 430, 34), ("b400", (215, 560), -84, 27, 80, 455, 20)):
        t = np.linspace(0, 1, 900)
        for i in range(n):
            u = i / (n - 1) - .5; a = np.radians(a0 + u * spread + np.degrees(0)); k = np.radians(bow) * (1 + .5 * u); h = np.radians(a0) + 0.; side = A([-np.sin(h), np.cos(h)]); start = A([x, y]) + side * u * n * .78
            ang = h + (a - h) * np.clip(t * 2.2, 0, 1) + k * t ** 1.5; ln = L * (.72 + .28 * np.cos(u * 5.5)) + r.normal(0, 13); d = np.c_[np.cos(ang), np.sin(ang)] * ln / 900
            S += pen(cut([start + np.cumsum(d, 0) - d[0]], None, edge=14, size=V), c, .7)
    return S
if __name__ == "__main__": keep("a16-three-sheaves-open", sheaves(), sheaves.__doc__ or "Three sheaves of thin lines start packed and open as they go: closed colour first, then only crossings.", V, boxes=[(150, 200, 140, 100)])
