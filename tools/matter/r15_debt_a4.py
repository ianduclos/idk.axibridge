"""a, Q4 (until it fails): debt with interest. Above (1 - d) / rate a row can never catch up. It then goes back over itself, hands the rest to the next row, and is ruined at `most`."""
from r15_debt_lib import *
@nb.njit(cache=True)
def interest(may, d, rate, h, cap, ds, passes, most):
    J, I = may.shape; out = np.zeros((passes, J, I), np.bool_); carry = 0.; ruined = np.zeros(J); hist = np.zeros(J)
    for j in range(J):
        e = carry; carry = 0.; on = False; dead = False
        for k in range(passes):
            if k > 0 and (e <= h or dead): break
            for ii in range(I):
                i = ii if k % 2 == 0 else I - 1 - ii
                if k == 0: e += d * ds
                e += rate * e * ds
                if e > most: dead = True; ruined[j] = i; break
                if on and (e <= 0 or not may[j, i]): on = False
                elif not on and may[j, i] and e > h and not (k > 0 and out[k - 1, j, i] == False): on = True; e -= cap
                if on: e -= ds; out[k, j, i] = True
        if not dead: carry = max(e, 0.) if e > h else 0.
        hist[j] = carry
    return out, ruined, hist
def a04(slits, rate=.0075, d=.5, most=260., h=1.9, w=.7, pitch=1.7, passes=4, c="#205EA6", box=(32, 34, 530, 352)):
    P = rows(box, pitch); H = shapely.union_all([shapely.LineString(q).buffer(r, cap_style="flat") for q, r in slits])
    o, ru, hist = interest(~inside(H, P), d, rate, h, w, .1, passes, most); print("carry", hist[::12].round(), "ruined rows", (ru > 0).sum(), "passes", o.any(2).sum(1))
    return [s for k in range(passes) for s in strokes(o[k], P, c, w)]
SL = [([(190, 20), (110, 400)], 9), ([(250, 95), (330, 400)], 15), ([(470, 20), (405, 400)], 11)]
if __name__ == "__main__": show("a4", a04(SL), boxes=[(120, 90, 120, 85), (330, 250, 120, 85)])
def wedge(rate, most, tip=(236, 70), l=(196, 400), r=(292, 400), **k):
    global shapely
    P = rows((32, 34, 530, 352), 1.7); H = shapely.union_all([shapely.Polygon([tip, l, r]), shapely.Polygon([(470, 20), (486, 20), (452, 400), (438, 400)])])
    o, ru, hist = interest(~inside(H, P), .5, rate, 1.9, .7, .1, 4, most); print("carry", hist[::10].round(), "ruined", np.flatnonzero(ru), "passes", o.any(2).sum(1))
    return [s for q in range(4) for s in strokes(o[q], P, "#205EA6", .7)]
