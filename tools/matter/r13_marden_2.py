"""Painting out: what a hand can and cannot take back; corrections for lines that were never there; a river denying its old beds."""
from r13_marden_lib import *
from r4_free_lib import river
from loose_body import bvh, rel
def cross(p, a, c): return (p[..., 0] - c[0]) * -np.sin(a) + (p[..., 1] - c[1]) * np.cos(a)
def n02_only_its_own_way():
    "Beams in three directions, painted out by hands that each work in one of the three. A hand can only take back what runs its own way."
    W, H = 700, 520; r = np.random.default_rng(8); D = np.radians([4, 58, 101]); beams = []
    for k, a in enumerate(D):
        for _ in range([9, 8, 10][k]):
            c = A([r.uniform(0, W), r.uniform(0, H)]); L = r.uniform(260, 1100); d = A([np.cos(a), np.sin(a)]); beams.append((k, res([c - d * L / 2, c + d * L / 2], 1.)))
    s = [dict(p=p[(p[:, 0] > 0) & (p[:, 0] < W) & (p[:, 1] > 0) & (p[:, 1] < H)], w=2.4, c=INK) for _, p in beams]; s = [q for q in s if len(q["p"]) > 20]; T = Tone(W, H).ink(s)
    q = np.dstack(np.meshgrid(np.arange(W) + .5, np.arange(H) + .5)); a1, a2, a3 = cross(q, D[2] - .2, (270, 260)), cross(q, D[0] + .25, (350, 300)), cross(q, D[1], (560, 200))
    who = np.where(a1 > 0, np.where(a2 > 0, 1, 0), np.where(a3 > 0, 2, np.where(a2 > 60, 0, 3))); o = []
    for k in range(3): o += T.cover(arm(W, H, .42, r, long=(90, 330), turn=D[k] - np.pi / 2, lean=.025), np.where(who == k, .74, 0), k=1)
    return s + o, (W, H)
def roost(which=0, km=12., W=760, H=520, turn=0., gap=1.2, at=None):
    "A stork's daily flights round where it sleeps, cut into legs that reach the sheet's scale. km: half the width of the sheet."
    b = sorted(birds("stork"), key=lambda p: -len(p))[which]; h, x, y = np.histogram2d(b[:, 0], b[:, 1], 300); i, j = np.unravel_index(h.argmax(), h.shape); c = A([x[i], y[j]]) if at is None else A(at)
    k = W / 2 / km; q = (b - c) @ A([[np.cos(turn), np.sin(turn)], [-np.sin(turn), np.cos(turn)]]) * k + [W / 2, H / 2]; keep_ = [q[0]]
    for v in q[1:]:
        if np.hypot(*(v - keep_[-1])) > gap: keep_.append(v)
    q = A(keep_); m = (q[:, 0] > -W) & (q[:, 0] < 2 * W) & (q[:, 1] > -H) & (q[:, 1] < 2 * H); e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); return [q[a:b] for a, b in zip(e[::2], e[1::2]) if b - a > 2]
def n04_for_lines_never_drawn():
    "A stork's flights, painted out. On the left the flights are there and nearly vanish; to the right they slip away from their correction; and every third flight was never drawn, but is corrected all the same."
    W, H = 760, 520; r = np.random.default_rng(5); L = roost(0, 9., W, H, .5, 9.); P = [p[a:a + 26] for p in L for a in range(0, len(p) - 1, 25)]; P = [res(p, .5) for p in P if len(p) > 1]; r.shuffle(P); P = P[:46]; print(len(P))
    slip = lambda p: p + ease((p[:, :1] - W * .25) / (W * .6)) * A([[5.5, -7.]]); inn = lambda s: keep(s, lambda q: (q[:, 0] > 0) & (q[:, 0] < W) & (q[:, 1] > 0) & (q[:, 1] < H))
    ph = Tone(W, H).ink(inn([dict(p=p, w=2., c=INK) for p in P])); s = inn([dict(p=slip(p), w=2., c=INK) for i, p in enumerate(P) if i % 3])
    s = limit(s, W, H); print(passes(s, W, H)); return s + ph.cover(arm(W, H, .4, r, long=(60, 240), turn=.35, lean=.05), .68, k=1), (W, H)
def n03_the_river_denies_it():
    "One river in eight years, every bed drawn with the same pen. All but the last were painted out, by strokes that follow the bed they deny. It is darkest where the river changed its mind most."
    W, H = 760, 540; r = np.random.default_rng(6); R = river("Watut_River"); yr = sorted(R); a = np.radians(33); P = [smooth(res(R[y], 30.), 3) @ A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]) for y in yr]; m = np.vstack(P); c = m.mean(0); v = np.linalg.eigh(np.cov((m - c).T))[1][:, ::-1]; v[:, 1] *= np.sign(np.linalg.det(v)); P = [(p - c) @ v for p in P]; k = 1.75 * W / np.ptp(np.vstack(P)[:, 0]); P = [p * k @ A([[np.cos(.3), np.sin(.3)], [-np.sin(.3), np.cos(.3)]]) + [W * .28, H * .42] for p in P]
    P = [p[(p[:, 0] < W + 40) & (p[:, 0] > -40) & (p[:, 1] < H + 90) & (p[:, 1] > -90)] for p in P]; P = [res(q, .5) for q in P if len(q) > 5]; print(yr, len(P), [np.round(np.r_[p.min(0), p.max(0)]) for p in P][:2])
    old_, last = P[:-1], P[-1]; s = [dict(p=p, w=1.4, c=INK) for p in old_]; T = Tone(W, H).ink(s); w = Wire([res(p, 1.) for p in old_], 1.); q = np.dstack(np.meshgrid(np.arange(W) + .5, np.arange(H) + .5)).reshape(-1, 2)
    want = .74 * ease(1 - (w.near(q)[0].reshape(H, W) - 7) / 26); want[Wire([res(last, 1.)], 1.).near(q)[0].reshape(H, W) < 3.4] = 0; st = []
    for _ in range(6):
        for p in old_:
            g = res(p, 1.); f = r.integers(0, 60)
            for m in [g[i:i + 110] for i in range(f, len(g), 90)]:
                for e in np.arange(-34, 34, 1.7):
                    if len(m) > 40: st.append(smooth(shift_(m, e + r.normal(0, .8)), 5)[r.integers(0, 12):len(m) - r.integers(0, 12)])
    r.shuffle(st); print(len(st)); o = T.cover(st, want, k=1); return s + o + [dict(p=last, w=2.4, c=RED)], (W, H)
def shift_(q, a): t = np.gradient(q, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; return q + np.c_[-t[:, 1], t[:, 0]] * a
if __name__ == "__main__": run(globals())
