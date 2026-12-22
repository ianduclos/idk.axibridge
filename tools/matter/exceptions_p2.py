"""Each article leaned on by itself, and the Statute's own contradictions tried both ways."""
import ink
from exceptions_round_v1 import Clerk
T = "exceptions"
def go(name, seed, **k):
    c = Clerk(seed, **k); ink.save(T, name, c.round(), seed=seed, params=k); print(name, c.log[-1])
go("o-04-dialect-36-literal", 11, turns=(90, 54))       # Art. VIII read to the letter: does not close
go("o-04-dialect-36-spike", 12, turns=(150, 114))
go("o-04-dialect-72-star", 13, turns=(144, 72))
go("o-04-dialect-72-needle", 14, turns=(165, 93))
go("o-04-dialect-72-pentagon", 15, turns=(72, 0))
go("o-04-dialect-144", 16, turns=(150, 6))
go("o-05-negligent", 17, diligence=(0.1, 0.1, 0))
go("o-05-negligent-levy300", 18, diligence=(0.1, 0.1, 0), levy=300)
go("o-05-only-corners", 19, diligence=(0.3, 0.3, 0.3), corner_zeal=5, levy=200)
go("o-05-pace4-error60", 20, pace=4, error=60)
go("o-05-pace1-error60", 21, pace=1, error=60)
go("o-05-verge-wide", 22, verge=(5, 90))
go("o-05-zealous", 23, diligence=(3, 3, 3), levy=300)
go("o-05-faulty", 24, fault=0.3, countersign=0, turns=(144, 72))
go("o-05-side9", 25, side=9)
go("o-05-side20", 26, side=20, diligence=(.6, .6, .1), levy=60)
