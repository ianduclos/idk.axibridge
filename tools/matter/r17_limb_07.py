from r17_limb_lib import *
W,H=420,594
h=silk(hand("dance_levitation",2,2.2,(16,14,388,566))[0],2.4); l=shapely.LineString(h); g=l.buffer(.35,quad_segs=8)
def webs(R): return g.buffer(R,quad_segs=48).buffer(-R-.02,quad_segs=48)
core=webs(17).buffer(-1.1).buffer(1.1,quad_segs=24)                       # the bare line falls away, the pools stay
pools=sorted((q for q in shapely.get_parts(core) if q.area>8),key=lambda q:-q.area)
for i,q in enumerate(pools): print(i,round(q.area),np.round(q.centroid.coords[0]))
WET=[int(x) for x in sys.argv[1].split(",")] if len(sys.argv)>1 and sys.argv[1][0].isdigit() else [0,1,2]
black=unary_union([pools[i] for i in WET])
S=[line(h,.7,K)]+solid(black,1.,K,np.radians(58))
rest=unary_union([q for i,q in enumerate(pools) if i not in WET+[3,7]]); far=black.buffer(7)
# the dry corners: where the pool stood at each hour, closer and closer to the corner
for R in 17/1.24**np.arange(0,11):
    b=webs(R).boundary.difference(l.buffer(.42)).intersection(rest.buffer(2.5)).difference(far)
    for q in shapely.get_parts(shapely.line_merge(b) if b.geom_type=="MultiLineString" else b):
        if q.length>3: S.append(line(shapely.get_coordinates(q),.3,K))
# and where the black is still giving way: the edge it had before, and before that
soft=unary_union([shapely.Point(x,y).buffer(r) for x,y,r in ((340,222,34),(268,352,56),(240,170,42))])
for R in (18.6,20.6,23.,26.,30.,35.5):
    b=webs(R).boundary.difference(l.buffer(.42)).intersection(soft).difference(black.buffer(.7))
    for q in shapely.get_parts(shapely.line_merge(b) if b.geom_type=="MultiLineString" else b):
        if q.length>9: S.append(line(shapely.get_coordinates(q),.3,K))
if __name__=="__main__": print(show("07c",S,T,size=(W,H),boxes=[(170,60,120,90),(230,310,120,90)]))
if "save" in sys.argv: L.save("a05-where-the-line-keeps-its-weight",S,"One thin hand. Black has pooled where it turns back on itself; in the other corners the pool has dried and left its edges.",T,size=(W,H))
