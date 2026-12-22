"""Third turn: one unbroken line that passes through unlike states, then readers who each have to find their own word in what the others left."""
import sys; from almost_lib import *; from almost_3 import source, normals; from almost_4 import cut; from almost_5 import plough, wind, ring
BIG = .35
NAMES = {"envelope", "sticky_note", "newspaper", "whiteboard", "calendar", "receipt"}
def patch(r, kind, S):
    s = min(S); big = r.random() < BIG; w, h = (r.uniform(.45, .85) * S[0], r.uniform(.25, .7) * S[1]) if big else (r.uniform(.1, .32) * s, r.uniform(.1, .4) * s)
    if kind == "plough": q = plough((w, h), 0, r.uniform(3, 9) if big else r.uniform(1.3, 3.5), .5, vert=r.random() < .4)
    if kind == "wind": q = wind((w, h), 0, r.uniform(4, 11) if big else r.uniform(1.6, 4), .5)
    if kind == "ring": q = ring((w, h), 0, r.uniform(4, 10) if big else r.uniform(1.5, 4), .5)
    if kind == "spikes":
        n = int(r.uniform(9, 46)); x = np.sort(r.uniform(0, 1, n)) * w * 1.3; p = [[0, 0]]
        for a in x: g = r.exponential(.16) * h * r.choice([1, 1, -1]); p += [[a, 0], [a + .3, -g], [a + .9, 0]]
        q = rs(p, .5)
    if kind == "fuss": 
        R = r.uniform(1.2, 4); n = int(r.uniform(300, 900)); k = 0; t = 0; p = np.zeros((n, 2))
        for i in range(1, n): k += -k * .3 / R + r.normal(0, 1) * np.sqrt(.5 / R) * 1.3 / R; t += k * .5; p[i] = p[i - 1] + .5 * np.array([np.cos(t), np.sin(t)])
        q = p
    if kind == "sweep":
        n = 300; k = np.linspace(r.normal(0, 1), r.normal(0, 1.4), n) + r.normal(0, .6); t = np.cumsum(k) * r.uniform(.008, .022); q = np.c_[np.cumsum(np.cos(t)), np.cumsum(np.sin(t))] * r.uniform(90, 380) / n
    a = r.choice([0, 0, r.normal(0, .12), r.uniform(-pi, pi)]) if big else r.uniform(-pi, pi) if r.random() < .5 else r.normal(0, .1); q = turn(q - q.mean(0), a); return q[::-1] if r.random() < .5 else q
def states(r, S, n=7, kinds=("plough", "wind", "ring", "spikes", "fuss", "fuss", "sweep", "sweep", "sweep"), m=10):
    S = np.array(S, float); out = []; last = None; tries = 0; ks = []
    while len(ks) < n and tries < 900:
        tries += 1; k = r.choice(kinds)
        if k == last or (k in ("plough", "wind", "ring") and ks.count(k) >= 2): continue
        q = patch(r, k, S); q = rs(q, .5)
        if out and r.random() < .55: q = q - q[0] + out[-1][-1] 
        else: q = q + r.uniform(.12, .88, 2) * S
        if not inside(q, S, m) : continue
        if out: q = np.r_[rs([out[-1][-1], q[0]], .5), q]
        out.append(q); last = k; ks.append(str(k))
    return np.concatenate(out), ks
def argue(seed, name, S, K=5, gap=1.0, ws=(.35,), cols=(ink.INK,), looks=(500,), n=7, order=None, span=(.004, .26), alone=False, hold=.93, seedline=None, **kw):
    r = np.random.default_rng(seed); eye = Eye(); P, ks = states(r, S, n, **kw); print(name, len(P), ks, flush=True); N = normals(P); pap = Paper(S, 2.); empty = Paper(S, 2.); out = []; info = []; said = set(NAMES)
    for k in range(K):
        w = ws[k % len(ws)]; O = P + N * (k - (K - 1) / 2) * gap; pp = empty if alone else pap; look = lambda Q: pp.look([(Q, w)]); R = eye.read([look(O)])[0]
        word = max((l for l in R if l not in said), key=lambda l: R[l]); said.add(word)
        keep, a, b = cut(eye, r, S, O, word, look, looks[k % len(looks)], hold=hold, span=span); pap.put(O[keep], w); out.append(dict(p=O[keep], w=w, c=cols[k % len(cols)])); info.append((word, round(a, 3), round(b, 3), round(float(keep.mean()), 2)))
    print('  ', info, flush=True); ink.save("almost", name, out, S, seed, dict(proc="states+argue", states=ks, words=info, gap=gap)); return out
A, B, C, D = (300, 218), (218, 300), (240, 240), (300, 130)
J = {
 "1": lambda: argue(61, "f61-states", A, K=4, ws=(.35, .35, 1.3, .35), looks=(500, 200)),
 "2": lambda: argue(62, "f62-states", B, K=1, ws=(.5,), looks=(500,), n=10),
 "3": lambda: argue(63, "f63-states", C, K=6, ws=(.3,), looks=(120, 500), n=6),
 "4": lambda: argue(64, "f64-states", D, K=3, ws=(.4, 2.2, .4), looks=(300, 700), n=8, gap=1.8),
 "5": lambda: argue(65, "f65-states", A, K=2, ws=(.4, .4), cols=(ink.INK, "#205EA6"), looks=(250, 600), n=9, gap=1.4),
 "6": lambda: argue(66, "f66-states", B, K=5, ws=(.3, 1.0, .3, .3, 2.6), looks=(300, 600), n=6)}
if __name__ == "__main__":
    for a in sys.argv[1:]: J[a]()
