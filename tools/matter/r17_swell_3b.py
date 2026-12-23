from r17_swell_3 import *
P = lambda box: silk(hand("dance_fluidity", 2, 2.2, box)[0], 2.5)
p = P((-70, -30, 690, 600))
go("q3e", p, 85, [(262, 900), (130, 900)], L.A2, (12, 12, 570, 396), 1.0, .4, .42, [(200, 270, 90, 70), (12, 190, 90, 70)])
import json
from types import SimpleNamespace
_l = L.look; keep_ = []
def grab(name, S, *a, **k): keep_.append(S); return _l(name, S, *a, **k)
L.look = grab; go("q3e", p, 85, [(262, 900), (130, 900)], L.A2, (12, 12, 570, 396), 1.0, .4, .42)
L.save("a01-white-becomes-black", keep_[0], "One hand and its calmer memory each stop their own rows. Where the two part the line is paper, where they overlap it is black, and it passes through nothing in between.", T)
