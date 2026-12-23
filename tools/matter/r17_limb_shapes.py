"""Pieces that press on each other. A piece is a polygon whose sides are arcs: a few corners, one long fat arc, one bite. Pieces are laid down in order of
strength; every next one gives way to those before it and keeps a thin gap, so its edge is partly its own and partly what its neighbour did to it."""
from r17_limb_lib import *
def arcgon(V, B, n=60):
    "Corners V, and for each side how far it bulges (+ out, - in) as a share of its length."
    V=A(V,float); a=shapely.Polygon(V).exterior.is_ccw; out=[]
    for i in range(len(V)):
        p,q=V[i],V[(i+1)%len(V)]; b=B[i]
        if abs(b)<.01: out+=[p[None]]; continue
        d=q-p; L_=np.hypot(*d); m=A([d[1],-d[0]])/L_*(1 if a else -1); h=b*L_; R=(L_*L_/4+h*h)/(2*abs(h)); c=(p+q)/2+m*(h-np.sign(h)*R)
        t0=np.arctan2(*(p-c)[::-1]); t1=np.arctan2(*(q-c)[::-1]); mid=np.arctan2(*((p+q)/2+m*h-c)[::-1]); w=lambda x:(x+np.pi)%(2*np.pi)-np.pi
        s=w(mid-t0)+w(t1-mid); t=t0+s*np.arange(n)/n; out.append(c+R*np.c_[np.cos(t),np.sin(t)])
    return shapely.Polygon(np.vstack(out)).buffer(0)
def biggest(g): g=[x for x in shapely.get_parts(g) if x.geom_type=="Polygon"]; return max(g,key=lambda x:x.area) if g else shapely.Polygon()
def press(P, gap): 
    out=[]
    for i,g in enumerate(P):
        for k,h in enumerate(out): g=g.difference(h.buffer(gap[i] if np.ndim(gap) else gap,quad_segs=32))
        out.append(biggest(g.buffer(-.8).buffer(.8,quad_segs=12)))
    return out
def group(seed,gap=1.6):
    r=np.random.default_rng(seed); out=[]
    def piece(c,R,k,asp,turn):
        t=np.sort((np.arange(k)+r.uniform(-.28,.28,k))/k*2*np.pi); v=np.c_[np.cos(t)*asp,np.sin(t)/asp]*R*r.uniform(.75,1.15,k)[:,None]; cs,sn=np.cos(turn),np.sin(turn); v=v@A([[cs,sn],[-sn,cs]])+c
        b=r.choice([0,.04,.12,-.08,-.2],k,p=[.25,.2,.2,.2,.15]); b[r.integers(k)]=r.uniform(.28,.48); return arcgon(v,b)
    c=A([0.,0.]); a=r.uniform(0,6.28); out.append(piece(c,60,r.integers(3,5),r.uniform(1.,1.25),r.uniform(0,6)))
    out.append(piece(c+62*A([np.cos(a),np.sin(a)]),48,r.integers(3,5),r.uniform(1.1,1.6),r.uniform(0,6)))
    b=a+r.uniform(1.3,2.6)*r.choice([-1,1]); out.append(piece(c+58*A([np.cos(b),np.sin(b)]),52,3,r.uniform(1.5,2.2),b+r.uniform(-.5,.5)))
    d=(a+b)/2; out.append(piece(c+78*A([np.cos(d),np.sin(d)]),20,r.integers(3,5),1.2,r.uniform(0,6)))
    return press(out,[0,gap,gap,gap*.75])
if __name__=="__main__":
    s0=int(sys.argv[1]) if len(sys.argv)>1 else 0; S=[]
    for i in range(24):
        P=group(s0+i); U=unary_union(P); x0,y0,x1,y1=U.bounds; k=min(88/(x1-x0),92/(y1-y0)); cx,cy=14+(i%6)*96,12+(i//6)*100
        for g in P: S+=solid(scale(translate(g,-x0,-y0),k,k,origin=(0,0)).buffer(0) if False else translate(scale(translate(g,-x0,-y0),k,k,origin=(0,0)),cx,cy),1.,K,.4)
    print(show(f"shapes{s0}",S,T))
