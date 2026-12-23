"""a, Q1: the demand is the same everywhere. The only event is a place where the pen may not land, and the ink it owes afterwards."""
from r15_debt_lib import *
def a01(d=.5, back=False):
    P = rows((30, 32, 534, 356), 1.7); J, I = P.shape[:2]
    H = shapely.union_all([shapely.LineString([(95, 20), (150, 190), (118, 300), (205, 410)]).buffer(17, cap_style="flat", join_style="mitre"),
                           shapely.Polygon([(300, 150), (395, 118), (420, 205), (318, 262)])])
    may = ~inside(H, P)[None]; D = np.full((J, I, 1), d); w = .5
    o, left = owe(D, may, np.ones((1, 1)), A([1.9]), .1, A([.5]), np.zeros((J, 1)), back=back)
    print("ink per row, mm:", (o[0].sum(1) * .1).min().round(1), (o[0].sum(1) * .1).max().round(1))
    return strokes(o[0], P, "#100F0F", w)
if __name__ == "__main__":
    show("a1", a01(), boxes=[(100, 150, 120, 85), (380, 120, 120, 85)]); show("a1b", a01(back=True), boxes=[(100, 150, 120, 85), (380, 120, 120, 85)])
