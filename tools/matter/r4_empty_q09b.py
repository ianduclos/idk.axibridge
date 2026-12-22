from r4_empty_q09 import *; from r4_empty_q02b import held
def solidify(strokes,r=3.):
    u=unary_union([LineString(s).buffer(r) for s in strokes if len(s)>1]); g=[u] if u.geom_type=="Polygon" else list(u.geoms); return [Polygon(q.exterior).buffer(-r+.3) for q in g]
rng=np.random.default_rng(3)
A=cloth(5,(150,110),3.3,(330,300),.25); B=cloth(12,(150,110),2.3,(760,430),-.4); C_=cloth(21,(150,110),.8,(840,110),.9)
P,ro=chambers(A+B+C_,size)
sil=solidify(A); body=max([g for g in sil if 180<g.centroid.x<420],key=lambda g:g.area); print("unseen body",[round(v) for v in body.bounds])
A2=[s for s in A if not LineString(s).intersects(body.buffer(1))]
# lines that stop at the unseen body
x=np.linspace(-30,1030,1300); y=60.; stop=[]
while y<720:
    yy=y-.10*(x-250)+16*np.sin(x/170); 
    for q in lines(LineString(np.c_[x,yy]).difference(body).intersection(box(0,0,*size))):
        a=body.distance(LineString(q[:2]))<1; b=body.distance(LineString(q[-2:]))<1
        if b and not a: n=int(len(q)*0+rng.uniform(25,150)); stop.append(q[-n:])
        elif a and b: stop.append(q)
        elif a and 300<y<470: n=int(rng.uniform(20,110)); stop.append(q[:n])
    y+=float(np.clip(1.7*np.exp(1.5*np.sin(y/75.)+.25*rng.normal()),1.2,17))
gone=unary_union([l for l in [LineString(s).buffer(2) for s in A2]] or [Polygon()]); stop=[q for s in stop for q in lines(LineString(s).difference(gone)) if len(q)>4]
wing=unary_union([P[i].buffer(1.3) for i in(15,58,59,60,46,43,61,48,57)]).buffer(-1); wing=max(wing.geoms,key=lambda g:g.area) if wing.geom_type!="Polygon" else wing; wing=Polygon(wing.exterior)
loose_=unary_union([P[i].buffer(1.3) for i in(63,38,37,34)]).buffer(-1); loose_=Polygon((max(loose_.geoms,key=lambda g:g.area) if loose_.geom_type!="Polygon" else loose_).exterior)
hatch=unary_union([P[i].buffer(1.3) for i in(32,41,50,51,64)]+[P[i].buffer(1.3) for i in(54,66,55,42,53,65)]).buffer(-4)
rim=lambda f:max(lines(LineString(f.exterior.coords).simplify(.4).intersection(box(f.bounds[0],f.bounds[1],f.bounds[2],f.centroid.y))),key=lambda q:LineString(q).length)
F=echo(wing,LineString(rim(wing)),1.05)+echo(loose_,LineString(rim(loose_)),2.4)
B2=cutaway(B,[wing,loose_]); B2=[q for s in B2 for q in lines(LineString(s).difference(hatch)) if LineString(q).length>5]
B2=[q for s in B2 for q in lines(LineString(s).difference(box(880,440,1000,700))) if LineString(q).length>5]
B2,g=shorten(B2,size,share=.5)
out=A2+stop+F+B2+C_; print(len(out),sum(LineString(s).length for s in out)/1000,"m"); print([tuple(map(float,h)) for h in held(out,size)])
save("r4-empty","q09-every-owner",out,size=size,seed=3,px=3200,params=dict(rooms="cloths 5,12,21",owners="unseen, open, fill, sealed, paper"))
