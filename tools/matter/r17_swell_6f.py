from r17_swell_6d import *
import sys
p = silk(fit(hand("mime_monkey_hands", 3, 1.3, (0, 0, 100, 100)), (-8, 16, 440, 384))[0], 3)
S = go("q6f", p, 70, 26, 8, 2.8, L.A2, ang=.1, boxes=[(180, 230, 90, 90), (20, 150, 90, 90)])
if len(sys.argv) > 1: L.save(sys.argv[1], S, "Every row starts at the line and runs one way until it has nothing left. The line is cut hard, but you only see it from one side.", T)
