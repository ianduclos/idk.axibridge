"""The saved images. python r11_again_pages.py q01 q02 ..."""
from r11_again_lib import *
import r11_again_darn as D, r11_again_theseus as T, r11_again_copyist as C
P5 = [INK, BLUE, CYAN, YELLOW, RED]
def q01():
    W, H = 720, 520; S, _ = D.wear([st(p, INK, .4) for p in lines(W, H, 3.6, .08, m=12, d=1.)], W, H, 220, 4, [BLUE, GREEN, YELLOW, RED]); keepit("q01-worn-where-mended", S, (W, H), "A sheet of lines worn through where there is most thread and mended with more thread, 220 times. Four pens, four periods of mending.")
def q02():
    W, H = 700, 500; S = T.restore(T.start(W, H), W, H, 420, 3, tries=16, col=lambda g: T.GEN[min(4, int(g))]); keepit("q02-restored-from-itself", S, (W, H), "Every loss was filled with the best fitting piece from elsewhere on the same sheet, 420 times. The colour says how many times a piece has been a quotation.")
def q03():
    W, H = 700, 500; P = q = res(np.vstack(hand("river_oxbow", 5, 9, (60, 50, 580, 400), "smooth")), 1.); S = [st(P)]
    for g in range(1, 13): q, _ = C.copy(q, g, slip=.8); q = res(q, 1.); S.append(st(q, P5[min(4, 1 + (g - 1) // 3)], .4, g))
    keepit("q03-eye-skip", S, (W, H), "A line copied from its last copy twelve times by someone whose eye may come back to the wrong line. After nine copies he is caught in one small loop.")
if __name__ == "__main__":
    for n in sys.argv[1:]: globals()[n]()
