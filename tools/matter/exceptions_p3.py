import numpy as np, ink
from exceptions_round import Parish, assess
T = "exceptions"
def go(name, seed, **k):
    c = Parish(seed, **k); s = c.round()
    ink.save(T, name, s, size=c.size, seed=seed, params=k); print(name, c.log[-1], flush=True)
for s in range(101, 125): go(f"o-06-assessed-{s}", s, **assess(s))
for st in (1, 4, 8): go(f"o-07-stride-{st}", 31, stride=st)
N = dict(levy=0, diligence=(0, 0, 0))
go("o-08-nil", 41, **N)
go("o-08-second-class", 42, sides=2)
go("o-08-upright", 43, size=(218., 300.))
go("o-08-fourth-is-short", 44, corner=1)
go("o-08-measure20", 26, measure=20, diligence=(.6, .6, .1), levy=60)
# unasked
go("o-09-nil-measure20", 51, measure=20, **N)
go("o-09-measure70", 52, measure=70, diligence=(.3, .3, .1), levy=14)
go("o-09-all-in-the-heap", 53, diligence=(0, 0, 0), levy=300, stride=6)
go("o-09-heap-stride8-measure9", 54, diligence=(0, 0, 0), levy=60, stride=8, measure=9)
go("o-09-small-parish", 55, size=(60., 44.))
go("o-09-strip-parish", 56, size=(300., 62.))
go("o-09-great-parish", 57, size=(900., 654.))
go("o-09-every-one-faulty", 58, fault=1, measure=7, countersign=0, diligence=(.6, .8, .1))
go("o-09-verge-is-the-parish", 59, verge=(5, 105), error=60, **N)
