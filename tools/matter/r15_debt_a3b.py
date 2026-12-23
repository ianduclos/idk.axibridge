from r15_debt_a3 import *
def rowsof(o, P, q, w, c):
    S = []
    for j in range(len(o)):
        k = np.flatnonzero(np.diff(np.r_[0, o[j].astype(int), 0]))
        for a, b in zip(k[::2], k[1::2]): S.append(dict(p=A([[P[j, 0, 0] + a * q + w / 2 + .05, P[j, 0, 1]], [P[j, 0, 0] + b * q - w / 2 - .05, P[j, 0, 1]]]), w=w, c=c))
    return S
def v(u0, u1, g, k2, q=1.2, pitch=1.6, w=.7):
    P = rows((32, 34, 530, 352), pitch, q); J, I = P.shape[:2]; t = np.linspace(0, 1, J); x = np.zeros((J, 3)); x[:, 2] = k2 * t
    u = np.broadcast_to((u0 + (u1 - u0) * t)[:, None], (J, I)).copy(); return rowsof(loop(u, J, A(g, float), x, 3) > 0, P, q, w, "#100F0F")
V = dict(a=(.0, .3, (1, .5, .12), 0), b=(.1, .1, (1, .5, .1), 60.), c=(.0, .6, (1, .2, .03), 0), d=(.05, .25, (1, .1, .012), 30.))
if __name__ == "__main__": k = sys.argv[1]; show("a3-" + k, v(*V[k]))
