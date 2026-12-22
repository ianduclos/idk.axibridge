"""One seed decides the paper, what lies on it, who walks and what job is being done to their things."""
from errand_sheet import *
COL = ["#AF3029", "#205EA6", "#66800B", "#BC5215", "#24837B"]
def recipe(seed):
    r = np.random.default_rng(seed*7919); W, H = size = [(300, 218), (218, 300), (300, 300), (420, 180), (170, 340)][r.integers(5)]; A = W*H/65400
    fine = lambda: dict(lane=r.uniform(.8, 2), speed=r.uniform(2, 3.5), turn=r.uniform(.15, .3), heavy=.8, w=r.choice([.35, .45, .6]), stops=int(r.integers(4, 9)), extra=int(r.integers(2, 7)))
    slow = lambda: dict(lane=r.uniform(4, 10), speed=r.uniform(.8, 1.8), turn=r.uniform(.06, .1), heavy=.9, w=r.choice([1.2, 1.6, 2.2]), arrive=26, eager=.15, stops=int(r.integers(2, 5)), extra=int(r.integers(4, 8)))
    fuss = lambda: dict(lane=.5, speed=1.5, turn=.4, heavy=.7, w=.3, stops=int(r.integers(8, 14)), extra=0)
    people = [[fine], [slow], [fine, slow], [fine, slow], [fine, slow, fuss], [slow, fuss]][r.integers(6)]; P = [f() for f in people]
    if r.random() < .6 and len(P) > 1: P[-1]["c"] = str(r.choice(COL))
    things = [[(int(3*A)+1, 35, 60), (int(9*A), 5, 15)], [(1, 45, 65), (int(38*A), 4, 17)], [(int(5*A)+1, 22, 42)], [(int(2*A)+1, 35, 55), (int(30*A), 4, 16)]][r.integers(4)]; N = sum(t[0] for t in things)
    job = r.choice(["move", "move", "back", "row"]); k = dict(near=.9)
    plan = [("move", int(N*r.uniform(.8, 1.3)))] if job == "move" else [("near", N), ("back", 2*N)] if job == "back" else [("row", int(N*1.4))]
    h = r.choice(["none", "thin", "rope"]); k.update(dict(none=dict(hand=0), thin=dict(hand=.3), rope=dict(hand=float(r.choice([.9, 1.5])), rope=8))[h])
    print(job, h, [f.__name__ for f in []] or len(P), size); return (size, things, plan, P), k
if __name__ == "__main__":
    a, b = int(sys.argv[1]), int(sys.argv[2])
    for s in range(a, b+1): x, k = recipe(s); mk(f"run-{s}", s, *x, **k)
