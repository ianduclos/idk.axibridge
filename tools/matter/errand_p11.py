from errand_sheet import *
BLUE, RED, GRN, ORG = "#205EA6", "#AF3029", "#66800B", "#BC5215"
F = dict(turn=.25, heavy=.8, speed=4, lane=1.4, w=.45, stops=8); B = dict(turn=.08, heavy=.9, arrive=24, eager=.15, speed=1.6, lane=6, w=1.8, stops=4)
# to and fro between two far places while the middle is being rearranged
mk("p16-tofro-1", 41, (420, 200), [(3, 30, 48), (22, 5, 18)], [("move", 34)], [dict(F, fix=[(.04, .35), (.96, .6)], via=[0, 1], lane=2.2, w=.6)], hand=0)
# always back to one spot
mk("p16-hub-1", 42, (218, 300), [(3, 30, 45), (20, 5, 16)], [("move", 30)], [dict(F, fix=[(.5, .93)], via=[0, -1, 0, -2, 0, -3, 0, -4, 0, -5, 0, -6], lane=1.)], hand=1.4, warm=200)
# two shuttles that cross, one heavy one fine, nobody knows
mk("p16-cross-1", 43, (300, 218), [(2, 40, 58), (26, 4, 16)], [("move", 34)], [dict(F, fix=[(.08, .1), (.93, .88), (.5, .2)], via=[0, 1, 2, 1], lane=1.5), dict(B, fix=[(.12, .9), (.9, .14)], via=[0, 1], lane=5)], hand=0)
mk("p16-cross-2", 44, (218, 300), [(4, 28, 50), (24, 4, 14)], [("near", 28), ("back", 60)], [dict(F, fix=[(.1, .06), (.35, .95)], via=[0, 1], lane=1.7, w=.5), dict(B, fix=[(.06, .5), (.93, .36), (.8, .7)], via=[0, 1, 0, 2], lane=4, w=1.5, c=BLUE)], near=1.1, hand=0, warm=250, after=0)
