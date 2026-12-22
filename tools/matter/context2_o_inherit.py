"""24 fresh seeds of the first half's generators, saved in this thread."""
import sys, time, ink, context_gen as A, context_quote_gen as B
for M, n, seeds in ((A, "rows", range(7001, 7015)), (B, "quote", range(7001, 7011))):
    for s in seeds:
        t = time.time(); S, size = M.generate(s)
        ink.save("context2", f"o-00-inherited-{n}-{s}", S, size=size, seed=s, params=M.choose(s, {}), pen=.3); print(n, s, round(time.time() - t, 1), flush=True)
