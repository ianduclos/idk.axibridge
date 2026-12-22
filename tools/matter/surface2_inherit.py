"""surface2: 24 fresh seeds of the two inherited generators (frozen; imported, not edited)."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import ink, surface_gen, surface_tied_gen
for g, tag, seeds in ((surface_gen, "folded", range(2001, 2017)), (surface_tied_gen, "tied", range(3001, 3009))):
    for s in seeds:
        t = time.time(); S, size = g.generate(s)
        try: ink.save("surface2", f"f-in-{tag}-s{s}", S, size=size, seed=s, params={"gen": g.__name__}); print(tag, s, round(time.time() - t, 1), len(S), size, flush=True)
        except FileExistsError: print("exists", s)
