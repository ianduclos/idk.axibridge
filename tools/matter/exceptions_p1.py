"""Bare probes: Part II alone, Part III alone, then the Round."""
import numpy as np
import ink
from exceptions_round_v1 import Clerk, vec
T = "exceptions"

for s in (1, 2):
    c = Clerk(s); c.walk(filing=False); ink.save(T, f"o-01-walk-{s}", c.out(), seed=s)
c = Clerk(3, error=60); c.walk(filing=False); ink.save(T, "o-01-walk-err60", c.out(), seed=3)

# one attestation, countersigned three times, with nothing else in the parish (enlarged)
def one(name, times=1, size=(16, 11.6), start=(6.4, 7.2), seed=1, **k):
    c = Clerk(seed, credit=0, **k); c.put(start)
    for _ in range(times): c.circuit(hand=1, heading=-100 + c.r.uniform(-3, 3))
    ink.save(T, name, c.out(), size=size, seed=seed, params=k, pen=0.12)
one("o-02-attestation"); one("o-02-countersigned", 4, seed=2)
# the clinamen by itself
c = Clerk(4); c.put((7, 8)); 
for _ in range(9): c.circuit((36, -36), 2.25, 1, -100 + c.r.uniform(-3, 3))
ink.save(T, "o-02-clinamen", c.out(), size=(16, 11.6), seed=4, pen=0.12)
# a hundred and ten, one after the other, no walk: the heap without its parish
c = Clerk(5); c.place = np.array([150., 109.]); c.put(c.place); c.settle(110)
ink.save(T, "o-02-heap-alone", c.out(), seed=5)
for s in range(1, 5):
    c = Clerk(s); ink.save(T, f"o-03-round-{s}", c.round(), seed=s); print(s, c.log[-1])
