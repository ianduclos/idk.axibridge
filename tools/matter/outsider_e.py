"""E: a ribbon along a space curve, unrolled flat triangle by triangle (exact for the folded strip)."""
from outsider_lib import *
def unroll(Lr, Rr):
    """rails (n,3) -> flat rails (n,2). zigzag triangle strip, each triangle laid by its side lengths"""
    def third(a, b, da, db, side):
        d = np.linalg.norm(b - a); x = (da ** 2 - db ** 2 + d ** 2) / (2 * d); h = np.sqrt(max(da ** 2 - x ** 2, 0))
        e = (b - a) / d; return a + e * x + side * h * np.array([-e[1], e[0]])
    n = len(Lr); l = np.zeros((n, 2)); r = np.zeros((n, 2)); r[0] = [np.linalg.norm(Rr[0] - Lr[0]), 0]
    for i in range(n - 1):
        l[i + 1] = third(l[i], r[i], np.linalg.norm(Lr[i + 1] - Lr[i]), np.linalg.norm(Lr[i + 1] - Rr[i]), 1)
        r[i + 1] = third(l[i + 1], r[i], np.linalg.norm(Rr[i + 1] - Lr[i + 1]), np.linalg.norm(Rr[i + 1] - Rr[i]), 1)
    return l, r
def strip(l, r, every=6):
    return [l, r] + [np.array([l[i], r[i]]) for i in range(0, len(l), every)]
def proj(P, yaw=.5, pitch=.5):
    cy, sy, cp, sp = np.cos(yaw), np.sin(yaw), np.cos(pitch), np.sin(pitch)
    return P @ (np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]))[:2].T
def sv(name, st, seed, **par): save(T, name, st, S, seed, par, pen=.3)

# e01 torus knot ribbon, the ribbon lying on the torus
u = np.linspace(0, 2 * np.pi, 900); p_, q_ = 2, 5; R0, r0 = 3, 1.2
c = np.c_[(R0 + r0 * np.cos(q_ * u)) * np.cos(p_ * u), (R0 + r0 * np.cos(q_ * u)) * np.sin(p_ * u), r0 * np.sin(q_ * u)]
tn = np.gradient(c, axis=0); tn /= np.linalg.norm(tn, axis=1)[:, None]
nr = np.c_[np.cos(q_ * u) * np.cos(p_ * u), np.cos(q_ * u) * np.sin(p_ * u), np.sin(q_ * u)]
bn = np.cross(tn, nr); w = .28
L3, R3 = c - bn * w, c + bn * w
a = [proj(x) for x in strip(L3, R3)]; l, r = unroll(L3, R3); b = strip(l, r)
sv("e01-knot-and-its-pattern", fit(a, (10, 30, 130, 190)) + fit(b, (140, 10, 292, 208)), 0)
# e02 Frenet-ish ribbon of a random space curve: the ribbon twists, pattern only
rng = np.random.default_rng(3); t = np.linspace(0, 1, 1500)
c = sum(rng.normal(size=3) / k * np.sin(2 * np.pi * (k * t[:, None] + rng.random(3))) for k in range(1, 6))
tn = np.gradient(c, axis=0); tn /= np.linalg.norm(tn, axis=1)[:, None]
a2 = np.gradient(tn, axis=0); a2 -= (a2 * tn).sum(1)[:, None] * tn; a2 /= np.linalg.norm(a2, axis=1)[:, None]
L3, R3 = c - a2 * .05, c + a2 * .05; l, r = unroll(L3, R3)
sv("e02-twisting-ribbon-flat", fit(strip(l, r, 4)), 3)
sv("e02b-twisting-ribbon-solid", fit([proj(x) for x in strip(L3, R3, 4)]), 3)
# e03 the recorded line drawn on a ball, its ribbon peeled off and laid flat
src = resample(r1("wild/a05-reads-itself", 0), n=3000); q = (src - src.mean(0)) / 150 * 1.6
for name, rad in (("e03-recorded-line-peeled-off-a-ball", 1.0), ("e04-peeled-off-a-small-ball", .45)):
    th = np.hypot(*q.T) / rad; ph = np.arctan2(q[:, 1], q[:, 0])   # azimuthal equidistant wrap
    c = rad * np.c_[np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)]
    tn = np.gradient(c, axis=0); tn /= np.linalg.norm(tn, axis=1)[:, None]; bn = np.cross(tn, c / rad)
    L3, R3 = c - bn * .012, c + bn * .012; l, r = unroll(L3, R3)
    sv(name, fit([proj(x, .3, .3) for x in [L3, R3]], (8, 50, 100, 170)) + fit([l, r], (108, 8, 294, 210)), 5, rad=rad)
