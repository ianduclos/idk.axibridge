from context_o_lib import *
from skimage.graph import MCP_Geometric
import traceback
W, H = 300, 218

def route(cost, a, b, step):
    m = MCP_Geometric(cost); c = lambda q: tuple(np.clip((A(q)[::-1] / step).astype(int), 0, A(cost.shape) - 1)); m.find_costs([c(a)])
    return [A(m.traceback(c(q)), float)[:, ::-1] * step for q in b]

def o01():
    "cheapest journeys over a drawing that is not shown"
    S, z = mat("liquid_drift_gen", 9011); S = fit(S, (10, 10, 290, 208), True); g = raster(S, W, H, .3); cost = np.where(g, .08, 1.); out = []
    for y in np.linspace(12, 206, 9): out += route(cost, (6, y), [(294, v) for v in np.linspace(12, 206, 9)], .3)
    return [gf(p, 1.5, axis=0, mode="nearest") for p in out], (W, H)

def o02():
    "at every crossing the pen changes tracks"
    a, _ = mat("fill_gen", 9007); b, _ = mat("contraption_gen", 9003); S = rall(crop(fit(a, (8, 8, 292, 210), True), W, H) + fit(b, (30, 10, 270, 208)), .4)
    i, u, j, v = crossings(S, W, H); X = [[] for _ in S]
    for k in range(len(i)): X[i[k]].append((u[k], j[k], v[k])); X[j[k]].append((v[k], i[k], u[k]))
    for x in X: x.sort()
    r = rg(2); out = []; used = [np.zeros(len(p), bool) for p in S]; K = [A([x[0] for x in y]) for y in X]
    for s in r.permutation(len(S))[:260]:
        c, t, d = int(s), 0., 1; P = [S[c][0]]
        for _ in range(4000):
            k = np.searchsorted(K[c], t + 1e-6 * d, "right" if d > 0 else "left") + (0 if d > 0 else -1); end = not (0 <= k < len(K[c])); q = (len(S[c]) - 1 if d > 0 else 0) if end else K[c][k]
            lo, hi = sorted((t, q)); m = np.arange(int(np.ceil(lo)), int(hi) + 1); m = m[::d]
            if len(m) > 2 and used[c][m].mean() > .5: break
            used[c][m] = True; P += list(S[c][m])
            if end: break
            _, c2, t2 = X[c][k]; h = P[-1] - P[max(0, len(P) - 3)]; e = S[c2][min(int(t2) + 2, len(S[c2]) - 1)] - S[c2][max(int(t2) - 1, 0)]; cr = h[0] * e[1] - h[1] * e[0]
            c, t, d = c2, t2, 1 if cr > 0 else -1
        if len(P) > 30: out.append(gf(res(A(P), .4), .8, axis=0, mode="nearest"))
    return out, (W, H)

def o03():
    "over and under change hands across the sheet; neither is behind"
    a, _ = mat("fill_silt_gen", 9009); b, _ = mat("loose_gen", 9002); a = rall(crop(fit(a, (6, 6, 294, 212), True), W, H), .3); b = rall(fit(b, (25, 12, 275, 206)), .3); S = a + b; na = len(a)
    i, u, j, v = crossings(S, W, H); on = [np.ones(len(p), bool) for p in S]
    for k in range(len(i)):
        x, y = (i[k], u[k]), (j[k], v[k])
        if (x[0] < na) == (y[0] < na): continue
        if x[0] >= na: x, y = y, x
        p = S[x[0]][int(x[1])]; lose = x if np.sin(p[0] / 23 + 1.2 * np.sin(p[1] / 31)) > 0 else y; c = int(lose[1]); on[lose[0]][max(0, c - 5):c + 6] = False
    return [q for p, o in zip(S, on) for q in split(p, o, 3)], (W, H)

def knit(x0, x1, y, p, h, d):
    n = int((x1 - x0) / p); t = np.linspace(0, n, n * 40); q = np.c_[x0 + p * t - .24 * p * np.sin(4 * np.pi * t), y - h * (.5 - .5 * np.cos(2 * np.pi * t))]; return q if d > 0 else q[::-1]

def o04():
    "one yarn: what the cloth lost is what the body has, and it remembers being cloth"
    B, _ = old("contraption", "a08-threaded"); B = fit(B, (20, 8, 292, 150)); B = [p for p in B if arc(p)[-1] > 12]; need = length(B) * 1.0
    rows = []; y = 212; d = 1
    for k in range(200):
        rows.append(knit(8, 292, y, 5.6, 6.4, d)); y -= 3.9; d = -d
        if y < 30: break
    L = [arc(r)[-1] for r in rows]; crimp = 1.55; gone = 0; k = len(rows)
    while gone < need * crimp and k > 6: k -= 1; gone += L[k]
    print("rows kept", k, "of", len(rows)); out = [np.vstack(rows[:k])]
    for p in B:
        q = res(p, .25); s = arc(q); t, n = frame(q, 6); a = 1.25 * np.sin(2 * np.pi * s / 3.4); e = .8 * np.sin(4 * np.pi * s / 3.4); out.append(q + n * a[:, None] + t * e[:, None])
    return out, (W, H)

def o05():
    "a piece of the ground is cut out, turned, and put back"
    a, _ = mat("fill_gen", 9007); a = rall(crop(fit(a, (6, 6, 294, 212), True), W, H), .4)
    from fill_kit import mask, thing
    from shapely import affinity
    r = rg(5); g = affinity.translate(thing(r, 190), 150, 109); D = mask([g], W, H)
    I = [q for p in a for q in split(p, look(D, p, .5) < -.6)]; O = [q for p in a for q in split(p, look(D, p, .5) > .6)]
    return O + turn(I, .32, (150, 109)), (W, H)

def o06():
    "the ground is written line by line while something falls through it"
    a, _ = mat("liquid_drift_gen", 9007); a = fit(a, (12, 8, 206, 292), True); a = sorted(a, key=lambda p: p[:, 1].mean()); from fill_kit import mask, thing
    a = rall(a, .3); r = rg(8); out = []; N = 44; rowsrc = a
    P = [p for p in rowsrc if np.ptp(p[:, 0]) > 60] or [np.vstack(rowsrc[i::11]) for i in range(11)]; 
    for k in range(N):
        p = P[int(k * len(P) / N)]; y = 14 + k * 270 / N; q = p - [0, p[:, 1].mean() - y]; c = A([60 + 95 * k / N + 14 * np.sin(k / 5), 20 + 235 * (k / N) ** 1.6]); R = 46.
        d = q - c; l = np.hypot(*d.T) + 1e-6; push = np.maximum(0, R - l) * 1.0; q = q + d / l[:, None] * push[:, None]; out.append(gf(q, 1.2, axis=0, mode="nearest"))
    return out, (218, 300)

def o07():
    "columns of a page used as the hairs of something large"
    a, z = old("nottext", "h07-page"); x = A([p[:, 0].mean() for p in a]); r = rg(3); cols = 12; e = np.linspace(x.min(), x.max(), cols + 1); out = []
    for c in range(cols):
        g = [p for p, m in zip(a, x) if e[c] <= m <= e[c + 1]]; mx = (e[c] + e[c + 1]) / 2; t0 = c / (cols - 1)
        s = np.linspace(0, 1, 400); ang = -2.7 + 2.6 * t0 + (1.5 - 2.2 * t0) * s ** 1.4; pth = A([150, 214]) + np.cumsum(np.c_[np.cos(ang), np.sin(ang)] * 245 / 400, axis=0) + [(t0 - .5) * 90, 0]; T, N = frame(pth, 8)
        for p in g:
            v = np.clip(1 - p[:, 1] / z[1], 0, 1) * 399; w = (p[:, 0] - mx) * (1.5 - v / 399 * 1.0); at = lambda k: np.interp(v, np.arange(400), k); out.append(np.c_[at(pth[:, 0]) + w * at(N[:, 0]), at(pth[:, 1]) + w * at(N[:, 1])])
    return crop(out, W, H, 3), (W, H)

def o08():
    "a big plain figure that uses the ground's own lines wherever it can"
    S, z = mat("liquid_drift_gen", 9011); S = fit(S, (10, 10, 290, 208), True); g = raster(S, W, H, .3); cost = np.where(g, .12, 1.); K = A([[25, 190], [80, 25], [150, 185], [215, 30], [275, 190], [40, 95], [262, 90], [25, 190]], float); out = []
    for a, b in zip(K, K[1:]): out.append(gf(route(cost, a, [b], .3)[0], 1.5, axis=0, mode="nearest"))
    return [dict(p=p, w=.25) for p in S] + [dict(p=np.vstack(out), w=1.1)], (W, H)

def o09():
    "the finish of the silt taken over by another body"
    a, _ = old("fill", "fill_silt_gen-s103"); a = [p for p in a if np.ptp(p[:, 0]) > 200]; B, _ = mat("xray_gen", 9001); B = fit(B, (30, 10, 270, 208)); out = []
    for k, p in enumerate(q for q in B if arc(q)[-1] > 9): out.append(dress(gf(res(p, .3), 4, axis=0, mode="nearest"), gait(res(a[k % len(a)], .15), 60), .62, start=k * 13. % 200))
    return out, (W, H)

def o10():
    "parted like hair by something that is not drawn, and it closes slowly behind"
    a, _ = mat("fill_silt_gen", 9009); a = rall(crop(fit(a, (4, 4, 296, 214), True), W, H, 4), .3); B, _ = mat("vectors_gen", 9002); B = fit(B, (45, 20, 255, 198)); g = raster(B, W, H, .5); D = gaussian_filter(edt(~g) * .5, 1.5); gy, gx = np.gradient(D, .5); out = []
    for p in a:
        d = look(D, p, .5); f = 7 * np.exp(-(d / 7) ** 2); out.append(p + np.c_[look(gx, p, .5), look(gy, p, .5)] * f[:, None])
    return [q for p in out for q in split(p, look(D, p, .5) > 1.)], (W, H)

def race(S, team, speed, late, W, H):
    i, u, j, v = crossings(S, W, H); ln = A([len(p) - 1. for p in S]); ti = late[i] + u / speed[i]; tj = late[j] + v / speed[j]; die = late + ln / speed
    for k in np.argsort(np.maximum(ti, tj)):
        if team[i[k]] == team[j[k]]: continue
        a, b, x, y = (i[k], j[k], ti[k], tj[k]) if ti[k] < tj[k] else (j[k], i[k], tj[k], ti[k])
        if die[a] > x and die[b] > y: die[b] = y
    return [p[:max(0, int((d - l) * s))] for p, d, l, s in zip(S, die, late, speed)]

def o11():
    "all pens start at once; whoever reaches a line already there stops for good"
    a, _ = mat("fill_silt_gen", 9009); b, _ = mat("xray_cut_gen", 9003); a = rall(crop(fit(a, (6, 6, 294, 212), True), W, H), .3); b = rall(crop(fit(b, (6, 6, 294, 212), True), W, H), .3); S = a + b; t = A([0] * len(a) + [1] * len(b)); r = rg(4); S = [p if r.random() < .5 else p[::-1] for p in S]
    return race(S, t, np.where(t == 0, 3., 1.), r.uniform(0, 60, len(S)), W, H), (W, H)

def o12():
    "each row leaves as one material and arrives as the other; the front wanders"
    a, _ = old("fill", "fill_silt_gen-s103"); a = [res(p, .2) for p in a if np.ptp(p[:, 0]) > 250]; b, _ = mat("liquid_drift_gen", 9011); b = [res(p, .2) for p in fit(b, (8, 8, 292, 210), True) if np.ptp(p[:, 0]) > 150]; out = []; N = 34
    for k in range(N):
        y = 14 + k * 194 / N; p = a[k % len(a)]; q = b[k * len(b) // N]; n = 9000; u = np.linspace(0, 1, n); s = lambda z: np.c_[np.interp(u * (len(z) - 1), np.arange(len(z)), z[:, 0]), np.interp(u * (len(z) - 1), np.arange(len(z)), z[:, 1])]; p, q = s(p), s(q)
        if p[0, 0] > p[-1, 0]: p = p[::-1]
        if q[0, 0] > q[-1, 0]: q = q[::-1]
        m = 1 / (1 + np.exp(-(u - .5 - .17 * np.sin(k / 6.)) * 9)); m = m[:, None]; out.append((p - [0, p[:, 1].mean()]) * (1 - m) + (q - [0, q[:, 1].mean()]) * m * [1, 1.6] + [0, y] + [1, 0] * m * 0)
    return out, (W, H)

def two(a, b, seed, speed=(3., 1.), stagger=60, flip=.5):
    a = rall(crop(fit(a, (6, 6, 294, 212), True), W, H), .3); b = rall(crop(fit(b, (6, 6, 294, 212), True), W, H), .3); S = a + b; t = A([0] * len(a) + [1] * len(b)); r = rg(seed); S = [p if r.random() > flip else p[::-1] for p in S]
    return race(S, t, np.where(t == 0, *speed), r.uniform(0, stagger, len(S)), W, H), (W, H)

def o13():
    "race of joined tellings against a machine"
    return two(mat("liquid_drift_gen", 9011)[0], mat("contraption_gen", 9003)[0], 1, (1., .25), 10, 0)

def o14():
    "race of the raked act against laid room lines"
    return two(mat("fill_gen", 9008)[0], mat("outsider_gen", 9001)[0], 1, (4., 1.), 40)

if __name__ == "__main__":
    for n in sys.argv[1:]:
        try: s, z = globals()[n](); go(f"o-{n[1:]}-" + "-".join((globals()[n].__doc__).split()[:4]).strip(";,:"), s, z)
        except Exception: print("FAIL", n); traceback.print_exc()
