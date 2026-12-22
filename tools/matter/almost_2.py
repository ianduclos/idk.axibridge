"""Probe B: need. A rich line is given to the viewer. Every stretch it does not need for one word is pulled straight.
Several words -> several reductions of the same line, laid over each other."""
import sys, time; from almost_lib import *
def chaos(r, size, n=4200, a=.022, step=.55):
    """a long restless line that keeps to the sheet; its restlessness itself wanders"""
    h = r.uniform(-pi, pi); p = np.array([size[0] * r.uniform(.2, .8), size[1] * r.uniform(.2, .8)]); out = [p]; k = 0; m = r.uniform(0, 1, 9)
    for i in range(n):
        u = np.interp(i / n * 8, range(9), m) ** 2; k = .94 * k + r.normal(0, a * (.3 + 4 * u)); h += k
        c = np.array(size) / 2 - p; e = np.abs(c / (np.array(size) / 2)).max()
        if e > .72: d = np.arctan2(c[1], c[0]) - h; h += .07 * np.sin(d) * (e - .6) * 4
        p = p + step * np.array([np.cos(h), np.sin(h)]); out.append(np.clip(p, 6, np.array(size) - 6)); p = out[-1]
    return np.array(out)
def reduce(eye, r, size, P, word, w, looks=900, hold=.93, win=None):
    """Pull straight every stretch that `word` can do without. `looks` is the reader's patience. win: (centre, radius) it can see."""
    def look(Q): return Paper(size, 2.).look([(Q, w)], *(win or (None, None)))
    keep = np.ones(len(P), bool); p0 = cur = eye.read([look(P)])[0].get(word, 0); L = len(P)
    for n in range(looks):
        f = 1 - n / looks; m = max(3, int(r.uniform(.01, .04 + .28 * f) * L)); i = r.integers(0, L - m); k2 = keep.copy(); k2[i + 1:i + m] = False
        if (k2 == keep).all(): continue
        q = eye.read([look(P[k2])])[0].get(word, 0)
        if q >= cur * hold and q >= p0 * .8 and q > 0: keep = k2; cur = max(cur * .98, q)
    return P[keep], p0, cur, looks, keep.mean()
if __name__ == "__main__":
    seed = int(sys.argv[1]); size = [(300, 218), (218, 300), (240, 240)][seed % 3]; r = np.random.default_rng(seed); eye = Eye()
    P = chaos(r, size, n=[4200, 7000][seed % 2]); w = [.5, .9][seed // 2 % 2]
    R = eye.read([Paper(size, 2.).look([(P, w)])])[0]; words = sorted(R, key=R.get)[::-1][:3]; print(seed, sorted(R.items(), key=lambda a: -a[1])[:8])
    ink.save("almost", f"b{seed:02d}-need-0-source", [P], size, seed, dict(proc="source", reads=R), pen=w)
    out = []
    for word in words[:3]:
        Q, a, b, n, k = reduce(eye, r, size, P, word, w, looks=3000); print(word, round(a, 3), '->', round(b, 3), n, 'looks, kept', round(k, 2)); out.append(Q)
    ink.save("almost", f"b{seed:02d}-need-1-{words[0]}", [out[0]], size, seed, dict(proc="need", word=words[0]), pen=w)
    C = [ink.INK, "#AF3029", "#205EA6"]
    ink.save("almost", f"b{seed:02d}-need-2-three", [dict(p=q, w=v, c=c) for q, v, c in zip(out, (1.3, .5, .5), C)], size, seed, dict(proc="need x3", words=words))
