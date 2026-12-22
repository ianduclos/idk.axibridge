"""A rule about crossing that goes in a circle: red stops at blue, blue stops at yellow, yellow stops at red. Pens take turns."""
from r11_pen_lib import *
import numba as nb
@nb.njit(cache=True)
def blocked(g, x, y, r, R, ax, ay):
    "Is there ink of this colour within r, ahead along (ax, ay)?"
    h, w = g.shape; n = int(r / R) + 1; cx, cy = int(x / R), int(y / R)
    for j in range(max(0, cy - n), min(h, cy + n + 1)):
        for i in range(max(0, cx - n), min(w, cx + n + 1)):
            if g[j, i]:
                dx, dy = (i + .5) * R - x, (j + .5) * R - y
                if dx * dx + dy * dy <= r * r and dx * ax + dy * ay >= -1e-9: return True
    return False
@nb.njit(cache=True)
def run(G, rule, F, W, H, m, own, stop, tries, seed, R, maxlen, P, I, longest):
    """G: ink per colour. F[c]: heading grid (2 mm cells). rule[c]: the colour that stops c. Writes points to P, line starts to I."""
    np.random.seed(seed); n = 0; k = 0; st = .5; f = np.zeros((2, maxlen, 2)); L = np.zeros(2, np.int64)
    for t in range(tries):
        c = k % len(rule); x0, y0 = m + np.random.random() * (W - 2 * m), m + np.random.random() * (H - 2 * m)
        if blocked(G[c], x0, y0, own[c], R, 0., 0.) or blocked(G[rule[c]], x0, y0, stop, R, 0., 0.): continue
        for e in range(2):
            x, y = x0, y0; L[e] = 0; sg = 1 - 2 * e
            for i in range(maxlen):
                h = F[c, int(y / 2), int(x / 2)]; ax, ay = sg * np.cos(h), sg * np.sin(h); x += st * ax; y += st * ay
                if x < m or y < m or x > W - m or y > H - m or blocked(G[rule[c]], x, y, stop, R, ax, ay) or blocked(G[c], x, y, own[c] * .55, R, ax, ay): break
                f[e, i, 0] = x; f[e, i, 1] = y; L[e] = i + 1
        if L[0] + L[1] < longest: continue
        if n + L.sum() + 2 > len(P) or k + 1 >= len(I): break
        I[k] = n
        for i in range(L[1] - 1, -1, -1): P[n] = f[1, i]; n += 1
        P[n, 0] = x0; P[n, 1] = y0; n += 1
        for i in range(L[0]): P[n] = f[0, i]; n += 1
        for i in range(I[k], n): G[c, int(P[i, 1] / R), int(P[i, 0] / R)] = 1
        k += 1
    I[k] = n; return k
def circle(W, H, angles, bends, own, seed, stop=1., tries=400000, m=14, R=.4, longest=16):
    from between_f import weather
    x, y = np.meshgrid(np.arange(int(W / 2) + 1) * 2 + 1., np.arange(int(H / 2) + 1) * 2 + 1.); q = np.c_[x.ravel(), y.ravel()]
    F = np.stack([(a + b * weather(seed + i, W, H, 90).at(q)).reshape(x.shape) for i, (a, b) in enumerate(zip(angles, bends))]); n = len(angles); G = np.zeros((n, int(H / R) + 2, int(W / R) + 2), np.uint8); P = np.zeros((3000000, 2)); I = np.zeros(60000, np.int64)
    k = run(G, A([(i + 1) % n for i in range(n)]), F, float(W), float(H), float(m), A(own, float), stop, tries, seed, R, 4000, P, I, longest); return [(i % n, P[I[i]:I[i + 1]].copy()) for i in range(k)]
if __name__ == "__main__":
    W, H = 720, 720; t = time.time(); L = circle(W, H, (.2, 1.3, 2.35), (.5, .5, .5), (2.4, 2.4, 2.4), 5); s = [dict(p=p, w=.6, c=(RED, BLUE, YELLOW)[c]) for c, p in L]
    print(len(s), round(time.time() - t, 1)); draw(s, (W, H), 1500).save(WORK / "try-q06.jpg")
    if sys.argv[1] == "save": put("q06-may-not-cross", s, (W, H), "three pens take turns; red must stop at blue, blue at yellow, yellow at red, and the first to arrive decides")
