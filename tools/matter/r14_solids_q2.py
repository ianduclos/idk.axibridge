"""q2: no contour. Every face, front and back, is one flat pass of a pen in its own direction; what lies behind shows through what lies in front.
Does the thing still stand when only ink over ink says where its faces are?"""
from r14_solids_things import *
YEL, PINK, BLU, GRN, K = "#F4D35E", "#F2A3A3", "#8FB8DE", "#A9C77A", "#100F0F"
def q2():
    s = Scene([put(stair(), 88, (128, 150), rotm(.5, .8, .3)), put(comb(), 74, (420, 285), rotm(-.45, .95, -.5)), put(annulus(1, .55, .3), 40, (300, 62), rotm(.4, 1.0, 0)), put(wedge(), 34, (74, 352), rotm(2.0, .8, .5))]); P = paper(); S = []
    pens = [(YEL, 5.), (BLU, 3.), (PINK, 5.), (GRN, 3.), (K, .5), ("#B8402F", 1.)]
    for t in range(4):
        fs = [f for f in np.unique(s.lab[t]) if f >= 0]; fs = sorted(fs, key=lambda f: -s.whole(t, f).area); k = 0
        for f in fs:
            R = s.whole(t, f)
            if R.area < 90: continue
            M = s.frame(t, f); a = np.degrees(np.arctan2(M[1, k % 2], M[0, k % 2])); c, w = pens[(k + t) % 6] if k < 6 else pens[4]
            if w >= 3: S += pen(marker(R & P, w, a), w, c)
            else: S += pen((R & P).grow(-.6).cut(marker(R, w, a, over=-1.6 if w < 1 else -1.2, inset=.6)), w, c)
            k += 1
    return S
if __name__ == "__main__":
    S = q2(); look("q2", S); look("q2-c", S, box=(370, 220, 120, 85))
