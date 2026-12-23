"""Saves the later sheets of both probes (a01 to a03 are saved by their own files). keep.py look|save names..."""
from r15_press_b3 import *
import r15_press_a4 as F, r15_press_b1 as O
BOX = (8.2, 8.2, 577.6, 403.6)
def b(t, mid=False, **k): S = think(**{**JOBS[t], **k})[1]; return crop(centre(S) if mid else S, BOX)
SHEETS = {
 "a04-one-patch-pushes": (lambda: F.fold(**F.JOBS["t0"])[0], (170, 95, 100, 70), "Ruled rows with a pinned rim; in one patch (red) every point pushes its neighbours away instead of pulling, and the sheet creases right across."),
 "a05-two-patches-push": (lambda: F.fold(**F.JOBS["t3"])[0], (90, 40, 100, 70), "Two pushing patches near the weight at which the equations stop having a stable answer: the ruled sheet folds over itself."),
 "b01-the-same-place-twice": (lambda: crop(O.one(**O.JOBS["o1"]).draw(.4), (9, 9, 576, 402)), (250, 95, 100, 70), "Rows drawn as one walk; the walker is sure that two far apart spots are one, and a few rows swing across the page to make it true."),
 "b02-the-rows-remember-their-neighbours": (lambda: b("p2", True, w=.5), (340, 60, 100, 70), "The same false certainty, but the rows also recognise each other, and let go of a neighbour only when it disagrees too much."),
 "b03-five-beliefs-that-contradict": (lambda: b("p3", True, w=.5), (120, 90, 100, 70), "Five false places at once that cannot all be true; the block of rows breaks into plates."),
 "b04-before-and-after": (lambda: b("p4"), (250, 70, 100, 70), "The rows as they were walked in blue, and in black the map after one long stretch was taken for another."),
}
if __name__ == "__main__":
    for n in sys.argv[2:]:
        k = next(x for x in SHEETS if x.startswith(n)); f, box, why = SHEETS[k]; S = f()
        if sys.argv[1] == "save": save(k, S, why, T)
        else: look("k-" + n, S, T); look("k-c" + n, S, T, box=box)
