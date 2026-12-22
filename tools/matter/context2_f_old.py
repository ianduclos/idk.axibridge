"""context2: run the inherited first-half generators on fresh seeds, saved in this thread.
    python tools/matter/context2_f_old.py 700 12"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import ink, context_gen, context_quote_gen
if __name__ == "__main__":
    s0, n = int(sys.argv[1]), int(sys.argv[2])
    for tag, g in (("rows", context_gen), ("quote", context_quote_gen)):
        for s in range(s0, s0 + n):
            t = time.time(); S, size = g.generate(s); ink.save("context2", f"f-old-{tag}-{s}", S, size=size, seed=s, params={}); print(tag, s, len(S), round(time.time() - t, 1), flush=True)
