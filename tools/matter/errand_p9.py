from errand_sheet import *
BLUE, RED = "#205EA6", "#AF3029"
fine = dict(lane=1.2, speed=3, turn=.2, heavy=.8, w=.45); slow = dict(lane=8, speed=1.2, turn=.07, heavy=.9, w=1.6, arrive=26, eager=.15)
mk("p14-seam-on", 31, (300, 218), [(1, 50, 60), (45, 4, 20)], [("move", 45)], [dict(fine, stops=8, extra=4)], hand=0, seam=True)
mk("p14-seam-off", 31, (300, 218), [(1, 50, 60), (45, 4, 20)], [("move", 45)], [dict(fine, stops=8, extra=4)], hand=0)
mk("p14-slow-1", 32, (218, 300), [(4, 30, 55), (10, 6, 18)], [("move", 18)], [dict(slow, stops=4, extra=5, speed=2, w=2)], hand=.35)
mk("p14-slow-2", 33, (300, 218), [(6, 25, 45)], [("near", 7), ("back", 30)], [dict(slow, stops=4, extra=5, speed=1.5, lane=5, w=1.4)], near=.8, hand=.3, warm=350, fuss=5, after=0)
mk("p14-three-1", 34, (300, 300), [(2, 40, 60), (40, 4, 18)], [("move", 50)], [dict(fine, stops=6, extra=6, lane=1.), dict(slow, extra=6, stops=3, w=1.5), dict(fine, stops=12, extra=0, turn=.4, lane=.5, speed=1.5, w=.3, c=RED)], hand=.0)
mk("p14-rope-1", 35, (300, 218), [(3, 25, 45), (14, 5, 15)], [("move", 30)], [dict(fine, stops=5, extra=5, lane=1.5)], hand=1.5, rope=8, ropew=.3)
