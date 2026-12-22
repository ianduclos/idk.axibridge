"""q07: one yarn, woven, partly unpicked, rewoven, partly unpicked again, woven a third time. It is never steamed: bends it once lay in are kept in part."""
from r4_kimono_lib import *
DS=.35
def rows_of(poly,pitch,up=False,first=0):
    L=[l for _,l in scan(poly,pitch)]; L=L[::-1] if up else L; return [l[np.argsort(l[:,0])] if (j+first)%2==0 else l[np.argsort(-l[:,0])] for j,l in enumerate(L)]
def lay(R,yarn,s0,keep,ten=5.,room=7.):
    """lay yarn (list of kept curvature per DS) along rows; returns the points and the new bends it now lies in"""
    pts=[];bend=[];k=s0
    for j,l in enumerate(R):
        n=max(3,int(abs(l[1,0]-l[0,0])/DS)); sg=np.sign(l[1,0]-l[0,0]); y=0.;th=0.;x=l[0,0]
        while (l[1,0]-x)*sg>0:
            kr=yarn[k]*keep if k<len(yarn) else 0.
            th+=DS*(kr-th/ten-y/room**2*2.0); th=np.clip(th,-1.9,1.9); x+=sg*np.cos(th)*DS; y+=np.sin(th)*DS; pts.append((x,l[0,1]+y)); bend.append(0.); k+=1
        if j+1<len(R):                                       # the turn at the selvedge
            m=R[j+1][0]; a=np.array(pts[-1]); D=np.hypot(*(m-a)); q=max(4,int(D*1.5/DS)); t=np.linspace(0,1,q+1)[1:]; o=np.array([sg*D*.5,0]); B=((1-t)**3)[:,None]*a+(3*(1-t)**2*t)[:,None]*(a+o)+(3*(1-t)*t**2)[:,None]*(m+o)+(t**3)[:,None]*m
            pts+=[tuple(b) for b in B]; bend+=[sg*np.sign(m[1]-a[1])*np.pi/(q*DS)]*q; k+=q
    return np.array(pts),np.array(bend)
def travel(a,b,sag=.25):
    t=np.linspace(0,1,120)[1:]; o=np.array([0,abs(b[0]-a[0])*sag]); return (1-t)[:,None]**2*a+(2*t*(1-t))[:,None]*((a+b)/2+o)+t[:,None]**2*b
if __name__=="__main__":
    r=np.random.default_rng(12); W,H=940,680; p=3.
    A=blob(r,(215,230),150,5,.3); B=blob(r,(690,215),120,4,.35,sq=.9).union(box(640,150,860,215)); Cc=blob(r,(545,480),175,5,.3,sq=.62)
    P1,b1=lay(rows_of(A,p),np.zeros(10),0,.0)
    c1=int(len(P1)*.40); y1=np.r_[b1]; 
    P2,b2=lay(rows_of(B,p),y1,c1,.62); used=c1+len(P2); print(len(y1),used)
    y2=np.zeros(max(len(y1),used)); y2[:len(y1)]=y1*.62; y2[c1:used]+=b2       # what B adds to what A left
    c2=c1+int(len(P2)*.45); P3,b3=lay(rows_of(Cc,p),y2,c2,.62); print(c2+len(P3),len(y2))
    S=[np.vstack([P1[:c1],travel(P1[c1-1],P2[0]),P2[:c2-c1],travel(P2[c2-c1-1],P3[0],.4),P3])]
    save("q07-one-yarn-third-use",S,(W,H),seed=12,px=3200,params=dict(keep=.62,pitch=p))
