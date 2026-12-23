"""Bars of 5 mm that go to hair where one limb crosses them. The hair is dragged out along the limb, past the last bar, and lets go."""
from r17_rib_kit import *
from scipy.spatial import cKDTree
rng = np.random.default_rng(4)
P, r, b = limb([(-20, 96, 8), (40, 86, 13), (112, 104, 30), (176, 178, 52), (240, 262, 60), (320, 292, 42), (402, 268, 24), (466, 204, 15), (504, 134, 9), (492, 82, 5), (456, 80, 3), (450, 108, 1.5)])
t = np.gradient(P, axis=0); t /= np.hypot(*t.T)[:, None]; N = np.c_[t[:, 1], -t[:, 0]]; s = along(P); top = P + N * r[:, None]
S = []; pitch = 5.7; n = 9; X = np.arange(30, 352, pitch); locks = []; STAY = 41
for i, x in enumerate(X):
    I = spans(b, 0, x) if i != STAY else []; y1 = 408
    e = [12] + [v for ab in I for v in ab] + [y1]
    for a, z in zip(e[::2], e[1::2]):
        if z - a > 6: S.append(seg(0, x, a + 2.5, z - 2.5, 5., INK))
    far = 90 + 190 * rng.beta(1.2, 2.2) + (260 if i in (25, 29, 33, 37, 44, 52) else 0) + 1.0 * max(0, i - 40) ** 1.6
    if i != STAY: locks.append((x, far, i))
done = []; L0 = 390.
def hair(x, far, o):
    k = np.argmax(top[:, 0] >= x + o); ds = np.linspace(0, 1, 500) ** 2 * far * (1 - .05 * abs(o)); f = (ds / L0) ** .64; ss = s[k] + ds
    q = ss < s[-1] - 78 - 9 * abs(o); ss = ss[q]; f = f[q]; v = 1 - 2 * f; R = np.interp(ss, s, r); c = np.c_[np.interp(ss, s, P[:, 0]), np.interp(ss, s, P[:, 1])]; m = np.c_[np.interp(ss, s, N[:, 0]), np.interp(ss, s, N[:, 1])]
    p = c + m * (v * R)[:, None]; p = res(p, .35); g = along(p); k = ease(g / 24)[:, None]; w0 = np.c_[np.full(len(p), x + o), p[0, 1] - 1.5 + g]
    return p * k + w0 * (1 - k)
for lev in ([4], [0, 8], [2, 6], [1, 3, 5, 7]):
    for x, far, i in locks:
        new = []
        for j in lev:
            p = hair(x, far * (1 if j == 4 else rng.uniform(.7, .97)), (j - 4) * .55)
            q = np.nonzero(p[:, 0] > X[STAY] - 2.75)[0] if i < STAY and not (j == 4 and i % 4 == 1) else []
            if len(q): p = p[:q[0]]
            if i > STAY and (p[:, 0] < X[STAY] + 2.6).any(): continue
            if done and len(p):
                d = tree.query(p)[0]; bad = np.nonzero(d[6:] < .34)[0]
                if len(bad): p = p[:bad[0] + 6]
            if len(p) > 8: new.append(p); S.append(line(p, .3, INK))
        done += new
        tree = cKDTree(np.vstack(done)) if new else tree
S.append(dict(p=A([(521., 104.), (497., 47.)]), w=5., c=INK))
S = L.crop(S, (9, 9, 576, 402))
if sys.argv[1] == 'save': L.save('a01-one-bar-stays', S, 'A limb is dragged through 5 mm bars and pulls them out as hair; one bar will not be cut and the hair is caught on it; one piece is carried off.', T)
else: show(sys.argv[1], S, T, boxes=[(215, 195, 90, 90), (420, 60, 100, 80)])
