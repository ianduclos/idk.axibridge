"""Round 17, the lead's own tries. python r17_lead_a.py name"""
from r17_lib import *
K, R, Y, B = "#100F0F", "#D14D41", "#D0A215", "#205EA6"
def leave():
    "Black rows. A hand crosses them that is never drawn: on its two sides the rows lie half a step apart and are of two weights, so it is only a place where everything changes its mind. Where it closes on itself they swap back."
    p = silk(hand("matisse", 8, 3., (30, -34, 440, 470))[0], 9); u, v = p[0] - p[40], p[-1] - p[-40]; big = lambda d: d / np.hypot(*d) * 1500
    p = np.vstack([[p[0] + big(u)], p, [p[-1] + big(v)]]); p = res(p, .4); far = shapely.Point(297, 210).buffer(1200, quad_segs=64)
    f = [g for g in shapely.get_parts(shapely.polygonize([unary_union([shapely.LineString(p), far.exterior])]))]
    # two colours for the map: neighbours across the hand always differ
    odd, seen = [], {0: 0}; todo = [0]; f.sort(key=lambda g: -g.area)
    while todo:
        i = todo.pop()
        for j, g in enumerate(f):
            if j not in seen and f[i].intersection(g).length > .5: seen[j] = 1 - seen[i]; todo.append(j)
    odd = unary_union([g for j, g in enumerate(f) if seen.get(j)]); box = (11, 11, 572, 398); q = p[(np.abs(p - [297, 210]) < [420, 330]).all(1)]; th = body(q, swell(q, .25, 7., "bend", soft=18, ends=0))
    return outside(outside(rows(box, 1.7, .5, K), odd), th) + outside(inside(rows(box, 1.7, 1., K, 0., .85), odd), th)
def trade():
    "Two hands, two pens on the same rows. The gap of one is filled by the other, so each contour belongs to both and neither is in front."
    p = silk(hand("dance_thrusting", 3, 2., (-60, 10, 560, 470))[0], 12); q = silk(hand("marden", 3, 2., (190, -50, 460, 470))[0], 12); a = body(p, swell(p, .4, 34, "bend", soft=40, ends=120)); b = body(q, swell(q, .4, 26, "run", soft=50, ends=140)); box = (11, 11, 572, 398); S = rows(box, 1.25, .7, K)
    return outside(S, unary_union([a, b])) + inside([dict(s, c=R) for s in S], a.difference(b)) + inside([dict(s, c=Y) for s in rows(box, 1.25, .7, K, 0., .0)], b.difference(a)) + inside(rows(box, 1.25, .3, K, 0., .62), a.intersection(b))
def either():
    "Black rows. One hand is cut out of them and swells where it turns; another lies in red in the gaps between the rows. Where they cross, red is in front of the white and behind the black."
    p = silk(hand("dance_thrusting", 14, 4., (70, 40, 450, 340))[0], 7); q = silk(hand("matisse", 8, 3., (200, 40, 300, 340))[0], 6); box = (24, 24, 546, 372)
    return outside(rows(box, 1.15, .7, K), body(p, swell(p, .35, 11, "bend"))) + inside(rows(box, 1.15, .7, R, 0., .575), body(q, swell(q, .3, 7, "run", ends=80)))
if __name__ == "__main__":
    if not sys.argv[1:]:
        for n, f in (x for x in (("a01-in-front-of-the-white-behind-the-black", either), ("a02-where-black-and-grey-change-places", leave)) if not (L.OUT / "r17-lead/all" / (x[0] + ".jpg")).exists()): L.save(n, f(), " ".join(f.__doc__.split()), "r17-lead")
    for n in sys.argv[1:]: print(show(n, globals()[n](), "r17-lead", boxes=[(190, 110, 110, 75), (330, 220, 110, 75)]))
