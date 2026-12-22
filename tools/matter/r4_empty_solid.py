from r4_empty_q07b import *
def solidify(strokes,r=3.):
    u=unary_union([LineString(s).buffer(r) for s in strokes if len(s)>1]); g=[u] if u.geom_type=="Polygon" else list(u.geoms); return [Polygon(q.exterior).buffer(-r+.3) for q in g]
