"""Saves the sheets of r14_built_e, _f and _g from what those scripts left in work/. python r14_built_keep.py a09 a10 ..."""
from r14_built_lib import *
B = (9, 9, 576, 402); U = (9, 9, 402, 576); up = (420, 594)
def got(n): return pickle.load(open(WORK / f"{n}.pkl", "rb"))
K = dict(
 a09=("a09-field-of-neighbours", lambda: crop(got("f3"), B), A2, "Fifty-six pegs in a field larger than the paper, each changing places only with its neighbours; fifteen closed lines."),
 a10=("a10-bodies-round-bodies", lambda: window(got("e4"), 297, 186), A2, "Five finished bodies, and one black line wound round their outlines as if they were pegs."),
 a11=("a11-only-where-it-is-pressed", lambda: crop(got("f2"), B), A2, "One closed line, drawn only where its neighbours press closer than 0.62 mm."),
 a12=("a12-and-the-rest", lambda: crop(got("f5"), B), A2, "The same line as a11 in the same place, drawn only where it is not pressed."),
 a13=("a13-three-ages", lambda: crop(got("f1"), B), A2, "The same line after five rows (yellow, 2 mm), seven (red, 0.5) and eight (blue, 0.3), on the same pegs."),
 a14=("a14-a-few-folds-in-marker", lambda: window([{**s, "w": 3. if s["c"] == ORANGE else 2.} for s in got("f4")], 640, 720), A2, "A body 1.8 metres wide in 3 and 2 mm markers; the paper gets one crease of it."),
 a15=("a15-one-peg-far-too-big", lambda: window(got("f6"), 357, 160), A2, "One of twenty pegs is 224 mm across and nothing may enter it."),
 a16=("a16-sixteen-bells-standing", lambda: middle(got("f7"), U), up, "Sixteen bells above one another, six rows, four closed lines; a history short enough to leave the bodies apart."),
 a17=("a17-snapped", lambda: crop(got("g2"), B), A2, "Where the line is pressed below half its room it snaps, and both ends spring back and roll up."))
for a in sys.argv[1:]: n, f, size, why = K[a]; save(n, f(), why, T, size=size)
