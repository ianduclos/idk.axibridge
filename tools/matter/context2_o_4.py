from context2_o_plough import *
import time
def run(seed, name, S, **k):
    t = time.time(); L0 = length(S); o = falls(S, seed, (W, H), **k); t1 = time.time() - t; go(f"11-{name}-{seed}", o, seed=seed, **k); print("   x", round(length(o) / L0, 2), "in", round(t1, 1), "s", flush=True)
run(1, "falls", silt(12, size=4.)); run(2, "falls", silt(40, size=4.5)); run(3, "falls", silt(7, size=6.), c=10, n=4, big=.6)
run(4, "falls", silt(61, size=4.), n=10, big=.3, c=5); run(5, "falls-apart", silt(23, size=5.), gather=0., n=7)
run(6, "falls-evict", silt(90, size=4.5), mode="evict", c=12); run(7, "falls-on-fill", mat("fill", 9007, margin=6)); run(8, "falls-on-drift", mat("liquid_drift", 9011, margin=6), n=5)
run(9, "falls-on-poured", mat("fill_poured", 9004, margin=6))
