"""q03: the same sewing as q03-planned-to-touch-no-outline, whole; that one ran off the top of its sheet by my mistake."""
from r4_kimono_lib import *; import json
d=json.load(open(ink.ROOT/T/"all/q03-planned-to-touch-no-outline.json")); S=[np.array(s["p"]) for s in d["strokes"]]; save("q03-planned-to-touch-whole",[s+[95,185] for s in S],(960,760),seed=3,px=3200,params=d["params"])
