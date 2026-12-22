from r11_again_pages import *
import r11_again_rut as R, r11_again_lean as L
def rutpage(tremble=.4, metres=70, bored=60, name="q04-page"):
    W, H = 900, 640; q = [res(p, 1.) for p in hand("river_oxbow", 11, 7, (40, 40, 560, 560)) + hand("matisse", 12, 5, (330, 60, 520, 500))]; S = [st(p) for p in q]
    for k, c in enumerate([BLUE, YELLOW, RED, INK]): S += R.wander([s["p"] for s in S], W, H, metres, 20 + k, [c], bored=bored, tremble=tremble)
    look(name, S, (W, H)); return S
def q04():
    look("q04-nothing", [s for s in rutpage() if s["t"] == 0], (900, 640)); keepit("q04-four-copyists-one-rut", rutpage(), (900, 640), "Four copyists, one pen each, copy whatever is under the eye, their own lines and each other's included. Nobody chose the black place.")
def q05():
    W, H = 700, 500; q = [res(p, 1.) for p in hand("river_oxbow", 5, 9, (150, 60, 380, 380), "smooth")]; S = [st(p) for p in q]; look("q05-nothing", S, (W, H)); G = None
    for k, c in enumerate([BLUE, CYAN, YELLOW, RED]): x, G = L.lean(q, W, H, 18, k, 1., G=G); S += [st(p, c, .4, k + 1) for p in x]
    keepit("q05-always-to-one-side", S, (W, H), "Every line copies its neighbour a little to one side. The drawing grows a pelt, and each loose end grows into a limb.")
def q06():
    import r11_again_heal as E
    W, H = 760, 540; S = trim([st(p) for p in lines(W, H, 3.2, -.35, m=10, d=1.)], W, H, 10); look("q06-nothing", S, (W, H))
    for k in range(4): S, _ = cut(S, E.blot(200 + k * 7, W, H, .26, [34, 28, 24, 20][k]), 4); S, _ = E.grow(S, W, H, k, [BLUE, YELLOW, RED, CYAN][k], k + 1, turn_=.035, drawn=.12)
    keepit("q06-loose-ends-carry-on", S, (W, H), "Wounded four times. Each time the loose ends simply carry on, slightly wrong, until they touch something.")
if __name__ == "__main__":
    for n in sys.argv[1:]: globals()[n]()
