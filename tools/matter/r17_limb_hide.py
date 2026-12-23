"""A hide pegged out by somebody impatient. Its contour comes from what each side went through:
   taut  pulled between two pegs: a shallow concave arc      cut   a blade: dead straight
   slack nobody pulled: it bulges, tight as a full bag       dry   shrivelled: short facets, notches, no two alike
Every peg is a place: the hide runs out into a spur there, or is torn, or was folded under. A few pegs sit together on a patch as big as a nail."""
from r17_limb_body import *
def arc(p,q,b,step=.5):
    d=q-p; L_=np.hypot(*d)
    if abs(b)<1e-3 or L_<1: return p+(q-p)*np.linspace(0,1,max(2,int(L_/step)))[:,None]
    m=A([-d[1],d[0]])/L_; h=b*L_; R=(L_*L_/4+h*h)/(2*abs(h)); c=(p+q)/2+m*(h-np.sign(h)*R); t0=np.arctan2(*(p-c)[::-1]); w=lambda x:(x+np.pi)%(2*np.pi)-np.pi; mid=np.arctan2(*((p+q)/2+m*h-c)[::-1]); s=w(mid-t0)*2; t=t0+s*np.linspace(0,1,max(3,int(R*abs(s)/step))); return c+R*np.c_[np.cos(t),np.sin(t)]
def dry(p,q,r,amp=.10):
    "Facets of very unequal length, a notch here and there; calm for a while, then not."
    L_=np.hypot(*(q-p)); d=(q-p)/L_; m=A([-d[1],d[0]]); s=[0.]; 
    while s[-1]<L_: s.append(s[-1]+r.choice([1.5,3.,6.,L_*.16],p=[.4,.3,.2,.1])*r.uniform(.7,1.4))
    s=A(s[:-1]+[L_]); env=np.interp(s/L_,[0,.15,.45,.6,1],[0,r.uniform(.2,1),1,r.uniform(.1,.5),0]); y=np.cumsum(r.normal(0,1,len(s))); y=(y-np.interp(s,[0,L_],[y[0],y[-1]])); y=y/(np.abs(y).max()+1e-9)*amp*L_*env+r.normal(0,.9,len(s))*env*(1+2*(r.random(len(s))<.15)); y[0]=y[-1]=0
    return p+d*s[:,None]+m*y[:,None]
def hide(seed):
    r=np.random.default_rng(seed); n=r.integers(5,8); t=np.sort(r.uniform(0,2*np.pi,n)); t=t+np.linspace(0,1,n)*.0
    rad=r.choice([40,62,95,120],n,p=[.25,.3,.3,.15])*r.uniform(.8,1.2,n); V=np.c_[np.cos(t)*rad*1.25,np.sin(t)*rad]
    # one corner becomes a small crowd of pegs
    k=r.integers(n); c=V[k]; u=c/np.hypot(*c); a=np.arctan2(u[1],u[0]); m=r.integers(3,5); crowd=c+np.c_[np.cos(a+np.linspace(-1.9,1.9,m)),np.sin(a+np.linspace(-1.9,1.9,m))]*r.uniform(5,14,m)[:,None]
    V=np.vstack([V[:k],crowd,V[k+1:]]); small=np.r_[np.zeros(k,bool),np.ones(m,bool),np.zeros(n-1-k,bool)]; N=len(V); kinds=[]; L_=np.hypot(*(np.roll(V,-1,0)-V).T); big=np.argsort(-L_)
    for i in range(N): kinds.append("taut" if not (small[i] and small[(i+1)%N]) else r.choice(["taut","dry","cut"]))
    kinds[big[0]]=r.choice(["slack","taut"]); kinds[big[1]]="cut" if kinds[big[0]]=="slack" else "slack"; kinds[big[2]]="dry"
    out=[]; pegs=[]; segs=[]
    for i in range(N):
        p,q=V[i],V[(i+1)%N]; K_=kinds[i]
        out.append({"taut":lambda:arc(p,q,r.uniform(.07,.24)),"slack":lambda:arc(p,q,-r.uniform(.20,.38)),"cut":lambda:arc(p,q,0),"dry":lambda:dry(p,q,r)}[K_]()[:-1]); segs.append((K_,out[-1]))
        # the peg at q: what the hide does there
        a_=q-V[i]; b_=V[(i+2)%N]-q; o=q/np.hypot(*q); e=r.random(); w=r.uniform(1.5,4); f=r.uniform(6,20) if small[(i+1)%N] else r.uniform(10,34); side=A([-o[1],o[0]]); bend=r.uniform(-.5,.5)
        if e<.55: tip=q+o*f+side*f*bend; out.append(np.vstack([q-side*w*0+0*o,arc(q-side*w,tip-side*.6,.10)[1:],arc(tip+side*.6,q+side*w,.10)[:-1]]) if False else np.vstack([arc(q,tip,.10*np.sign(bend or 1))[1:],arc(tip,q+(b_/np.hypot(*b_))*w,-.06*np.sign(bend or 1))[:-1]]))
        elif e<.72: out.append(q+A([-o*2+side*3,-o*7,-o*3-side*2.5])*r.uniform(.7,1.6))
        pegs.append(q)
    g=shapely.Polygon(np.vstack(out)).buffer(0); return [biggest(g)] if g.geom_type!="Polygon" else [g], A(pegs), segs
if __name__=="__main__":
    from r17_limb_shapes2 import board
    s0=int(sys.argv[1]); print(board(f"hide{s0}",lambda s: hide(s)[0],range(s0,s0+24)))
