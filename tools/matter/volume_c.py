"""probes C: other ways a body can be felt"""
from volume_tumble import *
import sys
Z = (300, 218); V = (218, 300)

@njit(cache=True)
def relief(B, sm, W, H, k, zr=170.):
    """top, bottom, normal of what is under each mm/k"""
    T = np.full((H*k, W*k, 5), np.nan)
    for i in range(H*k):
        for j in range(W*k):
            x, y = j/k, i/k; z = zr; f = 1.
            while z > -zr:
                f = sd(B, x, y, z, sm)
                if f < .05: break
                z -= max(f*.9, .1)
            if z <= -zr: continue
            T[i, j, 0] = z; gx, gy, gz = grad(B, x, y, z, sm); T[i, j, 2] = gx; T[i, j, 3] = gy; T[i, j, 4] = gz
            u = -zr
            while u < z:
                f = sd(B, x, y, u, sm)
                if f < .05: break
                u += max(f*.9, .1)
            T[i, j, 1] = u
    return T
def at(T, p, k=2):
    i = np.clip((p[:, 1]*k).astype(int), 0, T.shape[0]-1); j = np.clip((p[:, 0]*k).astype(int), 0, T.shape[1]-1); return T[i, j]
def glass(p, T, amt, k=2):
    """a line seen through a solid: shifted by slope and thickness, broken where the solid begins"""
    t = at(T, p, k); on = np.isfinite(t[:, 0]); q = p.copy(); th = np.where(on, t[:, 0]-t[:, 1], 0); g = np.where(on[:, None], t[:, 2:4]/(.35+np.nan_to_num(t[:, 4:5])), 0)
    s = g*np.sqrt(np.maximum(th, 0))[:, None]*amt; m = np.hypot(*s.T)+1e-9; s *= (np.minimum(m, 30)/m)[:, None]
    q -= s; cut = np.r_[False, np.hypot(*np.diff(q, axis=0).T) > 2.2]; o = np.r_[0, np.flatnonzero(cut), len(q)]
    return [q[a:b] for a, b in zip(o[:-1], o[1:]) if b-a > 3]
def pushed(seed):
    from errand_p4 import tidy
    S, z = tidy(seed); return [dict(s, p=resample(np.asarray(s["p"], float), .4)) for s in S], z

def c01():
    r = np.random.default_rng(1); S, z = pushed(5); B = np.array([body(0, (85, 130, 0), rotm(r), (52, 34, 20), 4), body(1, (150, 210, 0), rotm(r), (45, 30, 24), 0)])
    T = relief(B, 0., 218, 300, 2); out("c01-pushed-through-glass", [dict(s, p=q) for s in S for q in glass(s["p"], T, 1.6)], z, 5)
def c02():
    S, z = pushed(8); D = []
    for i, c in enumerate((ink.INK, RED)):
        r = np.random.default_rng(20+i); T = relief(some(r, 3, V, (35, 60), (0, 2, 4), 10), 0., 218, 300, 2)
        for j, s in enumerate(S):
            if j % 2 == i or j < 2 and i == 0: D += [{"p": q, "w": s.get("w", .4)*(1 if j < 2 else .9), "c": c} for q in glass(s["p"], T, 2.4)]
    out("c02-two-glasses-disagree", D, z, 8)
def c03():  # ropes let fall over things
    r = np.random.default_rng(3); k = 2; B = np.array([body(0, (100, 90, 20), qm(np.array([.95, .1, .05, .3])), (45, 30, 30), 4), body(4, (190, 130, 25), qm(np.array([.7, 0, .7, .1])), (34, 0, 26), 3), body(3, (150, 60, 45), qm(np.array([.8, .5, .2, 0])), (30, 0, 8), 0)])
    T = np.nan_to_num(relief(B, 0., 300, 218, k)[:, :, 0], nan=0.); T = np.maximum(T, 0); C = []
    for i in range(34):
        a = r.uniform(0, 2*np.pi); c = r.uniform([40, 40], [260, 180]); L = r.uniform(180, 420); n = int(L/.5); u = np.linspace(-1, 1, n)
        bend = np.cumsum(gf1(r.normal(0, 1, n), 60)*.09); th = a+bend; p = np.cumsum(np.c_[np.cos(th), np.sin(th)]*.5, 0); p += c-p[n//2]
        h = at(T[:, :, None], p, k)[:, 0]
        # a rope hangs: highest line that cannot curve down faster than its stiffness
        for d in (1, -1):
            hh = h[::d].copy(); sl = 0
            for j in range(1, n): 
                sl = max(sl, 0)+.012; hh[j] = max(hh[j], hh[j-1]-sl); sl = 0 if hh[j] == h[::d][j] else sl
            h = np.maximum(h, hh[::d]) if d == 1 else np.maximum(h, hh[::d])
        C.append(np.c_[p, gf1(h, 4)])
    C = [cam(c*np.array([1, 1, 1.]), 0, -.95) for c in C]; ok = halo(C, Z)
    out("c03-ropes-over-things", [{"p": q, "w": .4} for c, o in zip(C, ok) for q in runs(c[:, :2], o & inside(c, Z))], Z, 3)
def c04():  # reluctance: a straight crossing that slows inside, and dithers when slow
    r = np.random.default_rng(4); T = relief(some(r, 3, Z, (35, 60), (0, 1, 3), 10), 0., 300, 218, 2); S = []
    for i in range(26):
        a, b = r.uniform([5, 5], [295, 213]), r.uniform([5, 5], [295, 213])
        if np.hypot(*(b-a)) < 150: continue
        d = (b-a)/np.hypot(*(b-a)); x = a.copy(); P = []; ph = 0; e = np.array([-d[1], d[0]]); amp = 0
        while (x-a)@d < np.hypot(*(b-a)):
            t = at(T, x[None])[0]; th = 0 if np.isnan(t[0]) else t[0]-t[1]; sp = .6/(1+(th/16)**1.5); amp += (min(th*.09, 6)-amp)*.02; ph += .17
            x = x+d*sp*.8; P.append(x+e*amp*math.sin(ph)+d*amp*math.cos(ph))
        S.append({"p": np.array(P), "w": .35})
    out("c04-reluctance", S, Z, 4)
def c05():  # sticks thrown in, stopped by what is there
    r = np.random.default_rng(5); B = some(r, 3, V, (35, 60), (0, 2, 3, 4), 20); C = []
    for i in range(420):
        u = r.normal(size=3); u /= np.linalg.norm(u); q = np.array([109, 150, 0])+r.uniform(-1, 1, 3)*[95, 130, 60]; p = q-u*r.uniform(60, 200); t = 0
        L = 260
        while t < L:
            f = sd(B, *(p+u*t))
            if f < .05: break
            t += max(f, .05)
        if t < L and t > 12: s = np.linspace(max(0, t-r.uniform(15, 70)), t, 120); C.append(p+u*s[:, None])
    ok = halo(C, V, g0=.5, g1=.02); out("c05-stopped-sticks", [{"p": q, "w": .4} for c, o in zip(C, ok) for q in runs(c[:, :2], o & inside(c, V))], V, 5)
def c06():  # curl inside, straight outside
    r = np.random.default_rng(6); T = relief(some(r, 4, Z, (30, 60), (0, 1, 4), 10), 0., 300, 218, 2); S = []
    for i in range(30):
        x = r.uniform([5, 5], [295, 213]); a = r.uniform(0, 6.3); P = []; v = 1.
        for _ in range(3000):
            t = at(T, x[None])[0]; th = 0 if np.isnan(t[0]) else t[0]-t[1]; a += .5*(th*.0022+(t[4] < .5)*.05 if th else .001); x = x+.5*np.array([math.cos(a), math.sin(a)]); P.append(x)
            if not (4 < x[0] < 296 and 4 < x[1] < 214): break
        S.append({"p": np.array(P), "w": .35})
    out("c06-curl-inside", S, Z, 6)
def c07():  # contact only, large, many touches, three bodies in one another
    r = np.random.default_rng(12); B = some(r, 3, V, (55, 80), (0, 4, 2), 20, .38); C = throw(r, B, 40, 1600, V, grip=90, turn=.012, stiff=400, corr=80)
    out("c07-touched", [{"p": soft(q[:, :2], 1), "w": .45} for c in C for q in runs(c, (c[:, 4] < .35) & inside(c, V), 14)], V, 12)
def c08():  # the thrown thing and its shadow on the floor
    r = np.random.default_rng(8); c, O = run(r, (34, 28, 6), (40, 60, 0), (110, -60, 0), n=1000); C = [trace(O, p) for p in c[[0, 3, 5, 6]]]; S = []
    for c in C:
        s = c.copy(); s[:, 0] += (190-s[:, 1])*.35; s[:, 1] = 190; S.append({"p": cam(resample(s), .5, .45)[:, :2], "w": .25}); S.append({"p": cam(resample(c), .5, .45)[:, :2], "w": .9})
    out("c08-thrown-and-shadow", S, Z, 8)
if __name__ == "__main__":
    for n in sys.argv[1:]: globals()[n]()
