"""pushing the slit camera"""
from xray_slit import *
from xray_core import _rast
def unit(r): n = r.normal(size=3); return n / np.linalg.norm(n)
def e01(r):   # screw axis, grain on front, second grain where something lies behind
    parts = [(solid("wrench"), rrot(r), 82, r.normal(size=3) * 12), (solid("carton"), rrot(r), 78, r.normal(size=3) * 16), (solid("nothing", 6), rrot(r), 60, r.normal(size=3) * 20)]
    h = Slit(group(parts), S, lambda u: turn([1, .1, .1], u * 11 + 1.6 * np.sin(u * 8)), lambda u: (u - .5) * 230, lambda u: 109); L = despeck(h.lab(0)); o = ink1(h, deep=False); ow = h.own(0); o2 = h.own(2)
    P, Q = h.point(0), h.point(2); a, b = unit(r), unit(r); o += grain(P @ a / 2.4, np.where((L % 3 > 0), L, 0), h.px, .2); m = (o2 > 0) & (o2 != ow); return S, o + grain(Q @ b / 1.7, despeck(np.where(m, h.lab(2), 0), 7), h.px, .2)
def e02(r):   # many turns, everything drifts a little each time
    parts = [(solid("wrench"), rotm(.9, 1.1, .2), 70, [0, 8, 6]), (solid("nothing", 14), rrot(r), 48, [6, -30, 0])]; h = Slit(group(parts), S, lambda u: turn([.9 * u - .1, 1, .1 + .5 * u * u], u * 2 * np.pi * 7.5), lambda u: 4 + 20 * u, lambda u: 100 + 16 * u, lambda u: .8 + .35 * u); return S, ink1(h, (.36, .18))
def e03(r):   # three rows of one thing turning at three nearly equal speeds
    o = []
    for i in range(4):
        parts = [(solid("plug"), rotm(.4, 1.2, .5), 24, [3, 0, 2])]; h = Slit(group(parts), (300, 72), lambda u: turn([.25, 1, .1], u * 2 * np.pi * (6 + .33 * i) + i), lambda u: 0 * u + 2 + i * 2.2, lambda u: 36); q = ink1(h, (.32, .16)); o += [{**s, "p": s["p"] + [0, i * 75]} for s in q]
    return (300, 300), o
def e04(r):   # the same exposure started a little later each time
    o = []; parts = [(solid("handle"), rotm(.2, 1.4, .1), 19, [1, 0, 3]), (solid("vertebra"), rrot(r), 11, [-6, 8, 0])]; g = group(parts); n = 6
    for j in range(n):
        for i in range(n):
            k = j * n + i; h = Slit(g, (48, 48), lambda u: turn([.4, 1, .2], u * 5.2 + k * .17), lambda u: (u - .5) * (4 + k * 1.25), lambda u: 24, px=.2); o += [{**s, "p": s["p"] + [6 + i * 48, 6 + j * 48]} for s in ink1(h, (.3, .17), s=2)]
    return (300, 300), o
def timed(g, size, Rt, T, px=.45, n=220, K=6):
    """every point of the sheet has its own time T in 0..1; keep what was there then"""
    W, H = int(size[0] / px), int(size[1] / px); y, x = np.mgrid[:H, :W] * px; t = np.clip((T(x, y) * n).astype(int), 0, n - 1); L = np.zeros((H, W, K), int); Pz = np.zeros((H, W, K, 3)); C = np.zeros((H, W), int); lab = g["lab"]
    for i in range(n):
        m = t == i
        if not m.any(): continue
        R = Rt((i + .5) / n); V = g["v"] @ R.T; X = np.c_[(V[:, 0] + size[0] / 2) / px + 1e-4, (V[:, 1] + size[1] / 2) / px, V[:, 2]]; j, k = np.nonzero(m); b = (k.min(), k.max(), j.min(), j.max()); q = X[g["t"]]
        kp = (q[..., 0].max(1) >= b[0]) & (q[..., 0].min(1) <= b[1]) & (q[..., 1].max(1) >= b[2]) & (q[..., 1].min(1) <= b[3]); idx = np.flatnonzero(kp)
        if not len(idx): continue
        Xo = X - [b[0], b[2], 0]; Z, G, c = _rast(Xo, g["t"][idx], g["fn"][idx], b[1] - b[0] + 1, b[3] - b[2] + 1, K); a = (j - b[2], k - b[0]); gg = G[a]; L[j, k] = np.where(gg >= 0, lab[idx[gg]], 0); C[j, k] = c[a]
        P = np.stack([np.broadcast_to((k * px - size[0] / 2)[:, None], gg.shape), np.broadcast_to((j * px - size[1] / 2)[:, None], gg.shape), Z[a]], -1); Pz[j, k] = P @ R
    class A: pass
    h = A(); h.px, h.size = px, size; h.lab = lambda n: L[..., n]; h.C = C; h.point = lambda n: Pz[..., n, :]; return h
def e05(r):   # the middle is older than the rim
    parts = [(solid("carton"), rrot(r), 95, r.normal(size=3) * 10), (solid("elbow"), rrot(r), 70, r.normal(size=3) * 20)]; h = timed(group(parts), (260, 260), lambda u: turn([.5, 1, .3], u * 3.6), lambda x, y: np.hypot(x - 130, y - 130) / 184); return h.size, ink1(h, s=3)
def e06(r):   # time in rolling folds
    parts = [(solid("gear"), rrot(r), 100, r.normal(size=3) * 10), (solid("handle"), rrot(r), 85, r.normal(size=3) * 20)]; h = timed(group(parts), S, lambda u: turn([.3, 1, .5], u * 2.6), lambda x, y: .5 + .28 * np.sin(x / 31 + y / 70) + .2 * np.sin(y / 24 - x / 90)); return h.size, ink1(h, s=3)
def e07(r):   # layered grains only; no outline at all
    parts = [(solid("bottle"), rrot(r), 78, r.normal(size=3) * 14), (solid("wrench"), rrot(r), 88, r.normal(size=3) * 14)]; h = Slit(group(parts), S, lambda u: turn([.2, 1, .2], u * 8.5), lambda u: (u - .5) * 120, lambda u: 109); o = []
    for d, g in ((0, 2.2), (1, 3.1), (2, 1.7)): o += grain(h.point(d) @ unit(r) / g, despeck(h.lab(d)), h.px, .22)
    return S, o
def pair(r, names, sd):
    h = shot(r, names, turns=1.2, travel=.4, k=(58, 80), spread=(12, 28)); o = ink1(h, deep=False); L = despeck(h.lab(0)); P = h.point(0); ow = h.own(0); ph = np.zeros(L.shape)
    for i in range(1, 4): ph = np.where(ow == i, P @ unit(r) / [1.8, 3, 1.3][i - 1], ph)
    return S, o + grain(ph, np.where(L % 5 == 0, 0, L), h.px, .2)
def e08(r): return pair(r, ["nothing"] * 3, 8)
def e09(r): return pair(r, ["femur", "blister", "scissor"], 9)
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); sd = int(nm.split("-")[1]) if "-" in nm else int(nm[1:3])
        try: sz, o = globals()[nm.split("-")[0]](np.random.default_rng(sd)); save("xray", nm, crop(o, sz), sz, sd, {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
