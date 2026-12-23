"""b, Q1: the ringers' body rebuilt from k of its own pieces. k = 1: everything is the same stretch of line."""
from r15_debt_bits import *
if __name__ == "__main__":
    k, ln = int(sys.argv[1]), float(sys.argv[2]); S, z = load("r14-built/all/a01-two-ringers-again"); Q = pieces(S, ln); code = book(Q["z"], k); R, i, e = rebuild(Q, code, S)
    print(len(R), "pieces; used", np.bincount(i, minlength=k), "error mm median, p99", np.percentile(e, [50, 99]).round(2))
    R = L.crop(R, (8, 8, 578, 404)); show(f"b1-{k}-{ln:g}", R, z, [(140, 190, 120, 85), (330, 220, 120, 85)])
