"""Q1: how many colours has ONE pen? A curve winds round itself; every turn round a spot is one more pass there."""
from r14_mixing_lib import *
def wound(P, ink, w, angles, size=A2):
    p = smooth(P); n = np.abs(winding(p, size)); print("depth", {k: round(float((n == k).mean()), 3) for k in range(n.max() + 1)}); S = []
    for k in range(1, min(n.max(), len(angles)) + 1): S += fill(sdf(n >= k), ink, w, angles[k - 1], size=size)
    return S, p
if __name__ == "__main__":
    P = [(60, 90), (250, 30), (500, 60), (555, 230), (430, 385), (190, 380), (45, 250), (150, 110), (380, 95), (490, 200), (400, 320), (230, 330), (120, 220), (215, 120), (360, 150), (350, 280), (240, 265), (270, 170), (450, 130), (560, 330), (330, 395), (90, 340), (30, 170)]
    S, p = wound(P, "o200", 2., (8, 98, 53, 143)); look("q1", S, T)
