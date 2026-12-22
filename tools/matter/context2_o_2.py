from context2_o_plough import *
import time
P = {}
def probe(f): P[f.__name__] = f; return f
B = lambda: body("nottext", 31, (150, 40, 260, 180), 4)
@probe
def a(): go("06-ploughed", fall(silt(7), B(), 8))
@probe
def b(): go("06-evicted", fall(silt(7), B(), 14, "evict"))
@probe
def c(): go("06-turned-out", fall(silt(7), B(), 8, "pocket"))
@probe
def d():
    S = silt(12, size=4.5); r = rg(4)
    for k in range(5):
        x, y, s = r.uniform(10, 190), r.uniform(10, 110), r.uniform(70, 110); S = fall(S, body(str(r.choice(["nottext", "volume", "xray"])), int(r.integers(1, 200)), (x, y, x + s, y + s), 4), 6)
    go("07-five-falls", S)
@probe
def e():
    m = body("nottext", 31, (20, 60, 90, 150), 4); S = silt(7); last = 0
    for t in np.linspace(0, 1, 45): S = fall(S, shifted(m, 175 * t, 40 * np.sin(4 * t)), 5)
    go("07-dragged", S)
@probe
def f():
    S = silt(7); m = body("volume", 44, (20, 20, 110, 110), 3)
    for k in range(4): S = fall(S, shifted(m, 62 * k, 26 * k), 7, "evict")
    go("07-four-steps-evicted", S)
@probe
def g(): go("08-poured-ploughed", fall(mat("fill_poured", 9004, margin=6), body("contraption", 8, (60, 30, 240, 190), 5), 7))
@probe
def h(): go("08-drift-evicted", fall(mat("liquid_drift", 9011, margin=6), body("xray", 12, (90, 30, 220, 190), 4), 16, "evict"))
if __name__ == "__main__":
    for k in sys.argv[1:] or P:
        t = time.time()
        try: P[k]()
        except FileExistsError: print("exists", k)
        except Exception as x: print("FAILED", k, repr(x))
        print("  ", k, round(time.time() - t, 1), flush=True)
