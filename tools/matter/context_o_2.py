"""context, Opus, second turn: a body remade out of another material's habit."""
from context_o_lib import *
from context_o_1 import race, W, H
from scipy.spatial import cKDTree
from skimage.graph import route_through_array
import traceback, time

def full(gen, seed, box=(6, 6, 294, 212), stretch=True, **p): return fit(mat(gen, seed, **p)[0], box, stretch)

def toll(A_, B, leg=22., free=.06, wear=0., step=.35, room=14, soft=1.2, wide=1):
    """B travels from post to post of its own path, but only A's lines are cheap; a used line may get dearer (wear) and pushes the next traveller beside it."""
    g = raster(crop(A_, W, H, 0), W, H, step); cost = np.where(g, free, 1.).astype(float); h, w = cost.shape; r = int(room / step); out = []
    for b in B:
        q = res(b, leg); path = []
        for a, c in zip(q[:-1], q[1:]):
            i, j = np.rint(a / step).astype(int)[::-1], np.rint(c / step).astype(int)[::-1]; i = np.clip(i, 0, [h - 1, w - 1]); j = np.clip(j, 0, [h - 1, w - 1])
            lo = np.maximum(np.minimum(i, j) - r, 0); hi = np.minimum(np.maximum(i, j) + r + 1, [h, w]); win = cost[lo[0]:hi[0], lo[1]:hi[1]]
            P, _ = route_through_array(win, tuple(i - lo), tuple(j - lo), fully_connected=True, geometric=True); P = A(P) + lo
            if wear: cost[P[:, 0], P[:, 1]] += wear
            path += list(P[:, ::-1] * step)
        if len(path) > 4: out.append(gf(A(path, float), soft, axis=0, mode="nearest"))
    return out

def quote(A_, B, n=24, piece=14., step=.35, spin=False, k=1, over=1.15, seed=0, flat=5., fresh=0., scale=1.):
    """B cut into lengths; each length is replaced by the piece of A whose drift is most like it. Pieces are moved, never turned."""
    lib, src = [], []
    for s, p in enumerate(A_):
        p = res(p * 1., step); base = gf(p, flat / step, axis=0, mode="nearest"); u = arc(base)
        if u[-1] < piece: continue
        for a in np.arange(0, u[-1] - piece, piece / 6):
            i, j = np.searchsorted(u, [a, a + piece]); q = base[i:j + 1]
            if j - i < 5: continue
            c = q[np.linspace(0, len(q) - 1, 8).astype(int)]; lib.append((c - c.mean(0)).ravel()); src.append((s, i, j, 1)); lib.append((c - c.mean(0))[::-1].ravel()); src.append((s, i, j, -1))
    T = cKDTree(A(lib)); A_ = [res(p, step) for p in A_]; used = np.zeros(len(lib)); out = []
    for b in B:
        b = res(b, step); m = int(piece / step)
        for i in range(0, max(1, len(b) - m // 2), m):
            q = b[i:i + m + 1]
            if len(q) < m * .6: continue
            c = q[np.linspace(0, len(q) - 1, 8).astype(int)]; d, z = T.query((c - c.mean(0)).ravel(), k=40); z = z[np.argmin(d + fresh * used[z])]; used[max(0, z - 6):z + 7] += 1
            s, u, v, _ = src[z]; e = int((v - u) * (over - 1) / 2); P = A_[s][max(0, u - e):v + 1 + e]; o = lib[z].reshape(8, 2); bb = gf(A_[s], flat / step, axis=0, mode="nearest")[u:v + 1]; out.append(P - bb.mean(0) + q.mean(0))
    return out

def rows_take(a, b, D, N=36, sharp=1.2, ya=1., yb=1.3, m=14):
    """Every row is one line; where the hidden body is, the row is of the other stuff. a, b: lists of row lines spanning the sheet. D: signed distance."""
    out = []; n = 12000
    s = lambda z: np.c_[np.interp(np.linspace(0, len(z) - 1, n), np.arange(len(z)), z[:, 0]), np.interp(np.linspace(0, len(z) - 1, n), np.arange(len(z)), z[:, 1])]
    lr = lambda z: z if z[0, 0] < z[-1, 0] else z[::-1]
    for k in range(N):
        y = m + k * (H - 2 * m) / (N - 1); p, q = s(lr(a[k * len(a) // N])), s(lr(b[k * len(b) // N]))
        # both rows are met at the same place on the sheet, not at the same share of their length
        xp, xq = (np.maximum.accumulate(gf(z[:, 0], 60)) + np.arange(n) * 1e-7 for z in (p, q)); X = np.linspace(9, 291, n); ip, iq = np.interp(X, xp, np.arange(n)), np.interp(X, xq, np.arange(n))
        g = 1 / (1 + np.exp(np.clip(look(D, np.c_[X, np.full(n, y)], .5) / sharp, -30, 30))); f = np.gradient(ip) * (1 - g) + np.gradient(iq) * g
        P = np.c_[np.interp(ip, np.arange(n), p[:, 0]), (np.interp(ip, np.arange(n), p[:, 1]) - p[:, 1].mean()) * ya]; Q = np.c_[np.interp(iq, np.arange(n), q[:, 0]), (np.interp(iq, np.arange(n), q[:, 1]) - q[:, 1].mean()) * yb]
        out.append(P * (1 - g[:, None]) + Q * g[:, None] + [0, y])
    return out

def body(B, fat, step=.5):
    g = raster(B, W, H, step); d = edt(~g) * step - fat; return d

VOL = lambda: full("volume_gen", 4, (30, 12, 270, 206), False)
def o20a(): return toll(full("liquid_drift_gen", 9007), VOL(), leg=30)
def o20b(): return toll(full("liquid_drift_gen", 9007), VOL(), leg=30, wear=.5)
def o20c(): return toll(full("fill_silt_gen", 9009), full("contraption_gen", 9003, (20, 8, 280, 210), False), leg=18, wear=.3)
def o20d(): return toll(full("outsider_gen", 9001), full("nottext_gen", 9003, (40, 8, 260, 210), False), leg=26, wear=.4)
def o21a(): return quote(full("liquid_drift_gen", 9007), VOL(), piece=16, flat=4)
def o21b(): return quote(full("fill_gen", 9007), full("contraption_gen", 9003, (15, 6, 285, 212), False), piece=11, flat=2.5)
def o21c(): return quote(full("contraption_gen", 9003), full("xray_gen", 9003, (6, 6, 294, 212), False), piece=20, flat=6, fresh=2)
def o21d(): return quote([p for p in old("fill", "fill_silt_gen-s103")[0] if np.ptp(p[:, 0]) > 200], full("volume_gen", 9002, (15, 10, 285, 208), False), piece=26, flat=7)
def ROWS():
    a = [res(p, .2) for p in old("fill", "fill_silt_gen-s103")[0] if np.ptp(p[:, 0]) > 250]; b = [res(p, .2) for p in full("liquid_drift_gen", 9011) if np.ptp(p[:, 0]) > 150]; return a, b
def o23a(): return rows_take(*ROWS(), body(full("contraption_gen", 9001, (20, 8, 280, 210), False), 5.), N=40)
def o23b(): a, b = ROWS(); return rows_take(b, a, body(full("volume_gen", 9002, (15, 10, 285, 208), False), 7.), N=40, sharp=3)

def pays(a, b, seed, speed=(3., 1.), stagger=40, along=30.):
    """The race, but a line that is stopped turns along the coast and follows it for a while."""
    S = rall(crop(a, W, H, 6), .3) + rall(crop(b, W, H, 6), .3); t = A([0] * len(rall(crop(a, W, H, 6), .3))); t = np.r_[t, np.ones(len(S) - len(t))].astype(int); r = rg(seed); S = [p if r.random() < .5 else p[::-1] for p in S]; late = r.uniform(0, stagger, len(S)); R = race(S, t, np.where(t == 0, *speed), late, W, H); P = np.vstack(S); own = np.repeat(np.arange(len(S)), [len(p) for p in S]); st = np.r_[0, np.cumsum([len(p) for p in S])]; T = [cKDTree(P[t[own] == z]) for z in (0, 1)]; idx = [np.flatnonzero(t[own] == z) for z in (0, 1)]; out = []
    for s, p in enumerate(R):
        if 6 < len(p) < len(S[s]) - 3:
            d, z = T[1 - t[s]].query(p[-1])
            if d < .5:
                z = idx[1 - t[s]][z]; o = own[z]; i = z - st[o]; q = S[o]; h = p[-1] - p[-6]; e = q[min(i + 3, len(q) - 1)] - q[max(i - 3, 0)]; n = int(along * r.uniform(.3, 1) / .3); w = q[i:i + n] if h @ e > 0 else q[max(0, i - n):i + 1][::-1]
                if len(w) > 8: tt, nn = frame(w, 2); sg = -np.sign(((h) @ nn[0]) + 1e-9); f = .35 + .5 * r.random(); p = np.vstack([p[:-2], w + nn * sg * f])
        out.append(p)
    return out
def o22a(): return pays(full("fill_silt_gen", 9009), full("contraption_gen", 9001), 3)
def o22b(): return pays(full("liquid_drift_gen", 9009), full("outsider_gen", 9001), 3, (1.5, 1.), 60, 60)

def run(ns, G):
    for n in ns:
        t = time.time()
        try: go(f"o-{n[1:]}", G[n](), (W, H), pen=.3, fn=n)
        except Exception: print("FAIL", n); traceback.print_exc()
        print("  ", round(time.time() - t, 1), "s")
if __name__ == "__main__": run(sys.argv[1:], globals())
