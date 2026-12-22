from context2_o_plough import *
import time
P = {}
def probe(f): P[f.__name__] = f; return f
def drag(S, m, path, c=5., mode='plough', calm=False, gap=2.): return Body(m).drag(S, path, c, mode, calm, gap)
bez = lambda *p: (lambda t, q: sum(k * (1 - t) ** (3 - i) * t ** i * q[i] for i, k in enumerate((1, 3, 3, 1))))(np.linspace(0, 1, 80)[:, None], A(p, float))
@probe
def a(): go("09-dragged-taut", drag(silt(7), body("nottext", 31, (12, 60, 82, 150), 4), bez((0, 0), (60, 90), (120, -60), (195, 10)), 5, gap=4))
@probe
def b(): go("09-dragged-fine-steps-taut", drag(silt(12, size=4.), body("volume", 44, (10, 20, 60, 80), 3), bez((0, 0), (150, 0), (0, 110), (205, 110)), 4, gap=1.5))
@probe
def c():
    S = silt(12, size=4.); S = drag(S, body("xray", 12, (10, 130, 70, 200), 4), bez((0, 0), (70, -10), (140, -60), (215, -100)), 6, gap=3); S = drag(S, body("nottext", 31, (110, 8, 160, 50), 4), bez((0, 0), (0, 60), (20, 90), (-20, 150)), 4, gap=3); go("09-two-dragged-across", S)
@probe
def d():
    S = silt(12, size=4.); r = rg(4)
    for k in range(7):
        x, y, s = r.uniform(10, 190), r.uniform(10, 110), r.uniform(60, 110); S = Body(body(str(r.choice(["nottext", "volume", "xray"])), int(r.integers(1, 200)), (x, y, x + s, y + s), 4)).fall(S, c=7)
    go("10-seven-falls", S)
@probe
def e():
    S = mat("fill", 9007, margin=6); go("10-fill-dragged", drag(S, body("nottext", 31, (20, 40, 100, 140), 4), bez((0, 0), (60, 60), (90, -40), (160, 40)), 6, gap=4))
@probe
def f():
    y = np.linspace(8, 210, 60); S = [np.c_[np.linspace(6, 294, 900), np.full(900, k)] for k in y]; go("10-ruled-dragged", drag(S, body("nottext", 31, (12, 60, 82, 150), 4), bez((0, 0), (60, 90), (120, -60), (195, 10)), 5, gap=1.5))
@probe
def g(): go("10-drift-dragged-calm", drag(mat("liquid_drift", 9007, margin=6), body("volume", 44, (10, 20, 90, 110), 3), bez((0, 0), (150, 0), (0, 90), (185, 90)), 5, calm=True, gap=5))
@probe
def h():
    S = silt(12, size=4.); m = body("volume", 44, (20, 20, 100, 100), 3); r = rg(9)
    m = Body(m)
    for k in range(9): S = m.fall(S, r.uniform([0, 0], [190, 110]), 9, "evict")
    go("10-nine-evictions", S)
if __name__ == "__main__":
    for k in sys.argv[1:] or P:
        t = time.time()
        try: P[k]()
        except FileExistsError: print("exists", k)
        except Exception as x: print("FAILED", k, repr(x))
        print("  ", k, round(time.time() - t, 1), flush=True)
