"""q11: four hands on one sheet, each after the other, each with what the others left."""
from r4_large_q09 import *
def reflect(p,a,ang): d=np.array([np.cos(ang),np.sin(ang)]); v=p-a; return a+2*np.outer(v@d,d)-v
def hermite(a,t,b,u,k=.9):
    L=np.linalg.norm(b-a); s=np.linspace(0,1,int(L)+2)[:,None]; k=k*L; return (2*s**3-3*s**2+1)*a+(s**3-2*s**2+s)*k*t+(-2*s**3+3*s**2)*b-(s**3-s**2)*k*u
if __name__=="__main__":
    W,H=1400,900; import r4_large_q03b as Q; Q.W,Q.H=W,H; r=np.random.default_rng(8)
    PLC=[((1290,0),np.pi/2-.10,210,.05),((0,110),-.07,190,.06),((1180,0),np.pi/2+.13,160,-.07),((0,215),.10,230,-.05),((1090,0),np.pi/2-.02,240,.06),((0,300),-.05,90,.0),((985,0),np.pi/2+.08,180,0)]
    P=Pleated(); P.L=[(box(0,0,W,H),np.eye(3))]; [P.pleat(*a) for a in PLC]; b=P.bounds(); print("packet",[round(x) for x in b])
    A=P.draw(solid(int(sys.argv[1]),"thicket",np.array([b[2]-215,(b[1]+b[3])/2]),1.2,1.45)); E=cut_ends(A,P)
    seat=np.array([1120.,640.]); arm=430.; near=[e for e in E if np.linalg.norm(e[0]-seat)<arm]; far=[e for e in E if np.linalg.norm(e[0]-seat)>=arm]
    M=[];pol=[]; ms=mend(near,330)
    for m in ms:
        p,g,n=lens(m,8000); M+=clip([{"p":p,"w":.42}],unary_union(pol).buffer(1.),out=True) if pol else [{"p":p,"w":.42}]; pol.append(g)
    U=unary_union(pol); A=clip(A,U.buffer(.6),out=True); print("loose",len(E),"in reach",len(near),"mends",len(ms),"thread",round(ln(M)/1000))
    fa,fg=np.array([815.,0.]),np.pi/2+.21                                       # the fold
    F=wetfield(r,W,H,2.,12); B=[{**s,"p":reflect(s["p"],fa,fg)} for s in left(M,F,-.05,np.zeros(2))]; side=box(0,0,W,H)
    B=clip(B,side); B=clip(B,U.buffer(1.),out=True); print("blot",round(ln(B)/1000))
    # the second mender: from every loose end to the blot edge it points at best
    bl=unary_union([LineString(s["p"][::2]).buffer(.6,quad_segs=1) for s in B if len(s["p"])>5]).buffer(1.2).buffer(-1.); gs=[g for g in getattr(bl,"geoms",[bl]) if g.area>60]; print("blots",len(gs)); T=[]
    pt=np.vstack([rs(np.array(g.exterior.coords),9) for g in gs]); own=np.concatenate([[i]*len(rs(np.array(g.exterior.coords),9)) for i,g in enumerate(gs)]); c0=np.array([g.centroid.coords[0] for g in gs]); used=np.zeros(len(gs),int)
    rest=far+[e for e in near if not any(np.linalg.norm(m[0]-e[0])<.5 or np.linalg.norm(m[-1]-e[0])<.5 for m in ms)]
    for a,t,_ in sorted(rest,key=lambda e:e[0][0]):
        d=pt-a; L=np.linalg.norm(d,axis=1)+1e-9; c=L*(1.6-(d@t)/L)+used[own]*160; c[(d@t)/L<.25]=1e9; j=int(c.argmin())
        if c[j]>1e8: continue
        used[own[j]]+=1; u=c0[own[j]]-pt[j]; u=u/(np.linalg.norm(u)+1e-9); T.append({"p":hermite(a,t,pt[j],u),"w":.4})
    T=clip(T,U.buffer(1.).union(bl),out=True); print("ties",len(T),round(max(ln([t]) for t in T)))
    save(sys.argv[2],clip(A+M+B+T,side),(W,H),params=dict(pleats=str(PLC),seat=seat.tolist(),arm=arm,fold=[fa.tolist(),fg]))
