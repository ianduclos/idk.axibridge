"""Probe b, question 6: the robot changes its mind. It believes A, tears its map, then drops A for B. Recognitions it had let go stay lost.
Black: the map it ends with. Red: the map it had while it believed A, only where the two differ."""
from r15_press_b2 import *
def mind(A_, B_, box=(48, 45, 546, 375), pitch=3., step=2.5, near=3.5, doubt=.45, patch=6, w=.4, gone=.6):
    W = Walk([rows(pitch, box)], step); W.near(near, w=.2); W.belief(W.at(*A_[0]), W.at(*A_[1]), patch=patch); W.solve(doubt, anneal=20, rounds=18); X1 = W.X.copy(); k = W.kept; n0 = len(W.E[0][0]); keep = k[n0:n0 + len(W.E[1][0])] > .25
    W.E = [W.E[0], tuple(e[keep] for e in W.E[1])]; W.belief(W.at(*B_[0]), W.at(*B_[1]), patch=patch); W.solve(doubt, anneal=20, rounds=18); X2 = W.X; d = np.hypot(*(X1 - X2)[:, :2].T) > gone; d = nd.binary_dilation(d, iterations=2); S = W.draw(w, INK); q = W.paths[0]; lab, m = nd.label(d)
    for i in range(1, m + 1):
        r = np.flatnonzero(lab == i)
        if len(r) > 6: W.paths = [r]; S += W.draw(w, RED, X=X1)
    W.paths = [q]; print("red runs", m, X1.min(0)[:2].round(), X1.max(0)[:2].round(), X2.min(0)[:2].round(), X2.max(0)[:2].round()); return S
JOBS3 = dict(m1=dict(A_=((190, 130), (420, 290)), B_=((400, 110), (250, 300))), m2=dict(A_=((150, 200), (450, 220)), B_=((330, 90), (300, 330))))
if __name__ == "__main__":
    for t in sys.argv[1:]: look("b3-" + t, crop(mind(**JOBS3[t]), (8.2, 8.2, 577.6, 403.6)), T)
