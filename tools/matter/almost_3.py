"""Probe C: dissent. One source line, many words. Each word keeps only what it needs; the reductions run side by side,
so where the words agree the line is a cable, and where they don't it frays into ruled shortcuts."""
import sys; from almost_lib import *; from almost_2 import reduce
def source(r, size, legs=16, lo=2.0, hi=75, m=12, corner=.35, follow=.25):
    """one line whose scale jumps leg by leg: it fusses, then crosses the room, and sometimes walks beside its own past"""
    S = np.array(size, float); p = S * r.uniform(.25, .75, 2); h = r.uniform(-pi, pi); out = [p]
    for l in range(legs):
        R = np.exp(r.uniform(np.log(lo), np.log(hi))); past = np.array(out)
        if l > 3 and r.random() < follow and len(past) > 400:
            n = int(r.uniform(80, 380)); i = r.integers(0, len(past) - n); q = rs(past[i:i + n], .5); d = np.gradient(q, axis=0); d /= np.hypot(*d.T)[:, None] + 1e-9
            q = q + np.c_[-d[:, 1], d[:, 0]] * r.uniform(1.5, 5) * r.choice([-1, 1]); q = q[::-1] if np.hypot(*(q[-1] - p)) < np.hypot(*(q[0] - p)) else q
            out += list(rs([p, q[0]], .5)) + list(q); p = out[-1]; d = out[-1] - out[-6]; h = np.arctan2(d[1], d[0]); continue
        if r.random() < corner: h += r.choice([-1, 1]) * r.uniform(1.2, 2.8)
        L = R * r.uniform(2, 9); n = int(min(L, 420) / .5); k = r.normal(0, 1) / R; kk = 0; square = r.random() < .22; a0 = h
        for i in range(n):
            kk += (-kk * .5 / R + r.normal(0, 1) * np.sqrt(.5 / R) * 1.5 / R); th = h
            c = S / 2 - p; e = np.abs(c / (S / 2 - m)).max()
            if e > .85: h += np.sin(np.arctan2(c[1], c[0]) - h) * .5 / max(8, min(R, 25))
            h += (k + kk) * .5; th = a0 + np.round((h - a0) / (pi / 2)) * pi / 2 if square else h
            p = np.clip(p + .5 * np.array([np.cos(th), np.sin(th)]), m * .6, S - m * .6); out.append(p)
    return np.array(out)
def words_of(eye, P, size, w, n):
    R = eye.read([Paper(size, 2.).look([(P, w)])])[0]; W = []; seen = []
    for l in sorted(R, key=lambda l: (R[l], len(l)))[::-1]:
        if any(abs(R[l] - s) < 2e-5 for s in seen): continue
        seen.append(R[l]); W.append(l)
    return W[:n], R
def normals(P):
    d = np.gradient(P, axis=0); f = np.hanning(9); d = np.c_[np.convolve(d[:, 0], f, "same"), np.convolve(d[:, 1], f, "same")]; d /= np.hypot(*d.T)[:, None] + 1e-9; return np.c_[-d[:, 1], d[:, 0]]
def dissent(seed, name, size, K=6, gap=1.0, w=.4, looks=(900,), cols=(ink.INK,), ws=None, vw=.7, src=None, **kw):
    r = np.random.default_rng(seed); eye = Eye(); P = src(r, size) if src else source(r, size, **kw); W, R = words_of(eye, P, size, vw, K); print(name, len(P), {l: round(R[l], 3) for l in W}, flush=True)
    N = normals(P); out = []; info = []
    for k, word in enumerate(W):
        Q, a, b, n, kept = reduce(eye, r, size, P, word, vw, looks=looks[k % len(looks)])
        i = _index(P, Q); O = P[i] + N[i] * (k - (len(W) - 1) / 2) * gap; info.append((word, round(a, 3), round(b, 3), round(float(kept), 2))); out.append(O)
    print('  ', info, flush=True)
    ink.save("almost", name, [dict(p=o, w=(ws[k % len(ws)] if ws else w), c=cols[k % len(cols)]) for k, o in enumerate(out)], size, seed, dict(proc="dissent", words=info, gap=gap, **kw)); return P, out, W
def _index(P, Q):
    i = []; j = 0
    for q in Q:
        while (P[j] != q).any(): j += 1
        i.append(j); j += 1
    return np.array(i)
if __name__ == "__main__":
    J = {
     "1": lambda: dissent(21, "c21-dissent-8", (300, 218), K=8, looks=(1200, 300, 700), legs=20),
     "2": lambda: dissent(22, "c22-dissent-14", (218, 300), K=14, gap=.7, w=.3, looks=(150, 900, 400), legs=18),
     "3": lambda: dissent(23, "c23-dissent-wide", (300, 218), K=6, gap=2.4, w=.5, looks=(1400, 200), legs=26),
     "4": lambda: dissent(24, "c24-dissent-pens", (240, 240), K=7, gap=1.5, ws=[1.5, .3, .3, .7, .3], looks=(900, 200, 1500), legs=22),
     "5": lambda: dissent(25, "c25-dissent-impatient", (300, 150), K=10, gap=1.0, w=.35, looks=(60, 120, 1500), legs=24, hi=120)}
    for a in sys.argv[1:]: J[a]()
