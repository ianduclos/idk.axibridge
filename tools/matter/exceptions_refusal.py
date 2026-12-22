"""The Ordinance of Refusals (law2.md), built literally. Every line is ruled; nothing here is a hand.

A sheet of rectangles that are never drawn, and one open line far too large for any of them,
laid whole on each. A rectangle shows its border only where the line went out of it.
"""
import numpy as np

W, H = 300.0, 218.0


def rot(a):
    c, s = np.cos(np.radians(a)), np.sin(np.radians(a))
    return np.array([[c, s], [-s, c]])


def apportion(r, lots, size, vacancy, setback):
    pieces = [(10.0, 10.0, size[0] - 10, size[1] - 10)]
    while len(pieces) < lots:
        area = np.array([(c - a) * (d - b) for a, b, c, d in pieces])
        a, b, c, d = pieces.pop(int(r.choice(len(pieces), p=area / area.sum())))
        t = r.uniform(0.3, 0.7)
        if c - a >= d - b:
            m = a + t * (c - a)
            pieces += [(a, b, m, d), (m, b, c, d)]
        else:
            m = b + t * (d - b)
            pieces += [(a, b, c, m), (a, m, c, d)]
    out = []
    for a, b, c, d in pieces:
        s = r.uniform(*setback, 4)
        q = (a + s[0], b + s[1], c - s[2], d - s[3])
        if r.random() >= vacancy and q[2] - q[0] > 2 and q[3] - q[1] > 2:
            out.append(q)
    if not out:                                            # a Waste with no Holding serves no Deed
        a, b, c, d = pieces[int(r.integers(0, len(pieces)))]
        out = [(a + 8, b + 8, c - 8, d - 8)]
    return out


def deed(r, legs, need, leg=(25.0, 170.0)):
    """Art. 5 to 7. Drawn up until it is too large; if no such Deed can be had, the largest found."""
    best, score = None, -1
    for _ in range(4000):
        h = np.radians(r.uniform(0, 360) + np.r_[0, np.cumsum(r.choice([-1, 1], legs - 1) * r.uniform(20, 160, legs - 1))])
        p = np.r_[[[0, 0]], np.cumsum(r.uniform(*leg, legs)[:, None] * np.c_[np.cos(h), np.sin(h)], 0)]
        s = (np.ptp(p, axis=0) / need).min()
        if np.linalg.norm(p[-1]) < 30:
            continue
        if s >= 1:
            return p
        if s > score:
            best, score = p, s
    return best


def cut(p, box):
    out = [p[0]]
    for a, b in zip(p[:-1], p[1:]):
        ts = [1.0]
        for k in (0, 1):
            for lim in (box[k], box[k + 2]):
                if (a[k] - lim) * (b[k] - lim) < 0:
                    ts.append((lim - a[k]) / (b[k] - a[k]))
        out += [a + t * (b - a) for t in sorted(ts)]
    return np.array(out)


def around(box, q):
    """Once round the whole boundary from the point of refusal and back to it (Art. 12)."""
    x0, y0, x1, y1 = box
    c = [np.array(v) for v in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    d = [abs(q[1] - y0), abs(q[0] - x1), abs(q[1] - y1), abs(q[0] - x0)]
    k = int(np.argmin(d))
    return [q] + [c[(k + 1 + i) % 4] for i in range(4)] + [q]


def serve(box, services, patience):
    """Serve the Deed on one Holding at each hearing. patience None is never."""
    lo, hi = np.array(box[:2]), np.array(box[2:])
    out, refused, wound = [], 0, False
    for p in services:
        q = cut(p, box)
        line, was_out = [np.clip(q[0], lo, hi)], False
        for a, b in zip(q[:-1], q[1:]):
            m = (a + b) / 2
            outside = bool((m < lo - 1e-9).any() or (m > hi + 1e-9).any())
            if outside and not was_out:
                refused += 1
                if patience is not None and refused >= patience:
                    line += around(box, np.clip(a, lo, hi))
                    wound = True
                    break
                if refused >= 2:                           # the pen rises where the Deed goes out
                    out.append(line)
                    line = []
            if outside and refused == 1:
                line.append(np.clip(b, lo, hi))
            elif not outside:
                if not line:
                    line = [a]
                line.append(b)
            was_out = outside
        out.append(line)
        if wound:
            break
    clean = []
    for l in out:
        l = np.array(l)
        if len(l) > 1:
            l = l[np.r_[True, np.abs(np.diff(l, axis=0)).sum(1) > 1e-6]]
        if len(l) > 1:
            clean.append(l)
    return clean, refused, wound


def sheet(seed, lots=6, vacancy=0.25, legs=7, reach=1.6, hearings=2, adjournment=3.0, patience=3, door=None,
          setback=(3.0, 16.0), size=(W, H), clinamen=True, leg=(25.0, 170.0), joint=0,
          winding=None, encroach=14.0, info=None):
    """joint: which point of the Deed stands on the door (0 is the first). winding: most Holdings that may be wound up."""
    r = np.random.default_rng(seed)
    hold = apportion(r, lots, size, vacancy, setback)
    dims = np.array([(c - a, d - b) for a, b, c, d in hold])
    live = [i for i in range(len(hold)) if dims[i].min() >= encroach]
    D = deed(r, legs, reach * dims[live or slice(None)].max(0), leg)
    D = D - D[min(joint, len(D) - 1)]
    u = np.array(door if door is not None else r.uniform(0.1, 0.9, 2))
    b = np.radians(r.uniform(0, 360))
    adj = adjournment * np.array([np.cos(b), np.sin(b)])
    turned, a = None, 0.0
    if clinamen and len(live) >= 3:                        # Art. 19
        big = max(live, key=lambda i: dims[i].prod())
        pool = [i for i in live[1:-1] if i != big] or live[1:-1]
        turned, a = int(r.choice(pool)), r.uniform(3, 9) * r.choice([-1, 1])
    strokes, log = [], []
    for i, box in enumerate(hold):
        if i not in live:                                  # Art. 17
            x0, y0, x1, y1 = box
            strokes.append(np.array([(x0, y0), (x1, y1)] if r.random() < 0.5 else [(x0, y1), (x1, y0)]))
            log.append("struck")
            continue
        at = np.array(box[:2]) + u * dims[i]
        d = D @ rot(a) if i == turned else D
        spent = winding is not None and sum(x[1] == "wound up" for x in log if x != "struck") >= winding
        s, n, w = serve(box, [d + at + k * adj for k in range(hearings)], None if spent else patience)
        strokes += s
        log.append((n, "wound up" if w else "stands"))
    if info is not None:
        info.update(holdings=log, extent=(np.ptp(D, axis=0) / dims.max(0)).round(2).tolist())
    return strokes


def register(seed):
    """What one sheet of the Registry is apportioned (Q1 to Q5)."""
    r = np.random.default_rng([seed, 1066])
    k = dict(lots=int(r.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 18, 24])), vacancy=float(r.uniform(0, 0.5)),
             legs=int(r.integers(3, 13)), reach=float(1.2 * 5 ** r.random() ** 1.5), hearings=int(r.choice([1, 1, 2, 3, 4])),
             adjournment=float(r.uniform(1.5, 7)), patience=int(r.integers(2, 7)) if r.random() < 0.75 else None,
             winding=1, encroach=22.0)
    if r.random() < 0.1:                                   # Q3: the solitary Holding, heard without limit
        k.update(lots=int(r.integers(1, 5)), vacancy=1.0, hearings=int(r.integers(12, 61)),
                 adjournment=float(r.uniform(1.5, 3)), patience=None)
    k["joint"] = 0 if r.random() < 1 / 6 else int(r.integers(1, max(2, k["legs"])))
    return k
