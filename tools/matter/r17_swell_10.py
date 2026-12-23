"From ruled stripe to hand."
from r17_swell_lib import *
def blend(p, straight, k): return straight * (1 - k) + p * k
def go(nm, P, W_, n, x0, size, ang, pitch, w, B, power=2., boxes=()):
    p = P; s = np.linspace(0, 1, len(p)); G = []
    for i in range(n):
        k = (i / (n - 1)) ** power; x = x0[0] + (x0[1] - x0[0]) * (i / (n - 1)) ** 1.15; st = np.c_[np.full(len(p), x), np.linspace(-20, size[1] + 20, len(p))]; q = calm(p, 90 * (1 - i / (n - 1)) + 1); q = st + (q - np.c_[np.full(len(p), x0[1]), st[:, 1]]) * k; r = 1.1 * (1 - k) + W_ * k; G.append(body(q, np.maximum(r, .3)) if i < n - 1 else (q, r))
    q, r = G.pop(); right = side_(q, [(900, size[1] + 20), (900, -20)]); S = outside(rows(B, pitch, w, INK, ang), unary_union(G + [body(q, r), right])); show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    p, a, b = curve([(400, -20, .6), (432, 60, .8), (420, 130, 9), (352, 190, 26), (330, 262, 30), (392, 316, 12), (470, 336, 1), (468, 390, .6), (420, 440, .6)])
    go("q10a", p, a, 13, (40, 400), L.A2, -.06, .72, .5, (12, 12, 570, 396), 2.2, [(300, 150, 90, 90), (380, 280, 90, 90)])
