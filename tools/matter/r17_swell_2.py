"The line is what a hand and its calmer memory don't agree on."
from r17_swell_lib import *
for nm, h, sd, ln, box, turn, m in [("q2a", "dance_fluidity", 2, 2.2, (-10, -20, 640, 470), 0, 34), ("q2b", "mime_dragon", 2, 2.2, (20, 10, 560, 400), 0, 30), ("q2c", "dancer_zachary", 2, 2.2, (20, 10, 560, 400), 1.2, 34)]:
    p = silk(fit(hand(h, sd, ln, box), box, turn)[0], 2.5); g = between_(p, calm(p, m), .7)
    show(nm, outside(rows((30, 24, 534, 372), .8, .5, INK), g), T)
