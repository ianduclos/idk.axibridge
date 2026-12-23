"Six placements of a hide on small A2 frames, contours only: python r17_limb_place.py seed  k,turn,x,y[,tall] ..."
from r17_limb_hide import *
g=hide(int(sys.argv[1]))[0][0]; c0=A(g.centroid.coords[0]); S=[]
for i,a in enumerate(sys.argv[2:]):
    v=a.split(","); k,t,x,y=map(float,v[:4]); W,H=(420,594) if len(v)>4 else (594,420); m=.31; o=A([14+(i%3)*192,14+(i//3)*200]); cs,sn=np.cos(t),np.sin(t)
    p=shapely.Polygon((A(g.exterior.coords)-c0)@A([[cs,sn],[-sn,cs]])*k+[x,y]).buffer(0).intersection(shapely.box(9,9,W-9,H-9)); S.append(line(o+A([(0,0),(W,0),(W,H),(0,H),(0,0)])*m,.3,"#888580"))
    for q in shapely.get_parts(p):
        if q.geom_type=="Polygon": S+=solid(shapely.Polygon(A(q.exterior.coords)*m+o),1.,K,.3)
print(show("place"+sys.argv[1],S,T))
