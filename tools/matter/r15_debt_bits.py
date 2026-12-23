"""R15 DEBT, probe b: lossy compression of strokes. A piece is a stretch of line `ln` mm long; it may be moved and turned, never bent or scaled.
    S, size = load("r14-built/all/a01...")      Q = pieces(S, ln, n)     code, idx = book(Q, k)     rebuild(Q, code, idx)
"""
import json
from r15_debt_lib import *
def load(f): d = json.load(open(L.OUT / (f + ".json"))); return [dict(p=A(s["p"], float), w=s["w"], c=s["c"]) for s in d["strokes"]], tuple(d["size"])
def pieces(S, ln=40., n=41):
    "Every line cut into stretches of ln mm. x: places (m, n, 2). z: the same, laid with the middle at 0 and the chord along x. pen: index of the stroke."
    X, who = [], []
    for k, s in enumerate(S):
        p = s["p"]; r = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; m = int(r[-1] // ln)
        if m < 1: continue
        t = np.linspace(0, m * ln, m * (n - 1) + 1); q = np.stack([np.interp(t, r, p[:, 0]), np.interp(t, r, p[:, 1])], 1)
        X.append(q[np.arange(m)[:, None] * (n - 1) + np.arange(n)]); who += [k] * m
    x = np.concatenate(X); return dict(x=x, who=A(who), **frame_of(x))
def frame_of(x):
    c = x.mean(1); d = (x - c[:, None]); a = d[..., 0] + 1j * d[..., 1]; ramp = np.linspace(-1, 1, x.shape[1]); th = np.angle((a * ramp).sum(1)); return dict(c=c, th=th, z=a * np.exp(-1j * th)[:, None])
def near(z, code, b=4000):
    "Nearest code for each piece after the best turn about its middle. Returns index, turn, error in mm."
    i, t, e = [], [], []; cc = (abs(code) ** 2).mean(1)
    for k in range(0, len(z), b):
        q = z[k:k + b]; m = q @ code.conj().T / z.shape[1]; d = (abs(q) ** 2).mean(1)[:, None] + cc - 2 * abs(m); j = d.argmin(1); r = np.arange(len(q)); i.append(j); t.append(np.angle(m[r, j])); e.append(np.sqrt(np.maximum(d[r, j], 0)))
    return np.concatenate(i), np.concatenate(t), np.concatenate(e)
def book(z, k, seed=1, rounds=12, sample=6000):
    "k pieces that occur in the drawing itself (medoids), found as k-means would find them."
    g = np.random.default_rng(seed); s = z[g.permutation(len(z))[:sample]]; code = s[:k].copy()
    for _ in range(rounds):
        i, t, _e = near(s, code)
        for q in range(k):
            m = i == q
            if m.sum(): mean = (s[m] * np.exp(-1j * t[m])[:, None]).mean(0); code[q] = s[near(mean[None], s)[0][0]]
    return code
def rebuild(Q, code, S, pen=None):
    i, t, e = near(Q["z"], code); w = code[i] * np.exp(1j * (t + Q["th"]))[:, None]; p = np.stack([w.real, w.imag], 2) + Q["c"][:, None]
    return [dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(q), .01)), w=S[k]["w"], c=S[k]["c"]) for q, k in zip(p, Q["who"])], i, e
