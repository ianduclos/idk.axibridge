"""r13 photo, second go, 12: things reflected in the water of one film frame from 1929."""
from r13_photo_water import *
from r13_photo_6 import film
STEP = 1.
def drowned(water, c, t, H, W, deep, x0=0.): return level(seen(lambda x, y: x - c(y) if callable(c) else x - c, water, t, W, H, STEP, deep), STEP)
def n25_a_minute_of_1929():
    "A fence that never stood there, in the water of one film frame. The frame is read as slopes and run on by the law of waves, and each post is looked at a tenth of a second after the last, so the sheet holds thirteen seconds the film does not have."
    W, H = 820., 560.; w = Water(frame("h2o-0431s", W, H, STEP), 2.5, 7.); o = []
    for i, x in enumerate(np.arange(-24, W + 24, 6.5)): o += ink(drowned(w, x, i * .1, H, W, lambda v: 3 + 62 * v ** 1.2), .5)
    return full(o, (W, H), 2.2), (W, H)
def n26_two_dances_seen_in_water():
    "Where two performers stood through forty minutes, hung upright like two bent posts, and looked at in the water of a film from 1929. Where the water is steep a person comes apart into rings."
    W, H = 640., 860.; w = Water(frame("h2o-0402s", W, H, STEP), 3., 2.5); o = []; Y = np.linspace(0, H, 1400)
    for k, col, t in (("a", INK, 0.), ("b", RED, 1.5)):
        x = film(k)[2][:, 0]; x = nd.gaussian_filter1d(nd.median_filter(x, 25), 40)[np.linspace(0, len(x) - 1, 1400).astype(int)]; X = 40 + (x - 60) / 600 * (W - 80)
        for j in np.arange(-6.5, 7) * 4.: o += ink(drowned(w, lambda y, j=j: np.interp(y, Y, X) + j, t, H, W, lambda v: 6 + 34 * v), .5, col)
    return full(o, (W, H), 3.2, least=3.), (W, H)
if __name__ == "__main__": run(globals())
