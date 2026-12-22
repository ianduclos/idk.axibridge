"""solids2 / f: 24 fresh seeds of the inherited sewn-cloth generator, untouched."""
import sys, time
from ink import save
import solids_sewn_gen as g
for sd in range(int(sys.argv[1]), int(sys.argv[2])):
    t = time.time(); o, sz = g.generate(sd); save("solids2", f"f-inherit-{sd}", o, sz, sd, {}); print(sd, len(o), round(time.time() - t, 1), flush=True)
