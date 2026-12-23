from r17_swell_28 import *
SHAPE = [(-40, 168, -.1, 0), (140, 98, .4, 0), (156, 104, -.09, 0), (296, 80, 0, 0), (640, 10, 0, 0), (640, 112, -.13, 0), (552, 170, .5, 0), (532, 164, -.055, 0), (498, 399, -.09, 0), (424, 158, -.2, 0), (298, 94, -.34, 0), (262, 176, .44, 0), (138, 440, 0, 0), (-40, 460, 0, 0)]
#      far left low   belly        top left     towards neck   neck        blade root   blade right  shoulder     point
AT = [(40, 370), (190, 300), (60, 180), (240, 150), (297, 87), (390, 100), (560, 70), (480, 200), (500, 360)]
VAL = [(.9, .5, .7, .4, .5, .3, .75, .3, .7), (.12, .95, .45, 1.0, .75, .4, .08, .3, .7), (.05, .1, .7, .4, .75, .9, .3, 1.0, .1), (.02, .15, .3, .45, .9, .45, .04, .4, .1)]
if __name__ == "__main__":
    am = [[(x, y, v) for (x, y), v in zip(AT, q)] for q in VAL]
    neck("t8b", L.A2, SHAPE, (297, 87), PEN4, am, [(50, 360, 60), (190, 300, 38), (60, 180, 20), (560, 60, 40), (480, 200, 13), (500, 360, 8)], [(60, 130, 3), (148, 100, 1.2), (230, 90, 1.5), (297, 87, 1), (420, 56, 1.2), (560, 30, 22), (590, 140, 3), (540, 167, 1), (515, 280, 1.2), (470, 280, 2), (360, 130, 1.2), (262, 170, 1.2), (225, 330, 5), (160, 408, 34)], [(40, 380, .5), (200, 300, -.4), (297, 87, 0), (500, 60, .15), (500, 300, 0)], seed=6, boxes=[(268, 64), (512, 140), (110, 250)],
         save=sys.argv[1] if len(sys.argv) > 1 else None, why="A large mass of touches forced through a neck a centimetre wide. The touches run towards it, become crumbs, and come out as another mixture of the same four pens: a flat blade that leaves the paper and throws out one long point.")
