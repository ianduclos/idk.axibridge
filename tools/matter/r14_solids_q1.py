"""q1: the plain reading of the request. Every big face gets three transparent fills in different pens, each with its own idea of where the face ends."""
from r14_solids_things import *
def order(i, j, X, Y): return {(1, 0): 1., (0, 1): -1.}.get((i, j), float(i - j)) + 0 * X
def scene(): return Scene([put(block_L(), 118, (205, 262), rotm(-.5, .75, .35)), put(annulus(1, .52, .16), 96, (250, 150), rotm(.9, .95, .2)), put(wedge(), 52, (508, 92), rotm(2.3, .9, -.6))], order)
YEL, PINK, BLU, GRN = "#F2D04A", "#F09A9A", "#3171B2", "#7FA05A"
def q1():
    s = scene(); P = paper(); f1, f2, r1, r2 = s.face(0, 8), s.face(0, 6), s.face(1, 1), s.face(1, 0); S = []
    S += pen(marker(f1.moved(-9, 6) & P, 5., 14), 5., YEL) + pen(marker((r1).moved(12, -7) & P, 5., -40), 5., PINK) + pen(marker(s.face(2, 5) | s.face(2, 6).moved(4, 5), 5, 80), 5, PINK)
    n = nz(4, 6, 6.); w = lambda x, y: np.clip(.4 + n(x / W, y / H) * .8, 0, 1.1)
    S += pen(f1.grow(-1.5).cut(silt(70, 345, 130, 392, ACTS["key"], 5.6, 4.4, w, lambda x, y: w(y, x))), .5, BLU)
    S += pen(r1.grow(-1).cut(rows(r1.bbox(), ACTS["latch"], 7, 5, 6.4, 52)), .3, K)
    S += pen(r2.moved(-4, 3).cut(rows((150, 60, 350, 260), A([[0, 0], [1, 0]]), 4, 1, 1.6, -38)), .5, BLU)
    S += pen(f2.grow(3).cut(rows(f2.bbox(), ACTS["crook"], 4.2, 3.2, 4.4, 60)), .3, K)
    S += pen(s.face(2, 6).grow(-1).cut(rows((440, 20, 580, 170), ACTS["step"], 3.4, 2.8, 3.5, 20)), .3, K)
    return S + s.lines(.7)
if __name__ == "__main__":
    S = q1(); look("q1", S); look("q1-c", S, box=(100, 200, 150, 105))
