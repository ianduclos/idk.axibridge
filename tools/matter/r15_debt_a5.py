"""a, Q5: the pen never lifts. Every row owes the same length of line; where it has to run straight it falls behind, and it spends the length afterwards by swinging out."""
from r15_debt_lib import *
from scipy.special import ellipe
def amp_for(rate, lam):
    "Height of a sine wave whose line is `rate` times as long as its width."
    a = np.linspace(0, 30, 3000); k = 2 * np.pi * a / lam; r = 2 / np.pi * np.sqrt(1 + k * k) * ellipe(k * k / (1 + k * k)); return np.interp(rate, r, a)
def a05(zones, base=1.35, tau=26., lam=7., pitch=2.3, w=.4, c="#AF3029", box=(30, 34, 360, 520), hand=0., size=(420, 594), top=9., phase=0.):
    x = np.arange(box[0], box[0] + box[2], .1); y = np.arange(box[1], box[1] + box[3], pitch); P = rows(box, pitch); J, I = P.shape[:2]
    Z = inside(shapely.union_all(zones), P[:J]); e = np.zeros(J); pas = np.zeros((J + 1, I)); A_ = np.zeros((J, I)); a = np.zeros(J); lost = np.zeros(J)
    for j in range(J):
        d = 0.; b = 0.
        for i in range(I):
            d += (base - 1) * .1 + pas[j, i]; g = d * hand * .1; d -= g; pas[j + 1, i] += g
            want = 0. if Z[j, i] else min(top, amp_for(1 + max(d - 1.5, 0) / tau + (base - 1) * .9, lam))
            b += (want - b) * .1 / 2.2; A_[j, i] = b; k = 2 * np.pi * b / lam; d -= (np.sqrt(1 + k * k / 2 * (1 - .12 * min(k, 3) / 3)) - 1) * .1
        lost[j] = d
    print("highest swing", A_.max().round(1), "left owing", lost.min().round(1), lost.max().round(1)); S = []
    for j in range(J):
        q = np.stack([x, y[j] + A_[j] * np.sin(2 * np.pi * (x - box[0]) / lam + phase * j)], 1); f = .02
        S.append(dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(q), .008)), w=w, c=c))
    return S
ZO = [shapely.Polygon([(70, 90), (235, 60), (262, 210), (120, 330), (60, 240)]), shapely.Polygon([(205, 330), (330, 380), (270, 520), (110, 470)])]
if __name__ == "__main__": show("a5", a05(ZO), (420, 594), [(210, 120, 120, 85), (270, 380, 100, 85)])
@nb.njit(cache=True)
def pay(Z, base, tau, lag, soft, top, lam, tr, ta):
    J, I = Z.shape; A_ = np.zeros((J, I)); lost = np.zeros(J)
    for j in range(J):
        due = np.zeros(I + lag + 1); d = 0.; b = 0.
        for i in range(I):
            k = 2 * np.pi * b / lam; short = (base - 1) * .1 - (np.interp(b, ta, tr) - 1) * .1
            if Z[j, i]: due[i + lag] += short
            else: d += short
            d += due[i]
            want = 0. if Z[j, i] else min(top, np.interp(base + d / tau, tr, ta))
            b += (want - b) * .1 / soft; A_[j, i] = b
        lost[j] = d + due[I:].sum()
    return A_, lost
def late(zones, base=1.25, tau=14., lam=6.5, pitch=2.4, w=.4, c="#AF3029", box=(30, 34, 534, 352), lag=110., top=16., soft=2.):
    x = np.arange(box[0], box[0] + box[2], .1); P = rows(box, pitch); y = P[:, 0, 1]; ta = np.linspace(0, 40, 2000); k = 2 * np.pi * ta / lam
    tr = 2 / np.pi * np.sqrt(1 + k * k) * ellipe(k * k / (1 + k * k)); A_, lost = pay(inside(shapely.union_all(zones), P), base, tau, int(lag * 10), soft, top, lam, tr, ta)
    print("highest swing", A_.max().round(1), "left owing", lost.min().round(1), lost.max().round(1)); S = []
    for j in range(len(P)): S.append(dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(np.stack([x, y[j] + A_[j] * np.sin(2 * np.pi * (x - box[0]) / lam)], 1)), .01)), w=w, c=c))
    return S
Z2 = [shapely.Polygon([(75, 110), (150, 95), (215, 180), (300, 240), (292, 330), (225, 318), (150, 235)])]
