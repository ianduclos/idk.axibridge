"""b, Q5 copies of copies: the patched body patched again from itself, n times. b, Q6: the body rebuilt from another sheet's cloth."""
from r15_debt_b4 import *
def again(n=4, cells=30, away=60.):
    R = load("r14-built/all/a01-two-ringers-again")
    for k in range(n): R = b4(R, cells, away, seed=2 + k, turns=16)
    return R
def other(body, cloth, cells=30, seed=2, edge=26.):
    B = load(cloth); W, H = B[1]; return b4(body, cells, 0., seed=seed, book=B, only=lambda x, y: (x > edge) & (y > edge) & (x < W - edge) & (y < H - edge))
if __name__ == "__main__":
    if sys.argv[1] == "again": R, z = again(int(sys.argv[2])); tag = "b5-again" + sys.argv[2]
    else: R, z = other("r14-built/all/a02-one-line", dict(debt="r15-debt/all/a02-three-pens-owe-one-colour", tanks="r14-solids/all/a05-tanks")[sys.argv[2]]); tag = "b6-" + sys.argv[2]
    show(tag, R, z, [(140, 190, 120, 85), (330, 220, 120, 85)])
