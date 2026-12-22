"""solids / push, in o2's hands: bored, pushed towards a point, coarse, crowded. usage: solids_o_push.py p01-3 ..."""
import os; os.environ["NUMBA_NUM_THREADS"] = "1"
from solids_push import *
S = (300, 218); FAT = "soft|cut"
def behind(h, c, eps, d=.6): return np.min([h.front(c + [d * np.cos(a), d * np.sin(a), 0], eps) for a in np.arange(8) * np.pi / 4], axis=0)
def calm(c, k=7):
    """corner points that jumped away from their ridge are put back"""
    from scipy.ndimage import median_filter
    if len(c) < k + 2: return c
    m = median_filter(c, (k, 1), mode="nearest"); g = np.linalg.norm(c - m, axis=1); return np.where((g > 1.5 * np.median(np.linalg.norm(np.diff(c, axis=0), axis=1)) + 1e-9)[:, None], m, c)
def look(qs, size, w=.4, thin_=None, eps=1.2, minlen=2.5, hand=0., crz=True, by=None):
    """as see(), but a line is not hidden by its own skin and crumbs are left out. by: width per solid"""
    qs = qs if isinstance(qs, (list, tuple)) else [qs]; h = Hits(joined(qs), size); o = []
    for i, q in enumerate(qs):
        for c in (q.crz if crz else []) + q.silhouette([0, 0, 1]):
            c = resample(calm(c), .4)
            if len(c) < 5: continue
            if hand: c = np.c_[gaussian_filter1d(c[:, :2], hand, axis=0, mode="nearest"), c[:, 2]]
            f = np.minimum(med(behind(h, c, eps), 3), 2); f = np.where((c[:, 0] < 1) | (c[:, 1] < 1) | (c[:, 0] > size[0] - 1) | (c[:, 1] > size[1] - 1), 3, f)
            for l, p in runs(c, f):
                if len(p) * .4 < minlen: continue
                if l == 0: o += st([p], by[i] if by else w)
                elif thin_ and l == 1: o += st([p], thin_)
    return o
def anyR(r, s=.5): return rotm(r.normal() * s, r.normal() * s, r.normal() * s)
def cone(sdf, R, far):   # pushed towards a point instead of along a line: every outline is a shadow with its own lamp
    R = np.asarray(R, np.float32)
    def f(p): q = p @ R; k = np.maximum(1 - q[:, 2] / far, .08); return sdf(q[:, 0] / k, q[:, 1] / k) * k * .8
    return leaf(f)
def turned(sdf, R, k):   # turning while it is pushed
    R = np.asarray(R, np.float32); w = twist(k)
    def f(p): q = w(p @ R); return sdf(q[:, 0], q[:, 1]) * .7
    return leaf(f)
def inter(ns):
    n = ns[0]
    for m in ns[1:]: n = n & m
    return n
def mk(node, n=140, half=1.55): return Thing([], node=node, n=n, half=half).sol
def p01(r):   # a fat body bored by three outlines that never heard of it, so near that it leaves the sheet
    b = ext(outline(r, "soft"), np.eye(3)) & ext(outline(r, "soft"), AX[1])
    for i in range(3): b = b - ext(outline(r, "tool|cut|arch"), anyR(r, .8)).scale(U(r, .4, .65)).at(r.normal(size=3) * .25)
    s = mk(b, 170); return S, look(fit(s, cam(r), S, 1.5), S)
def p02(r):   # three lamps
    s = mk(inter([cone(outline(r, k), a @ anyR(r, .25), r.choice([-1, 1]) * U(r, 1.7, 2.6)) for k, a in zip(("cut", "soft", "arch|tool"), AX)])); return S, look(fit(s, rrot(r), S, .85), S)
def p03(r):   # turning while pushed
    s = mk(turned(outline(r, "cut|tool"), np.eye(3), U(r, .7, 1.5) * r.choice([-1, 1])) & turned(outline(r, "soft"), AX[1], U(r, .5, 1.1))); return S, look(fit(s, rrot(r), S, .85), S)
def p04(r):   # coarse: so few samples that the ridges chatter; not repaired
    s = mk(ext(outline(r, FAT), np.eye(3)) & ext(outline(r, "tool|arch"), AX[1] @ anyR(r, .3)), 34); q = fit(s, cam(r), S, .85); L = q.lab[q.t]; o = q.v
    q.crz = [resample(c, .4) for g in np.unique(q.lab) for c in q.level(np.where(q.lab == g, 1., -1.) * (.55 + .4 * r.random(len(q.v))), 0)][: 400]; return S, look(q, S)
def p05(r):   # beams that do not stop: two pushes run across the sheet, what they share is heavy, the rest thin
    a, b = ext(outline(r, "cut|tool"), np.eye(3)), ext(outline(r, "soft|cut"), AX[1] @ anyR(r, .2)); R = rotm(U(r, 0, 6.28), 1.0, U(r, -.5, .5)); big = lambda n: n & box(3.4, 3.4, 3.4)
    A, B, C = (mk(big(a), 230, 3.5), mk(big(b), 230, 3.5), mk(a & b, 130)); k = 62; c = [150, 109, 0]; return S, look(place3(A, R, k, c), S, w=.18) + look(place3(B, R, k, c), S, w=.18) + look(place3(C, R, k, c), S, w=.55)
def p06(r):   # crowded: twenty of a kind, thrown over the edge of the sheet, touching
    qs = []; a, b = outline(r, "cut|soft"), outline(r, "arch|tool"); ss = [mk(ext(a, np.eye(3)) & ext(b, AX[1] @ anyR(r, .3)), 70), mk(ext(b, np.eye(3)) & ext(outline(r, "soft"), AX[1]), 70)]
    for i in range(16): qs.append(place3(ss[i % 2], rrot(r), U(r, 34, 60), [U(r, 10, 290), U(r, 10, 208), i * 22]))
    return S, look(qs, S)
def p07(r):   # wall: one plate the size of the sheet, pierced at a slant by many pushes
    b = box(3.2, 2.3, .55)
    for i in range(9): b = b - ext(outline(r, "tool|cut|arch|soft"), anyR(r, .45)).scale(U(r, .45, .9)).at([U(r, -2.4, 2.4), U(r, -1.7, 1.7), 0])
    s = Solid(b, [3.3, 2.4, .7], 260); s.crz = s.creases(); return S, look(place3(s, rotm(.06, .32, .2), 56, [150, 109, 0]), S, w=.35)
def p08(r):   # the negative of the agreement: a and b, minus where they agree
    a, b = ext(outline(r, "soft"), np.eye(3)), ext(outline(r, "tool"), AX[1]); c = a & b; w = (a & box(1.4, 1.4, .5)) | (b & box(.5, 1.4, 1.4)); s = mk(w - grow(c, .0).scale(.8), 150); return S, look(fit(s, cam(r), S, .9), S)
def pushes(r, n, kinds="tool|cut|arch|soft", slant=.45, k=(.45, .9), area=(2.4, 1.7)):
    return [ext(outline(r, kinds), anyR(r, slant)).scale(U(r, *k)).at([U(r, -area[0], area[0]), U(r, -area[1], area[1]), 0]) for _ in range(n)]
def plate(cutters, t=.55, n=260, half=(3.3, 2.4), warp=None):
    b = box(half[0] - .1, half[1] - .1, t)
    for c in cutters: b = b - c
    if warp: b = b.warp(warp)
    s = Solid(b, [half[0], half[1], t + .15 + (.9 if warp else 0)], n); s.crz = s.creases(); return s
def p09(r):   # behind the wall another wall
    R = rotm(.05, .3, .2); a, b = plate(pushes(r, 9), .35), plate(pushes(r, 6, k=(.7, 1.3)), .3); return S, look([place3(a, R, 60, [150, 109, 0]), place3(b, rotm(.4, .2, -.3), 66, [150, 109, -95])], S)
def p10(r):   # the bored walls keep the marks of the push; the face stays bare
    C = pushes(r, 7); s = plate(C, .8); R = rotm(.1, .5, .3); q = place3(s, R, 58, [150, 109, 0]); h = Hits(q, S); o = look(q, S); lab = s.lab[s.t]; box_n = 6
    for i in r.choice(7, 3, replace=False):
        m = (lab == box_n + i).all(1); d = rrot(r)[0]; g = s.v @ d
        for v in np.arange(g.min(), g.max(), .055):
            for c in s.level(g, v, tmask=m):
                c = resample(c @ R.T * 58 + [150, 109, 0], .4)
                if len(c) > 5: o += [w for l, p in runs(c, med(h.front(c, .8), 2) > 0) if not l and len(p) > 5 for w in st([p], .2)]
    return S, o
def p11(r):   # the cores that came out of the wall, still where they were; the wall is gone
    qs = []; R = rotm(.1, .55, .3)
    for i, c in enumerate(pushes(r, 10)): s = Solid(c & box(3.2, 2.3, U(r, .3, 1.1)), [3.3, 2.4, 1.25], 200); s.crz = s.creases(); qs.append(place3(s, R, 56, [150, 109, 0]))
    return S, look(qs, S)
def p12(r):   # one body on the sheet, bored through and through
    b = ext(outline(r, FAT), np.eye(3)) & ext(outline(r, "soft"), AX[1] @ anyR(r, .2)) & ext(outline(r, "soft"), AX[2])
    b = b | (b.scale(.8).at([0, .1, .2], rrot(r)))
    for i in range(4): b = b - ext(outline(r, "tool|cut"), rrot(r)).scale(U(r, .3, .5)).at(r.normal(size=3) * .3)
    return S, look(fit(mk(b, 190), cam(r), S, .9), S)
def p13(r):   # the same outline pushed twelve times, each time leaning elsewhere
    a = outline(r, "tool|cut|arch"); C = [ext(a, rotm(U(r, 0, 6.28)) @ anyR(r, .45)).scale(.62).at([-2.3 + 1.5 * (i % 4) + r.normal() * .1, -1.5 + 1.5 * (i // 4) + r.normal() * .1, 0]) for i in range(12)]; return S, look(place3(plate(C), rotm(0, .3, .15), 56, [150, 109, 0]), S)
def p14(r):   # the wall is bent before it is looked at
    s = plate(pushes(r, 9), .3, warp=lambda p: np.stack([p[:, 0], p[:, 1], p[:, 2] - .7 * np.cos(p[:, 0] * .9 + p[:, 1] * .5)], 1)); return S, look(place3(s, rotm(.1, .7, .1), 58, [150, 109, 0]), S)
def p15(r):   # as p07 but coarse, with nothing polished
    s = plate(pushes(r, 9), .6, n=62); q = place3(s, rotm(.06, .4, .2), 56, [150, 109, 0]); q.crz = [c for g in np.unique(q.lab) for c in q.level(np.where(q.lab == g, 1., -1.) * (.3 + .7 * r.random(len(q.v))), 0)]; return S, look(q, S, eps=3)
def p16(r):   # interlocked: a and b both walls, each with the other's hole, a little too small
    a, b = ext(outline(r, "soft|cut"), np.eye(3)), ext(outline(r, "tool|soft"), AX[1] @ anyR(r, .25)); w = (a & slab(.35)) | (b & slab(.35).at([0, 0, 0], AX[1])) | (ext(outline(r, "arch"), AX[2] @ anyR(r, .2)) & slab(.25).at([0, 0, 0], AX[2])); w = w - (a & b).scale(.7); return S, look(fit(mk(w, 180), cam(r), S, .92), S)
def p17(r):   # the cores again, few and coarse, each one a heavy lump
    qs = []; R = rotm(.1, .6, .3)
    for c in pushes(r, 6, k=(.9, 1.5), area=(2., 1.4)):
        z = Solid(c & box(3.2, 2.3, U(r, .3, 1.1)), [3.3, 2.4, 1.25], 64); z.crz = []; q = place3(z, R, 56, [150, 109, 0]); q.crz = [w for g in np.unique(q.lab) for w in q.level(np.where(q.lab == g, 1., -1.) * (.3 + .7 * r.random(len(q.v))), 0)]; qs.append(q)
    return S, look(qs, S, eps=3)
def p18(r):   # three plates through each other, so large that the sheet is among them; what is covered stays, thin
    q = p16_solid(r); return S, look(fit(q, rrot(r), S, 1.7), S, thin_=.15)
def p16_solid(r):
    a, b, c = (ext(outline(r, k), M) for k, M in (("soft|cut", np.eye(3)), ("tool|soft", AX[1] @ anyR(r, .25)), ("arch|tool", AX[2] @ anyR(r, .2)))); w = (a & slab(.35)) | (b & slab(.35).at([0, 0, 0], AX[1])) | (c & slab(.25).at([0, 0, 0], AX[2])); return mk(w - (a & b).scale(.7), 180)
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); fn, sd = nm.split("-")
        try: sz, o = globals()[fn](np.random.default_rng(int(sd))); save("solids", "o-" + nm, crop(o, sz), sz, int(sd), {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
