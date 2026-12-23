"""Probe a, question 1: the one line of round 14, its rim pinned to the sheet. Plain Tutte weights (tutte), then harmonic ones (kept)."""
from r15_press_flat import *
def a1(uniform=False): L = body("a02-one-line"); M = Mesh(rim(L), 2.5); M.lay(frame(M), uniform=uniform); return M.draw(L, .3)
if __name__ == "__main__":
    S = a1(); look("a1-c1", S, T, box=(455, 330, 130, 82))
    if "keep" in sys.argv: save("a01-one-line-laid-flat", S, "One closed line, the body of round 14, with its outline pinned to the four sides of the sheet; the notches between its parts have become seams.", T)
