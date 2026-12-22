"""q01. Cloth that is worn where there is most thread, and mended with more thread."""
from r11_again_lib import *
def darn(S, c, r, rng, col, w, t, grab=9., pull=.3, weft=.5):
    "Cut a hole and mend it: every loose end goes to the end that faces it in the direction the mender happens to hold the cloth; then the thread is drawn tight."
    a0 = rng.uniform(0, np.pi); f = lambda q: disc(c, r * (1 + .0))(q); out, lost = cut(S, f); ends = []
    for s in lost:
        p = s["p"]
        if len(p) < 4: continue
        for e, v in ((p[0], p[0] - p[min(3, len(p) - 1)]), (p[-1], p[-1] - p[-min(4, len(p))])): 
            if abs(np.hypot(*(e - c)) - r) < 2.5: ends.append((e, v / max(1e-6, np.hypot(*v))))
    if len(ends) < 6: return S, 0
    n = side(a0); E = A([e for e, _ in ends]); V = A([v for _, v in ends]); h = (E - c) @ A([np.cos(a0), np.sin(a0)]); o = (E - c) @ n; L, R = np.flatnonzero(h < 0), np.flatnonzero(h >= 0); L, R = L[np.argsort(o[L])], R[np.argsort(o[R])]; m = min(len(L), len(R)); new = []
    if m < 3: return S, 0
    for k in range(m):   # both sides in order: when the counts differ the mender skips some ends
        i, j = L[int(k * len(L) / m)], R[int(k * len(R) / m)]; q = bez(E[i], -V[i], E[j], V[j], .35)
        new.append(st(np.vstack([[E[i] + V[i] * grab * rng.uniform(.4, 1)], q, [E[j] + V[j] * grab * rng.uniform(.4, 1)]]), col, w, t))
    if weft:
        for y in np.linspace(-r * .9, r * .9, max(3, int(2 * r / 3.2 * weft))):
            x = np.sqrt(max(0, r * r - y * y)); u = A([np.cos(a0), np.sin(a0)]); new.append(st(res([c + u * y - n * (x + 2), c + u * y + n * (x + 2)], 1.), col, w, t))
    def tight(q): v = q - c; d = np.hypot(*v.T); return -v * (pull * np.exp(-(d / (r * 1.5)) ** 2))[:, None]
    return move(out + [{**s, "p": res(s["p"], 1.)} for s in new], tight), m
def wear(S, W, H, n, seed, pens, r=(9, 26), greed=3., **k):
    "n times: find a place that is worn, the more thread the likelier; it breaks; mend it."
    rng = np.random.default_rng(seed); log = []
    for t in range(n):
        D = ink(S, W, H, 4., 9.); m = 6; pr = D[m:-m, m:-m] ** greed if greed is not None else np.ones_like(D[m:-m, m:-m]); i = rng.choice(pr.size, p=(pr / pr.sum()).ravel()); y, x = np.unravel_index(i, pr.shape); c = A([(x + m + .5) * 4, (y + m + .5) * 4]); S, _ = darn(S, c, rng.uniform(*r), rng, pens[min(len(pens) - 1, t * len(pens) // n)], .4, t + 1, **k); log.append(c)
    return S, A(log)
if __name__ == "__main__":
    if len(sys.argv) > 1: pass
    W, H = 720, 520; P = [st(p, INK, .4) for p in lines(W, H, 3.6, .08, m=12, d=1.)]
    look("q01-nothing", P, (W, H)); 
    for g in (0, 3.): S, log = wear(P, W, H, 220, 4, [BLUE, GREEN, YELLOW, RED], greed=g); look(f"q01-greed{int(g)}", S, (W, H)); print(g, len(S), ink_time(S), np.unique((log // 60).astype(int), axis=0).shape[0], "of 96 squares touched")
