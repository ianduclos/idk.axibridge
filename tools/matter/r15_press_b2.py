"""Probe b, questions 2 to 5, all from one function: a block of rows (or a saved line) as a walk, a list of false beliefs, a solver that trusts or doubts.
near: how far a pose recognises its neighbours (0: a bare chain). doubt: mm of disagreement at which a recognition is let go (None: never)."""
from r15_press_pose import *
def think(beliefs, box=(40, 40, 554, 380), pitch=3., step=2.5, near=0, doubt=None, rounds=20, w=.4, patch=0, before=None, line=None, bw=50., stiff=None, pins=(0,), col=INK, nearw=.3, turn=0., bq=0., bend=False, only=None):
    P = [rows(pitch, box)] if line is None else [p for p, _ in body(line)]; W = Walk(P, step)
    if near: W.near(near, w=nearw)
    if stiff: W.stiff(*stiff)
    for a, b in beliefs: W.belief(W.at(*a), W.at(*b), w=bw, patch=patch, turn=turn, q=bq)
    W.pins = [p % len(W.X) for p in pins]; t = time.time(); W.solve(doubt, anneal=20 if doubt else None, rounds=rounds); print(round(time.time() - t, 1), "s", W.X.min(0).round()[:2], W.X.max(0).round()[:2]); S = W.draw(w, col)
    if before: S = W.draw(before[1], before[0], X=W.X0) + S
    return W, S
def centre(S): X = np.vstack([s["p"] for s in S]); m = (X.min(0) + X.max(0)) / 2; print("size", np.ptp(X, axis=0).round()); return [{**s, "p": s["p"] - m + [297, 210]} for s in S]
FIVE = [((150, 110), (430, 300)), ((150, 110), (460, 110)), ((300, 210), (430, 300)), ((200, 320), (460, 110)), ((200, 320), (300, 210))]
JOBS = dict(p1=dict(beliefs=[((230, 160), (380, 265))], box=(120, 110, 474, 320), w=.5, rounds=15), p2=dict(beliefs=[((190, 130), (420, 290))], near=3.5, doubt=.5, patch=4),
  p3=dict(beliefs=FIVE, near=3.5, doubt=.5), p4=dict(beliefs=[((190, 130), (420, 290))], near=3.5, doubt=.3, pitch=3., before=(BLUE, .4), w=.4, patch=20, nearw=.05),
  p5=dict(beliefs=[((100, 230), (460, 240))], line="a02-one-line", step=2., w=.3), p6=dict(beliefs=FIVE, box=(120, 110, 474, 320), w=.5, rounds=30))
if __name__ == "__main__":
    for t in sys.argv[1:]: W, S = think(**JOBS[t]); S = centre(S) if t in ("p1", "p6") else S; look("b2-" + t, crop(S, (8.2, 8.2, 577.6, 403.6)), T)
