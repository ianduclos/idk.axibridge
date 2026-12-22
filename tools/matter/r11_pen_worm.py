"""Grazing pens. Each pen keeps beside what is already drawn, never touches it, and turns back when it has gone far enough.
Rules after what is told of fossil feeding trails: stay near the old trail, don't cross it, make U-turns. The order of drawing is the drawing."""
from r11_pen_lib import *
import numba as nb
R = .5                       # mm per cell
@nb.njit(cache=True)
def clear(age, x, y, mine, rad):
    n = int(rad / R) + 1; cx, cy = x / R, y / R; ix, iy = int(cx), int(cy); best = rad * rad; h, w = age.shape
    for j in range(max(0, iy - n), min(h, iy + n + 1)):
        for i in range(max(0, ix - n), min(w, ix + n + 1)):
            a = age[j, i]
            if a > 0 and a <= mine:
                d = ((i + .5 - cx) ** 2 + (j + .5 - cy) ** 2) * R * R
                if d < best: best = d
    if x < rad or y < rad or x > w * R - rad or y > h * R - rad: best = min(best, max(0., min(x, y, w * R - x, h * R - y)) ** 2)
    return np.sqrt(best)
@nb.njit(cache=True)
def roll(age, x, y, h, k, now, g, look):
    "Go on along one curve: how far until something is hit, and how badly it keeps its distance on the way."
    bad = 0.; m = 0; keep = now - int(2.3 * g)
    for i in range(1, look + 1):
        h += k; x += np.cos(h); y += np.sin(h); c = clear(age, x, y, keep + i, 2.1 * g)
        if c < .86 * g: return m, bad / max(1, m)
        bad += abs(c - g) * (1.6 if c < g else 1.); m += 1
    return m, bad / m
@nb.njit(cache=True)
def go(age, who, S, now, steps, out):
    """One turn of one pen. S: x, y, head, gap, tight, loose, run, gone, side, uturn, curl, id, nerve, weight-of-staying-near"""
    x, y, h, g, tight, loose, run, gone, side, ut, curl, me, nerve, near = S; n = 0; k0 = 0.
    for _ in range(steps):
        look = int(4 * g); best = 1e9; bk = 0.
        if run > 0 and gone > run and ut <= 0:
            a, _b = roll(age, x, y, h, tight, now, g, int(4 * g)); b, _b = roll(age, x, y, h, -tight, now, g, int(4 * g)); side = 1. if a > b else (-1. if b > a else -side); ut = np.pi / tight; gone = 0.
        for t in range(-6, 7):
            k = tight * t / 6 * abs(t / 6) ** .3; m, bad = roll(age, x, y, h, k, now, g, look)
            if m < 1: continue
            e = (look - m) * 1.5 / look * 6 + near * bad + loose * abs(k - k0)
            if ut > 0: e += 6 * abs(k - side * tight)
            else: e += .8 * abs(k - side * curl) + nerve * np.random.random()
            if e < best: best = e; bk = k
        if best > 1e8: S[:] = np.array([x, y, h, g, tight, loose, run, gone, side, ut, curl, me, nerve, near]); return n, now, True
        h += bk; k0 = bk; x += np.cos(h); y += np.sin(h); ut -= 1; gone += 1; now += 1
        j, i = int(y / R), int(x / R); age[j, i] = now; who[j, i] = me; out[n, 0] = x; out[n, 1] = y; n += 1
    S[:] = np.array([x, y, h, g, tight, loose, run, gone, side, ut, curl, me, nerve, near]); return n, now, False
@nb.njit(cache=True)
def land(age, x, y, g, now, tries, snug):
    "Nearest place with room for a pen, searched outward from where it stopped; snug keeps it beside something."
    h, w = age.shape; reach = 2. * g; done = 0
    while reach < (h + w) * R:
        for _ in range(tries):
            a = np.random.random() * 6.2832; d = reach * (.6 + .4 * np.random.random()); u, v = x + d * np.cos(a), y + d * np.sin(a)
            if u < 1 or v < 1 or u > w * R - 1 or v > h * R - 1 or age[int(v / R), int(u / R)] > 0: continue
            c = clear(age, u, v, now, 1.6 * g)
            if c > .95 * g and (not snug or c < 1.5 * g):
                bh, bm = 0., 0
                for t in range(16):
                    m, _b = roll(age, u, v, t * .3927, 0., now, g, int(6 * g))
                    if m > bm: bm, bh = m, t * .3927
                if bm > 2 * g: return u, v, bh
        reach *= 1.35
    return -1., -1., 0.
@nb.njit(cache=True)
def dice(n): np.random.seed(n)   # numba keeps its own; without this no run can be repeated
def ground(W, H, m=14, blocked=None):
    age = np.zeros((int(H / R), int(W / R)), np.int32); b = int(m / R); age[:b] = age[-b:] = 1; age[:, :b] = age[:, -b:] = 1
    if blocked is not None:
        x, y = np.meshgrid((np.arange(age.shape[1]) + .5) * R, (np.arange(age.shape[0]) + .5) * R); age[blocked(np.c_[x.ravel(), y.ravel()]).reshape(age.shape)] = 1
    return age, np.zeros(age.shape, np.int8)
def graze(age, who, worms, total, least=12., secs=45, seed=1):
    """worms: dicts c, w, at, head + gap, tight, loose, run, side, curl, nerve, near, pace (mm a turn), lands (times it may lift and land), start (mm drawn by all before it comes), life (age 0..1 -> run), leap ('near' or 'far')."""
    dice(seed); now = 10; got = []; t0 = time.time(); r = np.random.default_rng(len(worms))
    for i, w in enumerate(worms):
        g = w.get("gap", 2.4); w["S"] = A([*w["at"], w["head"], g, w.get("tight", 1 / (.58 * g)), w.get("loose", 1.), w.get("run", 0), 0, w.get("side", 1), 0, w.get("curl", 0.), i + 1, w.get("nerve", 0.), w.get("near", 1.)], float); w["t"] = [A([w["at"]], float)]; w["on"] = True; w["left"] = w.get("lands", 0)
    while now < total and time.time() - t0 < secs and any(w["on"] for w in worms):
        for w in worms:
            if not w["on"] or (now < w.get("start", 0) and any(v["on"] and now >= v.get("start", 0) for v in worms)): continue
            if w.get("start") and not w.get("came"): z = land(age, *w["S"][:2], w["S"][3], now, 200, False); w["came"] = True; w["S"][:3] = z; w["t"] = [A([z[:2]])]
            if w.get("life"): w["S"][6] = w["life"](min(1., now / total))
            buf = np.zeros((w.get("pace", 200), 2)); n, now, stuck = go(age, who, w["S"], now, len(buf), buf); w["t"].append(buf[:n].copy())
            if stuck:
                got.append((w, np.vstack(w["t"]))); w["left"] -= 1; z = land(age, *w["S"][:2], w["S"][3], now, 60, w.get("leap", "near") == "near")
                if w["left"] < 0 or z[0] < 0: w["on"] = False; w["t"] = []; continue
                q = A(z[:2]); w["S"][:3] = z; w["S"][7] = 0; w["S"][9] = 0; w["t"] = [q[None]]
    for w in worms:
        if w["t"]: got.append((w, np.vstack(w["t"])))
    return [(w, nd.gaussian_filter1d(t, .7, axis=0, mode="nearest")) for w, t in got if len(t) > least], now
