"""The same picture, six ways to move a pen. Same inks where possible: night, petrol, bone.
f1 long strokes that break where the light is | f2 three directions, one per tone | f3 a 3 mm pen for the mass, a fine one for the turning tones
f4 long strokes along the form | f5 dabs | f6 a line that wanders and hardly ever lifts"""
from r20_skin_pic import *
from numba import njit
N_, P_, B_ = "#2B2440", "#4C7C86", "#D6CDBE"
def vdc(k):
    v, d = 0., .5
    while k: v += d * (k & 1); k >>= 1; d *= .5
    return v
def bil(q, p): return map_coordinates(q, [p[:, 1] / .5 - .5, p[:, 0] / .5 - .5], order=1, mode="constant")
def hatch(p, T, ang, pitch, w, c, lo, hi, least=6., bridge=3., seed=0, bow=10., jit=.18, reg=None, cut=None):
    "Long lines side by side, never quite parallel. Every line has its own threshold between lo and hi and exists only where the picture is darker than that."
    r = np.random.default_rng(seed); u = A([np.cos(ang), np.sin(ang)]); v = A([-u[1], u[0]]); c0 = A(ST) / 2; R = np.hypot(*ST) / 2 + 25; s = np.arange(-R, R, .5); out = []; n = int(R / pitch); f = [(r.uniform(150, 420), r.uniform(0, 6.3), r.uniform(.4, 1)) for _ in range(3)]; g = (reg if reg is not None else p.area).buffer(-w * .5); shapely.prepare(g); perm = r.permutation(8)
    for k in range(-n, n + 1):
        o = k * pitch + r.normal() * jit * pitch; b = sum(a * np.sin(s / l + ph + o / 170.) for l, ph, a in f) * bow / 3 + gaussian_filter1d(r.normal(size=len(s)), 40) * 1.2 * pitch; q = c0 + s[:, None] * u + (o + b)[:, None] * v; ok = (q[:, 0] > 8) & (q[:, 0] < ST[0] - 8) & (q[:, 1] > 8) & (q[:, 1] < ST[1] - 8)
        if ok.sum() < 8: continue
        th = lo + (hi - lo) * ((vdc(k + n) + .125 * r.random()) % 1.) + gaussian_filter1d(r.normal(size=len(s)), 10) * .12 * (hi - lo) * 4; ins = np.zeros(len(s), bool); ins[ok] = shapely.contains_xy(g, *q[ok].T); m = ins & (bil(T, q) > th); e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); runs = [list(z) for z in zip(e[::2], e[1::2])]; J = []
        for z in runs:
            if J and (z[0] - J[-1][1]) * .5 < bridge and ins[J[-1][1]:z[0]].all(): J[-1][1] = z[1]
            else: J.append(z)
        for a, z in J:
            while cut and (z - a) * .5 > cut * 1.4: l = int(cut * r.uniform(.6, 1.3) * 2); out.append(line(q[a:a + l], w, c, .02)); a += l + int(r.integers(1, 3))
            if (z - a) * .5 >= least * r.uniform(.7, 1.3) or (z - a > 2 and (a == 0 or not ins[a - 1]) and (z >= len(s) or not ins[z])): out.append(line(q[a:z], w, c, .02))
    return out
def rim(p, w, c, k=1, step=None):
    "The outline of the mass where it is dark, drawn along itself, inside."
    out = []
    for i in range(k):
        for q in shapely.get_parts(p.area.buffer(-w * .5 - i * (step or w * .8))):
            z = res(A(q.exterior.coords), .5); m = (bil(p.T, z) > .72); e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); out += [line(z[a:b], w, c, .02) for a, b in zip(e[::2], e[1::2]) if b - a > 12]
    return out
def f1(p):
    T = p.T * (1 + .05 * p.M.fract(40, 3, 3)); a = -.42; S = hatch(p, T, a + .05, 1.35, 1.5, B_, .16, .50, 14, 6, 1, reg=p.area) if False else []
    S += hatch(p, T, a + .035, 1.5, .7, P_, .20, .62, 9, 5, 2); S += hatch(p, T, a, .74, .7, N_, .17, .93, 7, 3.5, 3); S += hatch(p, T, a - .03, 1.25, .7, N_, .80, .97, 12, 5, 4); return S
def f2(p):
    T = p.T * (1 + .05 * p.M.fract(40, 3, 3)); return hatch(p, T * (p.T < .86), .30, 1.7, 1.5, B_, .13, .34, 12, 8, 1) + hatch(p, T, 1.25, 1.25, .7, P_, .34, .58, 8, 5, 2, reg=p.area.buffer(-.5)) + hatch(p, T, -.55, 1.0, .7, N_, .50, .76, 7, 4, 3) + hatch(p, T, .62, 1.05, .7, N_, .74, .95, 7, 4, 4)
def core_(p, lev, w):
    "The dark as one clean area, its inner edges as smooth as its outer ones, and a wide pen that goes round it once."
    q = p.area.difference(unary_union([p.light, *[shapely.make_valid(shapely.Polygon(z)) for z in light_holes(p, lev)]])).buffer(-w * .5).buffer(w * .5); q = unary_union([z for z in shapely.get_parts(q) if z.area > 60]); S = []
    for z in shapely.get_parts(q.buffer(-w * .5)):
        if z.geom_type == "Polygon" and not z.is_empty:
            for c in (z.exterior, *z.interiors): S.append(line(res(A(c.coords), .5), w, N_, .02))
    return q, S
def light_holes(p, lev):
    import contourpy
    m = gaussian_filter(np.where((p.M.inside(p.mass) > .5) & (p.M.on > .5), p.T, 1.), 3); m = np.pad(m[1:-1, 1:-1], 1, constant_values=1.); g = contourpy.contour_generator(p.M.x, p.M.y, m, fill_type="OuterOffset"); pts, off = g.filled(-1., lev); return [z[o[0]:o[1]] for z, o in zip(pts, off)]
def f3(p):
    T = p.T * (1 + .04 * p.M.fract(40, 3, 3)); q, S = core_(p, .90, 3.); near = 0 * T; out = p.area.difference(q.buffer(-.5)).buffer(-.6).buffer(.6); S += hatch(p, 1. - 0 * T, -.42, 2.66, 3., N_, .4, .6, 6, 5, 3, jit=.03, bow=9, reg=q.buffer(-1.4))
    S = S + clip(hatch(p, T * (near < .5), .48, .74, .4, N_, .16, .92, 6, 3, 4) + hatch(p, T * (near < .5), -.42, .62, .4, N_, .66, .96, 6, 3, 6) + hatch(p, T * (near < .5), -.07, 1.9, 1., P_, .30, .80, 9, 5, 5), out)
    return [s for s in S if s['w'] > 2 or along(s['p'])[-1] > 2.5]
def form(p):
    h = gaussian_filter(p.H, 40); gy, gx = np.gradient(h); an = np.arctan2(gy, gx) + np.pi / 2; z = np.exp(-((np.hypot(gx, gy)) / .05) ** 2); an = mix(an, -.42 + 0 * an, np.clip(z, 0, 1)); c, s = gaussian_filter(np.cos(2 * an) + 1.05 * np.cos(-.84), 60), gaussian_filter(np.sin(2 * an) + 1.05 * np.sin(-.84), 60); return .5 * np.arctan2(s, c)
def f4(p):
    an = form(p); T = np.clip((p.T - .10) / .9, 0, 1); k = T > .02; S = lay(np.clip(T * 1.0, 0, .55) * np.where(p.T > .93, .5, 1.) * k * (p.T > .16), an + .10, .7, P_, 200000, (14, 170), .05, 3, thr=.25); S += lay(np.clip((T - .16) * 1.25, 0, .98) * k, an, .7, N_, 400000, (14, 200), .05, 4, thr=.25); S += lay(np.clip((T - .75) * 2.4, 0, .5), an - .12, .7, N_, 200000, (16, 200), .05, 5, thr=.25); return ease_off(clip(S, p.area.buffer(-.35)), ST, 5, .3)
def f5(p):
    M = p.M; T = p.T; d = EDT(M.inside(p.area) > .5) * .5; gy, gx = np.gradient(gaussian_filter(d, 3)); tan = np.arctan2(gy, gx) + np.pi / 2; an = mix(-.5 + .75 * M.noise(16, 5), tan, np.exp(-(d / 4.) ** 2)); reg = lambda w: p.area.buffer(-w * .5)
    S = clip(lay(np.clip((T - .17) * 1.9, 0, .60) * (T < .74), an + .6, 3., B_, 90000, (4, 11), .3, 2, thr=.2), reg(3.)); S = S if True else []
    S += clip(lay(np.clip((T - .28) * 1.5, 0, .60) * (T < .93), an + .3, 2., P_, 120000, (3, 10), .3, 3, thr=.2), reg(2.)); S += clip(lay(np.clip((T - .42) * 1.9, 0, 1.) * (T < .97), an, 1., N_, 160000, (4, 15), .3, 4, thr=.2), reg(1.)); S += clip(lay(np.clip((T - .82) * 6, 0, .86), an, 3., N_, 90000, (5, 24), .3, 5, thr=.2), reg(3.)); return core_(p, .88, 3.)[1] + ease_off([s for s in S if along(s["p"])[-1] > 1.2], ST, 4, .35)
@njit(cache=True)
def _walk(R, w, step, seed, nmax, lift, curl):
    np.random.seed(seed); J, I = R.shape; h = .5; out = np.empty((nmax, 2), np.float32); cut = np.zeros(nmax, np.uint8); rr = int(np.ceil(w / 2 / h)); n = 0; cs = 24; cj, ci = J // cs + 1, I // cs + 1; x = y = -1.; th = 0.; kv = 0.; look = np.array([.8, 1.6, 2.6, 4., 6., 9.]); bad = 0; tw = 0.
    while n < nmax - 2:
        need = x < 0; best = -9.; bk = 0.
        if not need:
            for q in range(13):
                k = (q - 6) / 6. * curl; s = 0.
                for l in look:
                    a = th + k * min(l, 4.) / step * .5; i, j = int((x + l * np.cos(a)) / h), int((y + l * np.sin(a)) / h); s += (R[j, i] if 0 <= i < I and 0 <= j < J else -2.) / (1 + .25 * l)
                s -= .45 * abs(k - kv) / curl; s -= 1.6 * max(0., abs(tw + 3 * k) - 1.5); s += .25 * np.random.random()
                if s > best: best = s; bk = k
            i, j = int(x / h), int(y / h)
            if best < .10: bad += 1
            else: bad = 0
            if bad > 4: need = True
        if need:
            bs = 1e18; bx = by = -1.
            for _ in range(2500):
                if x >= 0 and np.random.random() < .75: ii, jj = int(x / h + np.random.normal() * 30), int(y / h + np.random.normal() * 30)
                else: ii, jj = np.random.randint(0, I), np.random.randint(0, J)
                if 0 <= ii < I and 0 <= jj < J and R[jj, ii] > .42:
                    d = np.hypot(ii * h - x, jj * h - y) if x >= 0 else 0.
                    if d < bs: bs = d; bx, by = ii * h, jj * h
            if bx < 0: break
            join = x >= 0 and bs < lift
            if join:
                for l in range(1, 8): 
                    if R[int((y + (by - y) * l / 8) / h), int((x + (bx - x) * l / 8) / h)] < -.08: join = False
            if not join: cut[n] = 1
            else: th = np.arctan2(by - y, bx - x)
            x, y = bx, by; bad = 0
            if not join: th = np.random.random() * 6.283
        else:
            kv = .6 * kv + .4 * bk; th += kv; tw = .92 * tw + kv; x += step * np.cos(th); y += step * np.sin(th)
            if not (0 <= int(x / h) < I and 0 <= int(y / h) < J) or R[int(y / h), int(x / h)] < -1.5: x -= step * np.cos(th); y -= step * np.sin(th); th += 2.2 + np.random.random() * 1.8; bad += 2; continue
        out[n, 0] = x; out[n, 1] = y; n += 1; i, j = int(x / h), int(y / h)
        for a in range(-rr, rr + 1):
            for b in range(-rr, rr + 1):
                if a * a + b * b <= (w / 2 / h + .3) ** 2 and 0 <= j + a < J and 0 <= i + b < I: R[j + a, i + b] -= step / w * .55
    return out[:n], cut[:n]
def wander(p, T, w, c, seed, lift=4.5, curl=.30, step=.7, n=600000):
    g = p.area.buffer(-w * .5); R = np.where(p.M.inside(g) > .5, T, -2.).astype(np.float32); q, cut = _walk(R, w, step, seed, n, lift, curl); e = np.r_[np.flatnonzero(cut), len(q)]; out = []
    for a, b in zip(e[:-1], e[1:]):
        if b - a > 8: z = q[a:b].astype(float); z = np.c_[gaussian_filter1d(z[:, 0], .8, mode="nearest"), gaussian_filter1d(z[:, 1], .8, mode="nearest")]; out.append(line(z, w, c, .03))
    done = []; Q = gaussian_filter(p.T, 3)                                        # no loose ends hanging into the light
    for s in clip(out, g.buffer(.05)):
        z = res(s["p"], .5); m = bil(Q, z) > .25; e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); done += [line(z[a:b], w, c, .02) for a, b in zip(e[::2], e[1::2]) if b - a > 16]
    return done
def f6(p):
    T = p.T; return wander(p, np.clip((T - .26) * 1.05, -.5, .55), .7, P_, 3) + wander(p, np.clip((T - .17) * 1.45, -.5, 1.15), .7, N_, 4)
B0 = ((140, 190), (230, 320), (150, 440))
def draw(n): p = picture(); S = globals()[n](p); return L.crop(S, (9, 9, ST[0] - 18, ST[1] - 18)), ST, B0
NAMES = dict(f1=("f01-long-strokes-that-break", "One direction, strokes up to the width of the sheet; every line has its own threshold and breaks only where the light is."), f2=("f02-three-directions", "One direction and one ink per tone: bone, petrol, night, and night again across it for the dark."), f3=("f03-wide-pen-and-fine-pen", "A 3 mm pen for the mass, once and once round its edge; a 0.4 pen only where the tone turns."), f4=("f04-along-the-form", "Long strokes that follow the fold and are dropped where it gets light."), f5=("f05-dabs", "Short dabs of a 3 mm and a 2 mm pen, a 1 mm pen for the shadows."), f6=("f06-wandering-line", "A line that looks for the places that are still too light, crowds there and rarely lifts."))
def old():
    "The fill of round 19 (light got in) on this picture, only for its hours."
    p = picture(); return light(p.mass, [(p.G[0], 1., (372, 288, 80), 54)], ST, (N_, N_, B_, P_), sun=(-.75, -.55), high=.42)
if __name__ == "__main__" and sys.argv[1] == "save":
    for n in sys.argv[2:]: S, z, b = draw(n); L8.save(NAMES[n][0], S, NAMES[n][1], T20, z, dict(made_by=f"r20_skin_fills.py {n}"))
elif __name__ == "__main__" and sys.argv[1] == "old":
    import real_pen as RP; S, z, b = old(); r = RP.report(L8.check(S, z)[0], z, ppmm=4); print("old fill", {k: r[k] for k in ("hours", "lifts", "metres")})
elif __name__ == "__main__":
    for n in sys.argv[1:]: S, z, b = draw(n); L8.check(S, z); print(n, "strokes", len(S)); show(n, S, T20, z, [(x, y, 60, 45) for x, y in b])
