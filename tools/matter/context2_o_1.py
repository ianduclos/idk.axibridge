"""Twelve bare probes: what the carried rule does when the land is not a rectangle."""
from context2_o_lib import *
import time
W, H = 300, 218
silt = lambda s: mat("fill_silt", s, settle=0, dropped=0, second="no", margin=6)
def ruled(n, a=0., step=.3):
    y = np.linspace(-120, 338, int(458 / n)); L = [np.c_[np.arange(-150, 450, step), np.full(int(600 / step), k)] for k in y]; return C.crop(C.turn(L, a, (150, 109)), W, H, 6)
P = {}
def probe(f): P[f.__name__] = f; return f

@probe
def ruled_on_wire(): go("01-ruled-clings-to-wire", cling(ruled(2.2, .12), mat("outsider", 5, margin=20), 4, 7))
@probe
def silt_on_machine(): go("01-silt-clings-to-machine", cling(silt(3), mat("contraption", 8, margin=16), 3, 5))
@probe
def drift_on_bag(): go("01-drift-clings-to-bag", cling(mat("liquid_drift", 9007, margin=6), mat("xray", 12, margin=20), 4, 7))
@probe
def all_on_path(): go("02-telling-played-on-wire", cling(mat("vectors", 21, margin=8), mat("outsider", 9, margin=14), 1e3, 1e4, jump=5))
@probe
def all_on_path_jumps(): go("02-drift-played-on-machine-with-leaps", cling(mat("liquid_drift", 9011, margin=6), mat("contraption", 14, margin=14), 1e3, 1e4))
@probe
def refused_by_body():
    m = region_of(mat("nottext", 31, margin=30), (W, H), 4); go("03-silt-refused-by-carried", serve(silt(7), land(m), jump=None))
@probe
def body_refuses():
    m = region_of(mat("nottext", 31, margin=30), (W, H), 4); go("03-carried-refuses-silt", serve(silt(7), land(~m), jump=None, answer=9))
@probe
def ruled_refused():
    m = region_of(mat("volume", 44, margin=26), (W, H), 2.5); go("03-ruled-refused-by-thrown", serve(ruled(1.6, .4), land(m), jump=None, answer=9))
@probe
def own_ground():
    S = mat("vectors", 33, margin=8); out = [S[0]]
    for p in S[1:]: out += cling([p], out, 1.5, 4)
    go("04-telling-clings-to-itself", out)
@probe
def own_ground2():
    S = mat("volume", 51, margin=8); out = [S[0]]
    for p in S[1:260]: out += cling([p], out, 2, 5)
    go("04-thrown-clings-to-itself", out)
def plots(gen, s, donor, ds, name, close=1.2, k=1.):
    m = region_of(mat(gen, s, margin=12), (W, H), close); l, n = label(m); D = donor; out = []; c = np.vstack(D).mean(0)
    for i in range(1, n + 1):
        q = l == i; 
        if q.sum() * .0625 < 60: continue
        ys, xs = np.nonzero(q); at = A([xs.min(), ys.min()]) * .25 + A([np.ptp(xs), np.ptp(ys)]) * .25 * A([.5, .5]); out += serve([(p - c) * k + at for p in D], land(q), jump=4)
    go(name, out); print(n, "lands")
@probe
def lands_of_signs(): plots("contraption_signs", 6, mat("vectors", 21, margin=8), 0, "05-every-sign-served-the-same-telling")
@probe
def lands_of_signs2(): plots("contraption_signs", 11, mat("liquid_drift", 9007, margin=6), 0, "05-every-sign-served-the-same-drift")
if __name__ == "__main__":
    for k in sys.argv[1:] or P:
        t = time.time()
        try: P[k]()
        except FileExistsError: print("exists", k)
        except Exception as e: print("FAILED", k, repr(e))
        print("  ", round(time.time() - t, 1), flush=True)
