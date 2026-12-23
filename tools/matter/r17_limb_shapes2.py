"""Something thin and hard pressed into something fat. The fat part rounds into lips where it gives way and keeps its own corners elsewhere."""
from r17_limb_shapes import *
def corners(V, r): return unary_union([shapely.Point(*v).buffer(r) for v in V])
def lips(g, own, keep, R):
    "Melt the corners that pressing made (radius R), keep those the shape was born with."
    a=g.buffer(-R,quad_segs=24).buffer(R,quad_segs=24); return biggest(unary_union([a,g.intersection(own).intersection(keep)]).buffer(.3).buffer(-.3))
def fat(c,R,k,asp,turn,r):
    t=np.sort((np.arange(k)+r.uniform(-.3,.3,k))/k*2*np.pi); v=np.c_[np.cos(t)*asp,np.sin(t)/asp]*R*r.uniform(.8,1.15,k)[:,None]; cs,sn=np.cos(turn),np.sin(turn); v=v@A([[cs,sn],[-sn,cs]])+c
    b=r.choice([.10,.22,.36,-.10,.02],k,p=[.2,.3,.25,.15,.1]); b[r.integers(k)]=r.uniform(.34,.46); return arcgon(v,b),v
def bar(c,L_,w0,w1,turn,b):
    "A long thin piece, straight or slightly bent, one end broader."
    u=A([np.cos(turn),np.sin(turn)]); n=A([-u[1],u[0]]); return arcgon([c-u*L_/2-n*w0/2,c+u*L_/2-n*w1/2,c+u*L_/2+n*w1/2,c-u*L_/2+n*w0/2],[-b,.02,b,.02])
def squeeze(seed,gap=.7):
    r=np.random.default_rng(seed); turn=r.uniform(0,np.pi); u=A([np.cos(turn),np.sin(turn)]); n=A([-u[1],u[0]])
    B_=bar(u*r.uniform(-25,25),r.uniform(130,190),r.uniform(5,16),r.uniform(12,34),turn+(np.pi if r.random()<.5 else 0),r.choice([0,0,.06,.12])*r.choice([-1,1]))
    F1,V1=fat(n*r.uniform(18,40)+u*r.uniform(-25,15),r.uniform(48,62),r.integers(3,5),r.uniform(1,1.3),r.uniform(0,6),r)
    F2,V2=fat(-n*r.uniform(20,46)+u*r.uniform(-15,45),r.uniform(30,52),r.integers(3,5),r.uniform(1,1.5),r.uniform(0,6),r)
    G1=lips(biggest(F1.difference(B_.buffer(gap))),F1,corners(V1,13),r.uniform(8,15)); G2=F2.difference(B_.buffer(gap)).difference(G1.buffer(gap)); G2=lips(biggest(G2),F2,corners(V2,10),r.uniform(6,12))
    out=[B_,G1,G2]
    if r.random()<.6:
        p=A(G1.exterior.coords)[r.integers(len(G1.exterior.coords)-1)]; s,_=fat(p,r.uniform(9,15),3,1.3,r.uniform(0,6),r); s=biggest(s.difference(unary_union(out).buffer(gap))); out.append(s)
    return [g for g in out if g.area>20]
def board(name,fun,seeds,cols=6):
    S=[]; 
    for i,sd in enumerate(seeds):
        P=fun(sd); U=unary_union(P); x0,y0,x1,y1=U.bounds; k=min(88/(x1-x0),92/(y1-y0)); cx,cy=14+(i%cols)*96,12+(i//cols)*100
        for g in P:
            g=translate(scale(translate(g,-x0,-y0),k,k,origin=(0,0)),cx,cy)
            for q in shapely.get_parts(g): 
                if q.geom_type=="Polygon" and q.area>4: S+=solid(q,1.,K,.4)
    return show(name,S,T)
if __name__=="__main__": s0=int(sys.argv[1]); print(board(f"squeeze{s0}",squeeze,range(s0,s0+24)))
