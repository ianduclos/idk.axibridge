"""solids / push: bare probes, differences of kind. usage: solids_push_p1.py f05 f06-7 ...  (name[-seed])
f01..f04 were made by the first version of the engine (same code, no auto fit)."""
from solids_push import *
from scipy.spatial import cKDTree
S = (300, 218); Q = (260, 260)
FAT = "soft|cut"; THIN = "tool|arch"

def f05(r):   # hollow, sawn through: the wall and the inside
    R = cam(r); nv = R.T @ np.array([.35, -.3, .9]); nv /= np.linalg.norm(nv)
    T = Thing(spin([outline(r, FAT), outline(r, "soft"), outline(r, FAT)], r), extra=lambda nd: nd.shell(.07) & half(nv, U(r, -.1, .25))); return Q, see(fit(T.sol, R, Q), Q)
def f06(r):   # the thing and the case that was made to hold it
    R = rotm(U(r, -.4, .4), 1.0, U(r, -.2, .2)); T = Thing(spin([outline(r, "tool|cut"), outline(r, "soft")], r)); nd = T.node; lo, hi = T.sol.v.min(0), T.sol.v.max(0); c0 = (lo + hi) / 2; e = (hi - lo) / 2 + .18
    case = Thing([], node=(rbox(e[0], e[1], e[2], .08).at(c0) - grow(nd, .035)) & half([0, 0, 1], c0[2]), n=170)
    k = 62; a = place3(case.sol, R, k, [150 - 52, 118, 0]); b = place3(T.sol, R, k, np.array([150 + 62, 96, 0]) + R @ [0, 0, .2] * k)
    return S, see([a, b], S)
def f07(r):   # not pushed: one outline grows into another along a bent stem
    a, b = outline(r, "cut|soft"), outline(r, "tool|soft"); nd = loft(a, b, 1.25, U(r, .55, .8), U(r, .3, .6)).warp(bend(U(r, .25, .6) * r.choice([-1, 1])))
    T = Thing([], node=nd, n=160, half=1.6); return Q, see(fit(T.sol, cam(r), Q), Q)
def f08(r):   # a kit: flat parts still on their runners
    R = rotm(U(r, -.25, .25), U(r, .45, .8), U(r, -.1, .1)); cols, rows = 4, 3; cw, ch = 62, 56; qs = []; tubes = []
    W, H = cols * cw, rows * ch; fr = [[-W / 2, -H / 2, 0], [W / 2, -H / 2, 0], [W / 2, H / 2, 0], [-W / 2, H / 2, 0], [-W / 2, -H / 2, 0]]
    for j in range(1, rows): tubes.append([[-W / 2, -H / 2 + j * ch, 0], [W / 2, -H / 2 + j * ch, 0]])
    gates = []
    for j in range(rows):
        for i in range(cols):
            if r.random() < .12: continue
            plan = outline(r, "tool|cut|arch|soft"); T = Thing([(plan, np.eye(3))], extra=lambda nd: nd & (slab(U(r, .06, .14)) if r.random() < .6 else ext(outline(r, "soft"), AX[1] @ rotm(np.pi / 2)).scale([.28, 1, 1])), n=80)
            k = U(r, 15, 21); c = np.array([-W / 2 + (i + .5) * cw + r.normal() * 3, -H / 2 + (j + .5) * ch + r.normal() * 2, 0]); M = rotm(r.choice([0, np.pi / 2, np.pi, -np.pi / 2]) + r.normal() * .05)
            qs.append((T.sol, M, k, c)); v = T.sol.v @ M.T * k + c; top = v[np.argmin(v[:, 1])]; bot = v[np.argmax(v[:, 1])]
            gates.append([[top[0], -H / 2 + j * ch, 0], [top[0], top[1] + 1.5, 0]])
            if r.random() < .6: gates.append([[bot[0], -H / 2 + (j + 1) * ch, 0], [bot[0], bot[1] - 1.5, 0]])
    nd = union(tube(fr, 1.6), *[tube(t, 1.6) for t in tubes], *[tube(g, [1.3, .7]) for g in gates]); run = Solid(nd, [W / 2 + 4, H / 2 + 4, 3], 420); run.crz = []
    ctr = np.array([150, 109, 0.]); out = [place3(run, R, 1, ctr)] + [place3(s, R @ M, k, ctr + R @ c) for s, M, k, c in qs]
    return S, see(out, S, w=.35)
def f09(r):   # lines only on the side turned from the light
    T = Thing(spin([outline(r, FAT), outline(r, "tool|soft"), outline(r, FAT)], r)); q = fit(T.sol, cam(r), Q); tr = cKDTree(q.v); lt = np.array([-.6, -.6, .5]); lt /= np.linalg.norm(lt)
    def keep(q, c):
        _, i = tr.query(c, k=6); return (q.n[i] @ lt).min(1) < .15
    return Q, see(q, Q, keep=keep)
def f10(r):   # the thing with its outlines taken off and held away from it
    T = Thing(spin([outline(r, "cut|tool"), outline(r, "soft"), outline(r, "cut")], r)); R = cam(r); tp = [resample(c, .01) for c in T.templates(U(r, 1.7, 2.2))]
    class A: pass
    a = A(); a.v = np.vstack([T.sol.v] + tp)
    q = fit(a, R, Q, .86, extra=tp) if False else None
    v = a.v @ R.T; lo, hi = v[:, :2].min(0), v[:, :2].max(0); k = .88 * min(Q[0] / (hi[0] - lo[0]), Q[1] / (hi[1] - lo[1])); c = np.array(Q) / 2 - (lo + hi) / 2 * k
    q = place3(T.sol, R, k, [c[0], c[1], 0], tp); n0 = len(T.sol.crz); body = place3(T.sol, R, k, [c[0], c[1], 0]); tq = place3(T.sol, R, k, [c[0], c[1], 0], tp); tq.crz = tq.crz[n0:]
    return Q, see(body, Q) + see(tq, Q, w=.22, sil=False)
def f11(r):   # looked for three times: the same thing from three nearly equal places, thin
    T = Thing(spin([outline(r, "cut|soft"), outline(r, "soft|arch"), outline(r, FAT)], r)); a = np.array([U(r, 0, 6.283), U(r, .7, 1.3), U(r, -.5, .5)]); o = []
    q0 = fit(T.sol, rotm(*a), Q); k = np.linalg.norm(q0.v[1] - q0.v[0]) / np.linalg.norm(T.sol.v[1] - T.sol.v[0]); c = q0.v.mean(0) - (T.sol.v @ rotm(*a).T * k).mean(0)
    for i in range(3): R = rotm(*(a + r.normal(size=3) * .035 * (i > 0))); o += see(place3(T.sol, R, k * (1 + r.normal() * .012 * (i > 0)), c), Q, w=.25)
    return Q, o
def f12(r):   # one thing kept inside another, sawn
    R = cam(r); nv = R.T @ np.array([.3, -.35, .9]); nv /= np.linalg.norm(nv); inner = Thing(spin([outline(r, "tool|cut"), outline(r, "soft")], r), n=60)
    core = inner.node.scale(.55)
    T = Thing(spin([outline(r, "soft"), outline(r, FAT), outline(r, "soft")], r), extra=lambda nd: (nd.shell(.05) & half(nv, .05)) | (core & nd), n=170); return Q, see(fit(T.sol, R, Q), Q)
def f13(r):   # only the ridges where two pushes met, and the corners. no outline of the thing at all
    T = Thing(spin([outline(r, "cut|tool"), outline(r, "soft|cut"), outline(r, "arch|soft")], r)); return Q, see(fit(T.sol, cam(r), Q), Q, sil=False, hidden=(.2, 0, 0))
def f14(r):   # a row of things from one pair of outlines, the third push different each time: a family
    a, b = outline(r, "cut"), outline(r, "soft"); R = cam(r, (U(r, -.4, .4), 1.05, U(r, -.3, .3))); qs = []; rr = np.random.default_rng(int(r.integers(1e6))); sp = spin([a, b], r)
    for i in range(4):
        T = Thing(sp + [(outline(rr, "tool|arch|cut|soft"), AX[2] @ rotm(rr.choice([0, np.pi / 2, np.pi])))], n=110); qs.append(place3(T.sol, R, 30, [46 + 69 * i, 109 + (i % 2 - .5) * 30, 0]))
    return S, see(qs, S)
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); fn, sd = (nm.split("-") + [nm[1:3]])[:2]
        try: sz, o = globals()[fn](np.random.default_rng(int(sd))); save("solids", "f-" + nm[1:], crop(o, sz), sz, int(sd), {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
