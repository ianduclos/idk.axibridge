"""q08: how few stopping lines hold an edge? One unseen body. One family of long lines stops at it; the spacing opens from
1.1 mm at the top to about 70 mm at the bottom. One stretch of the body is drawn instead. One side is the paper's edge."""
from r4_empty_q07b import *
size=(700,500); S=cloth(3,(165,120),2.35,(300,215)); P,ro=chambers(S,(700,480))
B=unary_union([p.buffer(1.5) for p in P if 200<p.representative_point().x<470 or p.contains(Polygon([(180,190),(182,190),(182,192)]))]); B=[g for g in ([B] if B.geom_type=="Polygon" else B.geoms)]
if __name__=="__main__":
    # silhouette of the cloth: everything not reachable from the sheet's corners through doors
    big=[p for p in P if p.area<.13*700*480 and 90<p.representative_point().x<480]; B=unary_union([p.buffer(1.6) for p in big]).buffer(-1.6); B=B if B.geom_type=="Polygon" else max(B.geoms,key=lambda g:g.area); B=Polygon(B.exterior)
    x0,y0,x1,y1=B.bounds; print(B.bounds,B.area/350000)
    from shapely import affinity as af
    B=af.rotate(B,90,origin=(0,0)); x0,y0,x1,y1=B.bounds; s=430/(y1-y0); B=af.scale(B,s,s,origin=(0,0)); x0,y0,x1,y1=B.bounds; B=af.translate(B,700+70-x1,38-y0); print(B.bounds)
    rng=np.random.default_rng(12); y=-15.; g=1.1; Ls=[]; x=np.linspace(-40,760,900); i=0
    base=lambda x:26*np.sin(x/210+.6)+.12*x
    while y<520:
        yy=y+base(x)*(1+.0012*y); L_=LineString(np.c_[x,yy]); page=box(0,0,*size)
        for q in lines(L_.difference(B).intersection(page)):
            l=LineString(q)
            near0=B.distance(LineString(q[:2]))<.6; near1=B.distance(LineString(q[-2:]))<.6
            if not(near0 or near1): continue          # a line that never meets the body is left out
            keep=rng.uniform(.25,1.)*l.length if not(near0 and near1) else l.length
            if near1 and not near0: q=q[::-1]
            n=max(3,int(len(q)*keep/l.length)); Ls.append(q[:n])
        y+=g; g*=1.043; i+=1
    e=np.array(B.exterior.coords); print(i,len(Ls),"last gap",round(g))
    c=[q for q in lines(LineString(e).intersection(box(340,330,520,499)))]; c=max(c,key=lambda q:LineString(q).length)
    save("r4-empty","q08-how-few-hold",Ls+[c],size=size,seed=12,px=3200,params=dict(spacing="1.1 mm growing 4.3% per line"))
