"The four sheets that asked too much of the paper, again, with lifts where it is full."
from r13_stats_lib import *
for n in ("a01-knit-remembers", "a04-two-memories", "b01-first-said", "d03-every-moment-once"):
    d = json.loads((OUT / T / "all" / f"{n}.json").read_text()); S = spare([{**s, "p": A(s["p"], float)} for s in d["strokes"]], d["size"]); t = ink_time(S); print(n, len(d["strokes"]), "->", len(S), t)
    save(n + "-for-paper", S, d["size"], params=dict(why=d["params"]["why"] + " Here the pen lifts where four passes already lie.", ink=t), thread=T, px=5000)
