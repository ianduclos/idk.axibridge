"""The silhouette governs the inside: rows of changing length, one line, colour by distance travelled. None = pen up."""
from r11_pen_lib import *
def silhouette(left, right, H, pitch, m=16, d=.4):
    out = []
    for j, y in enumerate(np.arange(m, H - m, pitch)):
        a, b = left(y), right(y); q = res([[a, y], [b, y]], d); out.append(q[::-1] if j % 2 else q)
    return np.vstack(out)
def inked(p, runs, w, start=0.): return [s for s in yarn(p, runs, w, start) if s["c"]]
if __name__ == "__main__":
    W, H = 640, 880
    s = lambda y: y / H
    left = lambda y: 92 + 62 * np.sin(2 * np.pi * (1.15 * s(y) + .1)) + 14 * np.sin(2 * np.pi * 3.1 * s(y))
    right = lambda y: 548 + 58 * np.sin(2 * np.pi * (.9 * s(y) + .62)) * s(y) ** .3 - 22 * np.cos(2 * np.pi * 2.2 * s(y))
    p = silhouette(left, right, H, 1.05); n = [right(y) - left(y) for y in np.linspace(16, H - 16, 9)]; print(np.round(n))
    P = 2 * float(np.median([right(y) - left(y) for y in np.linspace(16, H - 16, 400)]))
    f = A([.27, .2, .16, .13, .24]) * P
    put("q02-silhouette", inked(p, [(INK, f[0]), (ORANGE, f[1]), (None, f[2]), (BLUE, f[3]), (YELLOW, f[4])], .8), (W, H), "one line in rows of changing length, colour by distance travelled: the outline of the thing decides everything that happens inside it")
