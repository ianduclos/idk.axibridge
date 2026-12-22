"""mechanism2 (f): 24 fresh seeds of the two inherited generators, saved into this thread."""
import sys
sys.path.insert(0, "tools/matter")
import ink
import mechanism_gen as G1
import mechanism_parted_gen as G2
for s in range(901, 913):
    for tag, g in (("clear", G1), ("parted", G2)):
        try:
            st, size = g.generate(s); ink.save("mechanism2", f"mechanism2_f_inherit-{tag}-{s}", st, size=size, seed=s, params=dict(gen=g.__name__)); print("ok", tag, s, flush=True)
        except FileExistsError: print("exists", s)
        except Exception as e: print("FAIL", tag, s, repr(e)[:200])
