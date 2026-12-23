"""a, Q2: three pens owe one colour together, the same colour all over the sheet. Each pen is refused somewhere; the others pay with the wrong ink, and it pays late."""
from r15_debt_lib import *
Y, R, B = "#D0A215", "#D14D41", "#205EA6"
def a02(h=(2.2, 2.6, 3.2), share=(.42, .36, .3), cols=(Y, R, B), pitch=1.55, down=0.):
    P = rows((36, 40, 348, 514), pitch); J, I = P.shape[:2]; K = A([absorb(c) for c in cols]); w = .7
    line = lambda q, r: shapely.LineString(q).buffer(r, cap_style="flat", join_style="mitre")
    no = [line([(20, 150), (190, 120), (250, 40)], 26), line([(120, 600), (150, 330), (96, 210)], 21), line([(400, 250), (215, 395), (240, 600)], 30)]
    may = A([~inside(n, P) for n in no]); D = np.broadcast_to(A(share) @ K, (J, I, 3)).copy()
    o, left = owe(D, may, K, A(h), .1, A([.5, .5, .5]), np.zeros((J, 3)), down_on=down)
    print("ink", o.mean((1, 2)), "debt max", np.abs(left).max((0, 1)))
    return [s for p in range(3) for s in strokes(o[p], P, cols[p], w)]
if __name__ == "__main__":
    z = (420, 594); bx = [(60, 100, 120, 85), (210, 330, 120, 85)]
    show("a2", a02(), z, bx); show("a2b", a02(down=.02), z, bx)
