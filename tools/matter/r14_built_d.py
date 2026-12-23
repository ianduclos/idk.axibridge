"""Windows on the big body of r14_built_c.big (laid once, kept in work/)."""
from r14_built_lib import *
def body(n="big"): return pickle.load(open(WORK / f"{n}.pkl", "rb"))
V = dict(w1=(1320, 1009, 402, 576, 0, (420, 594)), w2=(779, 479, 576, 402, 0, A2), w3=(1267, -20, 576, 402, 0, A2), w4=(472, 702, 576, 402, 0, A2))
def keep():
    S = body(); v = V["w1"]; save("a04-corner-of-a-larger-one", window(S, *v), "One corner of a body two and a half times as long as the paper: three closed lines run out into a point and come back.", T, size=v[5])
    save("a05-only-the-wing", window(S, *V["w3"]), "The same large body where it ends: most of it is off the paper and the empty paper counts.", T)
    save("a06-inside-where-it-is-tightest", window(S, *V["w2"]), "The same large body from inside, at the place where everything has to pass between three pegs.", T)
if __name__ == "__main__":
    if sys.argv[1] == "f4": S = [{**s, "w": 3. if s["c"] == ORANGE else 2.} for s in body("f4")]; look("f4", window(S, 640, 720), T); sys.exit()
    if "keep" in sys.argv: keep(); sys.exit()
    S = body()
    for a in sys.argv[1:]: v = V[a]; look(a, window(S, *v), T, size=v[5])
