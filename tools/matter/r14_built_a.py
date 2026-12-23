"""Questions 1 and 2: the original, laid again with curves and without loose ends."""
from r14_built_lib import *
def a1(k=.78, pitch=.9, w=.3, fr=45, soft=7.):
    Q = bells(W=576 * k, H=409.6 * k); P = Pegs(Q[0], (9 - fr, 5 - fr, 9 + 576 * k + fr, 5 + 410 * k + fr)); ruled(P, 1); P.path(Q[1:]); print(P.n, P.total(), sound(P))
    L = laid("a1", P, pitch, 2.); L = smooth(L, P, soft); n = len(L); L = trim(L, 2 * pitch); print("lines", n, "->", len(L)); return middle(strokes(L, w, (INK, RED, INK, INK, INK, BLUE, INK, INK, YELLOW)))
if __name__ == "__main__":
    S = a1(); look("a1", S, T); look("a1-c", S, T, box=(240, 60, 100, 70))
    if "keep" in sys.argv: save("a01-two-ringers-again", S, "The round 13 sheet with the same eight bells and the same mistake, its bends laid as curves and its loose ends cut back into the body.", T)
