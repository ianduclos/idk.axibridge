"""FILL, poured. Threads of something thick poured on a moving sheet. The sheet slows over hidden things and the thread coils
there. Where the sheet is nearly as fast as the thread, a thread may lose its place, turn, and run back.

    .local/gesture/.venv/bin/python tools/matter/fill_poured_gen.py --seed 1 --count 12 --set thick=2.5
"""
from fill_kit import *

PARAMS = dict(
    thick=dict(default=1.1, min=.6, max=3.4, say="Radius in mm of the coil the thread wants to make."),
    spacing=dict(default=2.8, min=1.6, max=6., say="Distance between threads, in coil radii."),
    speed=dict(default=.86, min=.62, max=.95, say="Sheet speed against thread speed: slow meanders, fast runs straight and risks turning back."),
    slow=dict(default=.55, min=.2, max=.8, say="How much the sheet slows over a hidden thing."),
    hidden=dict(default=3, min=0, max=6, say="How many hidden things."),
    soft=dict(default=1.4, min=.3, max=9., say="How gradually it slows at their edges, in mm."),
    differ=dict(default=.02, min=0., max=.3, say="How differently each thread is started; 0 starts them all alike."),
    supply=dict(default=2.4, min=1.5, max=4., say="Thread per line, in sheet lengths; when it runs out it stops where it is."),
    drift=dict(default=.05, min=0., max=.2, say="A slow unevenness in the speed of the whole sheet."),
    wander=dict(default=1., min=0., max=1., say="How far the seed may move every parameter you didn't set."))

@njit(cache=True)
def pace(v, m, W, ds=.03):
    V = np.empty(m); X = 0.
    for i in range(m): V[i] = v[min(int(X / W * len(v)), len(v) - 1)]; X += V[i] * ds
    return V

def generate(seed, **params):
    v = resolve(seed, PARAMS, params); r = rg([seed, 3]); W, H = [(218, 300), (300, 218), (218, 300), (240, 240)][r.integers(4)]; down = r.random() < .65
    if "thick" not in params: v["thick"] = .6 + (v["thick"] - .6)**2 / 2.8 + .2
    d = mask(scatter(r, v["hidden"], W, H, .25, .6), W, H); f = nz(seed + 4000, 5, 4.); yy, xx = np.mgrid[0:d.shape[0], 0:d.shape[1]] * .5
    V = np.clip(v["speed"] + v["drift"] * f(xx / W, yy / H), .3, .955); V = np.clip(V * (1 - v["slow"] / (1 + np.exp(np.clip(d / v["soft"], -30, 30)))), .12, .955)
    if down: V = V.T
    L, B = (H, W) if down else (W, H); th = r.uniform(-1, 1); s = []; m = int(L / .03 * v["supply"])
    for j, y in enumerate(np.arange(7, B - 6, v["thick"] * v["spacing"])):
        g = V[min(int(y * 2), V.shape[0] - 1)]; p = coil(pace(np.ascontiguousarray(g), m, L), v["thick"], th=th + v["differ"] * j)[::4] * [-1, 1] + [7, y]; e = np.flatnonzero(p[:, 0] > L - 6); p = p[:e[0]] if len(e) else p
        s.append(dict(p=p[:, ::-1] if down else p, w=min(.4, .22 + .06 * v["thick"])))
    return finish(s, W, H), (W, H)

if __name__ == "__main__": cli(generate, PARAMS, "poured", __doc__)
