"""Question 4: larger than the paper. Where does the window sit?"""
from r14_built_lib import *
def big():
    "the first body, 2.4 times as large, a row longer, black and blue and red"
    k = 2.4; Q = bells(8, W=576 * k, H=410 * k); P = rung(Q, [(0, 2), (3, 2), (6, 2)], by=500); print("strands", P.total(), [P.total(i) for i in range(P.k)]); L = laid("big", P, 1.25, 6.); return strokes(smooth(L, P, 14.), .5, (BLUE, INK, RED))
def crowd():
    "sixty pegs wander over 1500 x 1100 mm, five rings round neighbours"
    r = np.random.default_rng(12); n = 44; W, H = 1500, 1060; q = r.uniform([60, 60], [W - 60, H - 60], (n, 2)); a = r.uniform(0, 7, n); Q = [q]; v = r.normal(0, 1, (n, 2))
    for t in range(60): v = .9 * v + .45 * r.normal(0, 1, (n, 2)); q = q + 11 * v; m = [20, 20]; q = np.where(q < m, 2 * A(m) - q, q); M = A([W - 20, H - 20]); q = np.where(q > M, 2 * M - q, q); Q.append(q)
    P = rung(Q, [(s, 5) for s in (0, 7, 14, 21, 28, 35)], by=400, most=9000); print("steps", P.done, "strands", P.total(), [P.total(i) for i in range(P.k)]); L = laid("crowd", P, 1.6, 8.); return strokes(smooth(L, P, 14.), .7, (INK, ORANGE, BLUE, INK, YELLOW, GREEN))
if __name__ == "__main__":
    for a in sys.argv[1:]: S = globals()[a](); chart(a, S); pickle.dump(S, open(WORK / f"{a}.pkl", "wb"))
