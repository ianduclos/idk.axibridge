import ink, exceptions_refusal as X
from exceptions_round import Parish, assess
T = "exceptions"
def r2(name, seed, **k):
    i = {}; s = X.sheet(seed, info=i, **k)
    ink.save(T, name, s, seed=seed, params=k); print(name, i, flush=True)
def r1(name, seed, **k):
    c = Parish(seed, **k); s = c.round()
    ink.save(T, name, s, size=c.size, seed=seed, params=k); print(name, k.get("levy"), c.log[-1], flush=True)
for s in range(201, 213): r1(f"o-11-second-sitting-{s}", s, **assess(s))
r1("o-11-lane-300", 61, levy=200, measure=2, diligence=(0, 0, 0), stride=3)
r1("o-11-lane-long-stride", 62, levy=90, measure=4, diligence=(0, 0, 0), stride=8)
r1("o-11-lane-pile", 63, levy=60, measure=6, diligence=(0, 0, 0), stride=1)
r2("o-12-one-land-one-hearing", 1, lots=1, hearings=1, patience=None, legs=4)
r2("o-12-one-land-four-hearings", 1, lots=1, hearings=4, patience=None, legs=4, adjournment=5)
for p in (2, 3, None): r2(f"o-12-patience-{p or 'never'}", 5, lots=7, hearings=1, patience=p, vacancy=.1, legs=9)
for s in range(301, 325): r2(f"o-13-registered-{s}", s, **X.register(s))
