"""q06: pleat, draw, open, mend the cut lines, pleat elsewhere, draw round what is there, open."""
from r4_large_lib import *
from r4_large_q03b import Pleated, PL
import solids_gen as G
from shapely.strtree import STRtree
W,H=1000,700; name=sys.argv[1] if len(sys.argv)>1 else ""
def solid(sd,make,c,near=1.,k=1.,ang=0,ply=0):
    o,sz=G.generate(sd,make=make,rough=0,near=near,ply=ply); print(G.generate.last["make"],G.generate.last["pushes"],round(ln(o)/1000,1)); return [{"p":(s["p"]-np.array(sz)/2)*k@rot(ang).T+c,"w":.4} for s in o]
def cut_ends(o,P):
    """ends that lie on the edge of a facet inside the paper: a line was cut there by the pleat"""
    fac=[affine(g,A) for g,A in P.L]; E=[]
    for i,s in enumerate(o):
        p=s["p"]
        for e,(a,b) in enumerate(((p[0],p[min(4,len(p)-1)]),(p[-1],p[-min(5,len(p))]))):
            if not(3<a[0]<W-3 and 3<a[1]<H-3): continue
            q=Point(a)
            for j,g in enumerate(fac):
                if g.exterior.distance(q)<.4: t=(a-b)/(np.linalg.norm(a-b)+1e-9); E.append((a,t,j)); break
    return E
def affine(g,A):
    from shapely.affinity import affine_transform
    return affine_transform(g,[A[0,0],A[0,1],A[1,0],A[1,1],A[0,2],A[1,2]])
def mend(E,reach=700):
    a=np.array([e[0] for e in E]); t=np.array([e[1] for e in E]); f=np.array([e[2] for e in E]); n=len(E); C=[]
    for i in range(n):
        for j in range(i):
            if f[i]==f[j]: continue
            d=a[j]-a[i]; L=np.linalg.norm(d)
            if 20<L<reach:
                u=d/L; c=L*(1.0+1.2*(1-u@t[i])+1.2*(1+u@t[j]))
                if u@t[i]>.1 and u@t[j]<-.1: C.append((c,i,j,L))
    used=set(); out=[]
    for c,i,j,L in sorted(C):
        if i in used or j in used: continue
        used|={i,j}; s=np.linspace(0,1,int(L)+2)[:,None]; k=L*.9
        out.append((2*s**3-3*s**2+1)*a[i]+(s**3-2*s**2+s)*k*t[i]+(-2*s**3+3*s**2)*a[j]-(s**3-s**2)*k*t[j])
    return out
def around(new,old):
    """new lines stop at the first line that is there and go on after the next one"""
    T=STRtree([LineString(s["p"]) for s in old]); gs=T.geometries; out=[]
    for s in new:
        L=LineString(s["p"]); d=[]
        for i in T.query(L):
            x=L.intersection(gs[i]); 
            for q in getattr(x,"geoms",[x]):
                if q.geom_type=="Point": d.append(L.project(q))
        d=np.r_[0,np.sort(d),L.length]
        for a,b in zip(d[0::2],d[1::2]):
            if b-a>2: q=shapely.ops.substring(L,a+(.7 if a>0 else 0),b-(.7 if b<L.length else 0)); out+= [{"p":x,"w":.4} for x in lines(q)]
    return out
if __name__=="__main__":
    P=Pleated(); [P.pleat(*a) for a in PL]; b=P.bounds(); A=P.draw(solid(8,"thicket",np.array([(b[0]+b[2])/2,(b[1]+b[3])/2]),1.,1.15))
    E=cut_ends(A,P); M=[{"p":m,"w":.4} for m in mend(E)]; print("cut ends",len(E),"mends",len(M))
    P2=Pleated(); [P2.pleat(*a) for a in [((0,240),-.16,210,.05),((520,0),np.pi/2+.2,170,.06),((0,330),.1,110,-.04),((760,0),np.pi/2-.1,140,0.)]]; b=P2.bounds(); print("second packet",[round(x) for x in b])
    inv=[]                                                         # what the third hand sees on its packet
    for g,B in P2.L: Bi=np.linalg.inv(B); inv+=clip([{**s,"p":s["p"]@Bi[:2,:2].T+Bi[:2,2]} for s in A+M],g)
    D=solid(int(sys.argv[2]),sys.argv[3],np.array([b[2]-190,(b[1]+b[3])/2+20]),1.,1.3,.3,3); D=P2.draw(around(D,inv))
    save(name,clip(A+M+D,box(0,0,W,H)),(W,H),params=dict(first=str(PL),mends=len(M)))
