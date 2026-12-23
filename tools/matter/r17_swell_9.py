"Rows that part. Nothing is cut."
from r17_swell_lib import *
def go(nm, ax, l, r, Ll, Lr, pitch, w, n0, n1, size=UP, boxes=()):
    "ax: y -> x of the line, l/r: openings left and right of it at y, Ll/Lr: how far the push is felt."
    y = np.arange(9.5, size[1] - 9.5, .5); S = []
    for k in range(n0, n1):
        u = (k + .5) * pitch; far = abs(u); o, La = (l(y), Ll) if u < 0 else (r(y), Lr); d = far + o * np.exp(-far / La)
        x = ax(y) * np.exp(-(far / 260) ** 2) + size[0] / 2 * (1 - np.exp(-(far / 260) ** 2)) + np.sign(u) * d; S.append(line(np.c_[x, y], w, INK))
    S = L.crop(S, (9, 9, size[0] - 18, size[1] - 18)); show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    f = lambda Y, V: PchipInterpolator(Y, V); g = lambda Y, V: CubicSpline(Y, V)
    ax = g([0, 100, 210, 330, 440, 520, 594], [250, 262, 232, 176, 186, 236, 262])
    l = f([0, 120, 200, 300, 370, 430, 480, 594], [0, 0, 1, 12, 34, 20, 1, 0]); r = f([0, 60, 180, 260, 340, 410, 450, 594], [0, 0, 6, 52, 70, 26, 0, 0])
    go("q9a", ax, l, r, 26, 170, 1.05, .5, -330, 330, boxes=[(130, 300, 90, 90), (200, 430, 90, 90)])
