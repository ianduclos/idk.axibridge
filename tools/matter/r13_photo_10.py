"""r13 photo, 10: machine's ORDER (opaque lines, only their queue decides) given two dances and asked for a photograph."""
from r13_photo_lib import *
import r13_photo_lib as L_
from r13_photo_6 import film, floor_path, rake
from r13_photo_9 import ruled
from r13_machine_press import press
from r13_machine_order import turns, bare
import between
def crossed(W, H, gap, r=16., grip=.6):
    "Two layers of threads: those lying across were walked by one performer, those lying down the sheet by the other."
    a, b = (floor_path(film(k)[2], W, H) for k in "ab"); q, _ = rake(ruled(W, H, gap), a, r=r, grip=grip, step=2.); u, _ = rake([p[:, ::-1] for p in ruled(H, W, gap)], b, r=r, grip=grip, step=2.); return [[p for p in z] for z in (q, u)]
def tones(name, box, W, H, n, g=1.):
    a = photo(name, box); m = lay(nd.gaussian_filter(a, 5), W, H, 2.); m = m.ravel().argsort().argsort().reshape(m.shape) / m.size; return np.clip((m ** g * n).astype(int), 0, n - 1)
def ask(lab, n): return lambda p: 1 - np.abs(np.arange(n)[None] - lab[np.clip((p[:, 1] / 2).astype(int), 0, lab.shape[0] - 1), np.clip((p[:, 0] / 2).astype(int), 0, lab.shape[1] - 1)][:, None]) / (n - 1) * 1.6
def opaque(S, colours, size):
    "Hand opaque strokes on, to be shown by the press."
    pens = {i: dict(c=c, w=S[0]["w"], cover=1., wet=0.) for i, c in enumerate(colours)}; s = [dict(p=x["p"], w=x["w"], c=colours[x["col"]]) for x in S]
    pic = lambda _s, _z, px=1500, **k: press([dict(p=x["p"], pen=x["col"]) for x in S], pens, size, px=px); between.draw = pic; L_.draw = pic; return s, size
def rest(S, size, lim=3.6, k=4.):
    "Paper takes about five coats. Whoever is on top paints first in the reckoning; the ones below rest where they would not be seen and only pile up."
    return full(S[::-1], size, lim, k=k, least=4.)[::-1]
def n22_two_dances_queue_for_a_photograph():
    "Fat opaque lines, whole, dragged out of true by two performers, one lengthwise and one crosswise. None may be moved or cut. The only thing left to choose is who goes down after whom, and they are asked to queue so that a pump hall appears."
    W, H = 760., 520.; q, u = crossed(W, H, 5.); S0 = [dict(p=p, w=3.6, col=0) for z in (q, u) for p in z]; C = ["#100F0F", "#205EA6", "#DA702C", "#F2E3C0"]; lab = tones("bc-17", (.05, .05, .95, .95), W, H, 4)
    S, v, top = turns(S0, ask(lab, 4), W, H, [3, 2, 1, 0, 3, 2, 1, 0, 3], .5, tries=3); return opaque(rest(S, (W, H)), C, (W, H))
if __name__ == "__main__": run(globals())
