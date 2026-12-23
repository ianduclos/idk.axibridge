"""Q2: can the movement itself decide how deep the ink lies? A comb that never turns, led along one gesture."""
from r14_mixing_lib import *
def one():
    "One pen, one gesture."
    p = smooth([(110, 330), (90, 190), (150, 95), (235, 160), (220, 290), (300, 345), (395, 260), (350, 130), (420, 85), (500, 160), (480, 300)], False)
    return pen(cut(nib(p, 25, 18, 7.), None), "m200", 5.)
def three():
    "The same gesture by three combs held at three angles."
    p = smooth([(110, 330), (90, 190), (150, 95), (235, 160), (220, 290), (300, 345), (395, 260), (350, 130), (420, 85), (500, 160), (480, 300)], False)
    return sum([pen(cut(nib(p, a, 14, 8.), None), c, 5.) for c, a in (("y200", 20), ("m300", 80), ("b300", 140))], [])
def limit(cap=4, per=2):
    "One long gesture, three combs, and the paper's limit: where it has had enough the pen lifts."
    p = smooth([(80, 300), (120, 150), (260, 90), (330, 210), (230, 330), (150, 260), (260, 170), (430, 110), (520, 200), (440, 320), (330, 290), (400, 190), (500, 130)], False) * .95 + [10, 14]
    S = sum([pen(cut(nib(p, a, 17, 8.4), None), c, 5.) for c, a in (("y200", 15), ("m300", 75), ("b300", 135))], [])
    return spare(S, cap, per_ink=per, k=.22)
def cloth_of_one():
    "One pale pen in a comb as wide as half the sheet, led once along a slow path: open lines, closed colour, folds up to four deep."
    p = smooth([(150, 330), (120, 200), (190, 110), (300, 190), (350, 310), (440, 260), (430, 120), (475, 95)], False, .5)
    return spare(pen(cut(nib(p, 33, 38, 6.4), None, edge=18), "y200", 5.), 4, k=.3, short=8.)
if __name__ == "__main__": keep("a13-cloth-of-one-pen", cloth_of_one(), "One pale yellow pen in a comb half a sheet wide, led once: open lines, closed yellow, ochre where it folds, four deep at most.", boxes=[(230, 130, 140, 100)])
