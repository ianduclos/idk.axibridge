"""Probe D: four turns on 'need'. argue / distance / refused / posture."""
import sys; from almost_lib import *; from almost_3 import source, words_of, normals, _index
def cut(eye, r, size, P, word, look, looks, hold=.93, keep=None, span=(.01, .32), allowed=None):
    keep = np.ones(len(P), bool) if keep is None else keep.copy(); p0 = cur = eye.read([look(P[keep])])[0].get(word, 0); L = len(P)
    A = np.arange(L) if allowed is None else np.flatnonzero(allowed)
    for n in range(looks):
        f = 1 - n / looks; m = max(3, int(r.uniform(span[0], .04 + span[1] * f) * L)); i = r.choice(A)
        if i + m >= L or (allowed is not None and not allowed[i + m]): continue
        k2 = keep.copy(); k2[i + 1:i + m] = False
        if (k2 == keep).all(): continue
        q = eye.read([look(P[k2])])[0].get(word, 0)
        if q >= cur * hold and q >= p0 * .8 and q > 0: keep = k2; cur = max(cur * .98, q)
    return keep, p0, cur
def argue(seed, name, size, K=6, gap=1.2, ws=(1.2, .35, .35, .8), cols=(ink.INK,), looks=(900, 400), **kw):
    """every reader sees all that the others have already left on the sheet, and has to make its own word out of that"""
    r = np.random.default_rng(seed); eye = Eye(); P = source(r, size, **kw); N = normals(P); pap = Paper(size, 2.); out = []; info = []; said = set()
    for k in range(K):
        w = ws[k % len(ws)]; O = P + N * (k - (K - 1) / 2) * gap; R = eye.read([pap.look([(O, w)])])[0]
        word = max((l for l in R if l not in said), key=lambda l: R[l]); said.add(word)
        keep, a, b = cut(eye, r, size, O, word, lambda Q: pap.look([(Q, w)]), looks[k % len(looks)]); out.append(dict(p=O[keep], w=w, c=cols[k % len(cols)])); pap.put(O[keep], w); info.append((word, round(a, 3), round(b, 3), round(float(keep.mean()), 2)))
    print(name, info, flush=True); ink.save("almost", name, out, size, seed, dict(proc="argue", words=info, gap=gap, **kw))
def distance(seed, name, size, radii=(18, 40, 90, None), gap=1.5, ws=(.3, .3, .8, 1.8), cols=(ink.INK,), stops=12, looks=110, **kw):
    """the same line walked along by readers standing nearer or further away; each names what is in front of it and cuts the rest"""
    r = np.random.default_rng(seed); eye = Eye(); P = source(r, size, **kw); N = normals(P); out = []; info = []; K = len(radii)
    for k, R0 in enumerate(radii):
        O = P + N * (k - (K - 1) / 2) * gap; w = ws[k % len(ws)]; keep = np.ones(len(P), bool); said = {}; S = np.linspace(0, len(P) - 1, stops * 2 + 1)[1::2].astype(int) if R0 else [0]
        for s in S:
            c = O[s] if R0 else None; look = lambda Q: Paper(size, 2.).look([(Q, w)], c, R0)
            R = eye.read([look(O[keep])])[0]; W = [l for l in sorted(R, key=R.get)[::-1] if said.get(l, 0) < 1]
            if not W: continue
            said[W[0]] = 1; al = (np.abs(O - c).max(1) < R0) if R0 else None
            keep, a, b = cut(eye, r, size, O, W[0], look, looks if R0 else 900, keep=keep, allowed=al, span=(.004, .1 if R0 else .32))
        info.append((R0, list(said), round(float(keep.mean()), 2))); out.append(dict(p=O[keep], w=w, c=cols[k % len(cols)]))
    print(name, info, flush=True); ink.save("almost", name, out, size, seed, dict(proc="distance", words=info, gap=gap, **kw))
def refused(seed, name, size, K=5, looks=700, wk=1.6, wr=.3, col=ink.INK, colr=ink.INK, **kw):
    """heavy: only the stretches most readers insisted on. hair: what each cut away to get there (the shortcuts)."""
    r = np.random.default_rng(seed); eye = Eye(); P = source(r, size, **kw); W, _ = words_of(eye, P, size, .7, K); V = np.zeros(len(P)); out = []
    for w in W: keep, a, b = cut(eye, r, size, P, w, lambda Q: Paper(size, 2.).look([(Q, .7)]), looks); V += keep; out.append(dict(p=P[keep], w=wr, c=colr))
    V = V >= max(2, round(K * .4)); e = np.flatnonzero(np.diff(np.r_[0, V.astype(int), 0]))
    out += [dict(p=P[a:b], w=wk, c=col) for a, b in zip(e[::2], e[1::2]) if b - a > 6]
    print(name, W, round(V.mean(), 2), flush=True); ink.save("almost", name, out, size, seed, dict(proc="refused", words=W, **kw))
def posture(seed, name, size, K=6, looks=700, gap=.0, ws=(.4,), cols=(ink.INK,), simp=True, **kw):
    """nothing is cut: the line has joints, and holds itself differently for each word"""
    r = np.random.default_rng(seed); eye = Eye(); P = source(r, size, **kw); W, _ = words_of(eye, P, size, .7, K); out = []; info = []
    for k, word in enumerate(W):
        Q = P.copy(); look = lambda Q: Paper(size, 2.).look([(Q, .7)]); p0 = cur = eye.read([look(Q)])[0].get(word, 0)
        for n in range(looks):
            i, j = np.sort(r.integers(0, len(Q), 2)); a = r.normal(0, .7 * (1 - .8 * n / looks)); s = np.exp(r.normal(0, .25)); T = Q.copy()
            T[i:j] = turn(Q[i:j] - Q[i], a) * s + Q[i]; T[j:] = Q[j:] + T[max(i, j - 1)] - Q[max(i, j - 1)]
            if not inside(T, size, 7): continue
            q = eye.read([look(T)])[0].get(word, 0)
            if q > cur: Q, cur = T, q
        info.append((word, round(p0, 3), round(cur, 3))); out.append(dict(p=Q, w=ws[k % len(ws)], c=cols[k % len(cols)]))
    print(name, info, flush=True); ink.save("almost", name, out, size, seed, dict(proc="posture", words=info, **kw))
J = {
 "1": lambda: argue(31, "d31-argue", (300, 218), legs=18),
 "2": lambda: argue(32, "d32-argue-tall", (160, 300), K=8, gap=1.0, legs=20, ws=(.4,)),
 "3": lambda: distance(33, "d33-distance", (300, 218), legs=16),
 "4": lambda: refused(34, "d34-refused", (240, 240), legs=20),
 "5": lambda: posture(35, "d35-posture", (300, 218), legs=9),
 "6": lambda: distance(36, "d36-distance-fine", (218, 300), radii=(12, 25, 25, 50, 50), ws=(.35,), gap=.9, legs=18, looks=80)}
if __name__ == "__main__":
    for a in sys.argv[1:]: J[a]()
