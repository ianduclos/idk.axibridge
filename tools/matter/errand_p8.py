from errand_sheet import *
BLUE, RED = "#205EA6", "#AF3029"
fine = dict(lane=1.2, speed=3, turn=.2, heavy=.8, w=.45); bold = dict(lane=8, speed=.8, turn=.06, heavy=.9, w=2.)
mk("p12-putback-1", 21, (300, 218), [(6, 25, 50)], [("near", 6), ("wait", 150), ("back", 40)], [dict(fine, stops=5, extra=4, w=.7, lane=2.4)], near=.9, hand=0, fuss=4, warm=300, after=0)
mk("p12-putback-2", 22, (218, 300), [(3, 45, 70), (12, 8, 20)], [("near", 15), ("wait", 60), ("back", 60)], [dict(bold, extra=5, stops=5, speed=2.5)], near=.7, hand=.3, fuss=4, warm=300, after=0)
mk("p13-two-1", 23, (300, 218), [(2, 40, 55), (30, 4, 16)], [("move", 34)], [dict(fine, stops=8, extra=3), dict(bold, stops=4, extra=3)], hand=0)
mk("p13-two-2", 24, (218, 300), [(1, 60, 70), (40, 4, 14)], [("move", 45)], [dict(fine, stops=6, extra=5, lane=.9, w=.35), dict(bold, stops=3, extra=4, w=1.3, c=RED)], hand=.35)
mk("p13-strip-1", 25, (420, 150), [(3, 30, 45), (35, 4, 15)], [("move", 40)], [dict(fine, stops=9, extra=4, lane=1.5, w=.5)], hand=.25)
mk("p13-row-1", 26, (300, 218), [(24, 7, 20)], [("row", 60)], [dict(fine, stops=9, extra=2, lane=1.6, w=.6)], hand=.0, fuss=6)
