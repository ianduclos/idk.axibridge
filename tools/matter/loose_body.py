"""BVH reader: world rotation and position of every joint."""
from loose_lib import *
def bvh(f, step=2, a=0, b=None):
    L = Path(f).read_text().split("\n"); names, par, ch, off, st = [], [], [], [], []; i = 0
    while not L[i].startswith("MOTION"):
        w = L[i].split()
        if w and w[0] in ("ROOT", "JOINT"): names.append(w[1]); par.append(st[-1] if st else -1); st.append(len(names) - 1); ch.append([]); off.append([0, 0, 0])
        elif w and w[0] == "End": st.append(None)
        elif w and w[0] == "}": st.pop()
        elif w and w[0] == "OFFSET" and st[-1] is not None: off[st[-1]] = [float(x) for x in w[1:]]
        elif w and w[0] == "CHANNELS": ch[st[-1]] = w[2:]
        i += 1
    M = np.array([np.fromstring(l, sep=" ") for l in L[i + 3:][a:b][::step] if l.strip()]); c = 0; R, T = [], []
    for j in range(len(names)):
        t = np.tile(np.array(off[j], float), (len(M), 1)); r = np.tile(np.eye(3), (len(M), 1, 1))
        for n in ch[j]:
            v = M[:, c]; c += 1; k = "XYZ".index(n[0])
            if "pos" in n: t[:, k] = v
            else:
                q = np.radians(v); m = np.zeros((len(M), 3, 3)); m[:, k, k] = 1; u, w_ = (k + 1) % 3, (k + 2) % 3
                m[:, u, u] = m[:, w_, w_] = np.cos(q); m[:, u, w_] = -np.sin(q); m[:, w_, u] = np.sin(q); r = r @ m
        if par[j] >= 0: t = T[par[j]] + np.einsum("nij,nj->ni", R[par[j]], t); r = R[par[j]] @ r
        R.append(r); T.append(t)
    return names, R, T
def rel(B, pen, paper):                              # pen's position in the paper-joint's own frame
    n, R, T = B; i, j = n.index(pen), n.index(paper)
    return np.einsum("nji,nj->ni", R[j], T[i] - T[j])
