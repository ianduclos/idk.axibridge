"""xray: materials. A carrier line crosses the sheet, a waveform rides on it; masks decide where it is allowed to be."""
from xray_things import *
def carrier(size, ang, gap, wave="flat", amp=1., wl=3., jitter=0, rng=None, mod=None, step=.25):
    """full-sheet family of lines at angle ang (deg). mod(x,y)->0..1 scales the waveform"""
    a = np.radians(ang); d = np.array([np.cos(a), np.sin(a)]); n = np.array([-d[1], d[0]]); L = np.hypot(*size) / 2 + 5; c = np.array(size) / 2; out = []
    t = np.arange(-L, L, min(step, wl / 14)); rng = rng or np.random.default_rng(0)
    for k, o in enumerate(np.arange(-L, L, gap)):
        o = o + jitter * rng.normal(); q = c + t[:, None] * d + o * n; m = 1.0 if mod is None else mod(q[:, 0], q[:, 1]); ph = 2 * np.pi * t / wl + (k % 2) * np.pi * (wave in ("brick", "dash"))
        if wave == "flat": u, v = 0 * t, 0 * t
        elif wave == "sin": u, v = 0 * t, amp * np.sin(ph) * m
        elif wave == "loop": u, v = -amp * 1.25 * np.sin(ph) * m, amp * np.cos(ph) * m
        elif wave == "zig": u, v = 0 * t, amp * (2 / np.pi) * np.arcsin(np.sin(ph)) * m
        elif wave == "sq": u, v = 0 * t, amp * np.tanh(6 * np.sin(ph)) * m
        elif wave == "lean": u, v = amp * .9 * np.sin(ph + .6) * m, amp * np.sin(ph) * m
        elif wave == "dash":
            q2 = q; on = (np.mod(t / wl + .5 * (k % 2), 1) < .55); out += [r for l, r in runs(q2, on) if l]; continue
        out.append(q + u[:, None] * d + v[:, None] * n)
    return out
def fill(mask, px, fam, w=.25, c=INK, minlen=.8, step=.3):
    o = []
    for f in fam: o += st(clip(f, mask, px, step, minlen), w, c)
    return o
def heap(seed, names, size, k=(35, 60), box_=None, n=120):
    """things thrown in; returns placed solids"""
    r = np.random.default_rng(seed); out = []; b = box_ or (0, 0, *size)
    for i, nm in enumerate(names):
        s = solid(nm, seed * 50 + i if nm == "nothing" else 0, n); q = put(s, rrot(r), r.uniform(*k), (r.uniform(b[0], b[2]), r.uniform(b[1], b[3]))); q.name = nm; out.append(q)
    return out
