"""almost: the hand (gaits), the paper, and the viewer. No picture is made here."""
import json, subprocess, sys, tempfile, os
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
import ink
pi = np.pi
EYE = ink.ROOT / "almost/eye"
GENERIC = set("""art illustrations document printed_page handwriting chart diagram material structure tool machine animal
arthropods recreation sport sports_equipment utensil tableware appliance container decoration light food plant outdoor sky land
conveyance vehicle people adult music screenshot map textile housewares office_supplies toy optical_equipment furniture
clothing wood_processed games fruit vegetable watercraft aircraft mammal bird_other celestial_body headgear footwear
consumer_electronics electronics cord map painting liquid water blue_sky night_sky seasonings herb night_sky building carton
interior_room kitchenware raw_metal""".split())


class Eye:
    """The machine that names things. read(list of PIL images) -> list of {label: p}, generic words removed."""
    def __init__(s):
        s.p = subprocess.Popen([str(EYE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        s.d = tempfile.TemporaryDirectory(); s.n = 0
    def raw(s, ims, full=False):
        out = []
        for im in ims:
            f = f"{s.d.name}/{s.n % 64}.png"; s.n += 1
            im.convert("RGB").save(f, compress_level=1)
            s.p.stdin.write(("full:" if full else "") + f + "\n"); s.p.stdin.flush()
            out.append(json.loads(s.p.stdout.readline()))
        return out
    def read(s, ims):
        return [leaves(o["top"]) for o in s.raw(ims)]


def leaves(top): return {k: v for k, v in top.items() if k not in GENERIC}


def rs(p, d=.6):
    p = np.asarray(p, float); s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    if s[-1] < d: return p[[0, -1]]
    u = np.linspace(0, s[-1], max(2, int(s[-1] / d)))
    return np.c_[np.interp(u, s, p[:, 0]), np.interp(u, s, p[:, 1])]


class Paper:
    """Low-resolution memory of the sheet, for looking."""
    def __init__(s, size, k=3.0):
        s.size, s.k = size, k
        s.im = Image.new("L", (int(size[0] * k), int(size[1] * k)), 252)
    def put(s, p, w, im=None):
        im = im or s.im
        ImageDraw.Draw(im).line([tuple(v) for v in np.asarray(p) * s.k], fill=15, width=max(1, round(w * s.k)), joint="curve"); return im
    def look(s, extra=(), c=None, r=None, px=300):
        im = s.im.copy()
        for p, w in extra: s.put(p, w, im)
        if c is not None:
            b = [int((c[0] - r) * s.k), int((c[1] - r) * s.k), int((c[0] + r) * s.k), int((c[1] + r) * s.k)]
            q = Image.new("L", (b[2] - b[0], b[3] - b[1]), 252); q.paste(im, (-b[0], -b[1])); im = q
        im.thumbnail((px, px), Image.LANCZOS) if max(im.size) > px else None
        return im


def turn(p, a): c, s = np.cos(a), np.sin(a); return p @ np.array([[c, s], [-s, c]])


# --- the hand: each gait returns points from (0,0) heading +x -----------------------------------
def g_rule(r): return np.array([[0, 0], [r.uniform(20, 170), 0.]])
def g_step(r):
    p = [[0, 0]]; x = r.uniform(4, 22); y = r.uniform(4, 22) * r.choice([-1, 1])
    for i in range(r.integers(2, 7)): p += [[p[-1][0] + x * r.uniform(.6, 1.5), p[-1][1]]]; p += [[p[-1][0], p[-1][1] + y]]
    return np.array(p, float)
def g_arc(r):
    R = r.uniform(12, 90); a = np.linspace(0, r.uniform(.6, 4.6), 90); s = r.choice([-1, 1]); return np.c_[R * np.sin(a), s * R * (1 - np.cos(a))]
def g_loop(r):
    a = np.linspace(0, 2 * pi * r.uniform(.9, 3.2), 300); R = r.uniform(4, 22) * np.linspace(1, r.uniform(.3, 1.8), 300); dr = r.uniform(-1.5, 3)
    return np.c_[R * np.sin(a) + dr * a, r.choice([-1, 1]) * (R - R * np.cos(a))]
def g_teeth(r):
    n = r.integers(4, 16); h = r.uniform(4, 26); w = r.uniform(1.5, 7); p = [[0, 0]]; g = r.uniform(.85, 1.15)
    for i in range(n): p += [[p[-1][0] + w * r.uniform(.6, 1.4), (h * g ** i if i % 2 == 0 else 0) * r.uniform(.85, 1.1)]]
    return np.array(p, float)
def g_sway(r):
    n = 260; t = np.linspace(0, 1, n); h = np.cumsum(np.convolve(r.normal(0, 1, n + 40), np.hanning(41), "valid")) * r.uniform(.008, .03)
    L = r.uniform(40, 170) / n; return np.c_[np.cumsum(np.cos(h)), np.cumsum(np.sin(h))] * L
def g_ravel(r):
    n = 500; h = np.convolve(r.normal(0, 1, n + 14), np.hanning(15), "valid") * r.uniform(.35, .75); L = r.uniform(60, 180) / n
    return np.c_[np.cumsum(np.cos(h)), np.cumsum(np.sin(h))] * L
def g_hook(r):
    a, b = r.uniform(12, 90), r.uniform(5, 40); q = r.uniform(1.7, 2.9) * r.choice([-1, 1]); return np.array([[0, 0], [a, 0], [a + b * np.cos(q), b * np.sin(q)]])
def g_leaf(r):
    L = r.uniform(18, 80); f = r.uniform(.1, .45); t = np.linspace(0, 1, 60); y = np.sin(pi * t ** r.uniform(.6, 1.5)) * L * f
    return np.r_[np.c_[t * L, y], np.c_[t[::-1] * L, -y[::-1] * r.uniform(.3, 1)]]
GAITS = dict(rule=g_rule, step=g_step, arc=g_arc, loop=g_loop, teeth=g_teeth, sway=g_sway, ravel=g_ravel, hook=g_hook, leaf=g_leaf)


def inside(p, size, m=9): return p[:, 0].min() > m and p[:, 1].min() > m and p[:, 0].max() < size[0] - m and p[:, 1].max() < size[1] - m


def continue_from(r, head, ang, size, past=None, gaits=None, quote=.35, scale=1.0, tries=60):
    """One possible next stretch of line. With chance `quote` it is a stretch of the line's own past, moved, mirrored or resized."""
    for _ in range(tries):
        if past is not None and len(past) > 150 and r.random() < quote:
            n = int(r.uniform(60, min(420, len(past) - 1))); i = r.integers(0, len(past) - n); q = past[i:i + n] - past[i]
            if r.random() < .5: q = q[::-1] - q[-1]
            if r.random() < .6: q = q * [1, -1]
            q = q * r.choice([.4, .7, 1, 1, 1.6]); d = q[min(8, n - 1)]; q = turn(q, -np.arctan2(d[1], d[0])); g = "quote"
        else:
            g = r.choice(gaits or list(GAITS)); q = GAITS[g](r) * scale
        q = rs(turn(q, ang + r.choice([0, 0, r.normal(0, .5), r.uniform(-pi, pi)])) + head)
        if inside(q, size): return q, g
    return None, None


def heading(p): d = p[-1] - p[-min(5, len(p))]; return np.arctan2(d[1], d[0])
