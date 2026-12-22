"""exceptions2, Fable: run the two inherited generators on 24 fresh seeds each, into the new thread."""
import sys
sys.path.insert(0, "tools/matter")
import ink
import exceptions_gen as G1
import exceptions_refusal_gen as G2

for tag, G in (("round", G1), ("refusal", G2)):
    for s in range(700, 724):
        st, size = G.generate(s)
        try:
            ink.save("exceptions2", f"f-in-{tag}-{s}", st, size=size, seed=s, params={"inherited": tag})
        except FileExistsError:
            pass
print("ok")
