"""A body of marks for an area. Patches of 4 to 9 quick strokes laid side by side by a hand that turns, each patch in its own direction, thousands of them,
several inks through each other. Everything is steered by fields: how much of an ink (0..1), how long, which way, how the edge behaves."""
from r17_limb_shapes import *
from scipy.ndimage import gaussian_filter
class Noise:
    "Smooth even noise over the sheet, 0..1."
    def __init__(s, soft, seed, size=640, h=2.): 
        n=int(size/h)+80; a=gaussian_filter(np.random.default_rng(seed).normal(size=(n,n)),soft/h); r=np.empty(a.size); r[np.argsort(a,axis=None)]=np.linspace(0,1,a.size); s.a=r.reshape(n,n); s.h=h
    def __call__(s,q): return map_coordinates(s.a,[q[:,1]/s.h+20,q[:,0]/s.h+20],order=1,mode="nearest")
def patches(sd, cover, amount, way, length, w, c, seed, turn=.35, gap=1.9, edge=None, fan=.05, count=(4,9), size=9.):
    """cover: how many times the area would be hatched over where amount is 1. amount(q) 0..1; way(q) direction; length(q) mm.
    edge(q): how many mm a stroke may leave the area there (0 = cut). Patches are spread evenly (a low-discrepancy sequence), so that ink doesn't pile up by accident."""
    r=np.random.default_rng(seed); ys,xs=np.nonzero(sd.a>-1); lo=A([xs.min(),ys.min()])*sd.h-sd.pad; hi=A([xs.max(),ys.max()])*sd.h-sd.pad
    n=int(cover*np.prod(hi-lo)/(size*np.mean(count)*w*gap)); q=lo+(hi-lo)*((r.random(2)+np.arange(n)[:,None]*A([.7548776662,.5698402910]))%1); q=q[sd(q)>-1]; n=len(q)
    q=q[r.random(n)<amount(q)]; n=len(q)
    if not n: return []
    th=way(q)+r.normal(0,turn,n); L_=length(q)*r.uniform(.6,1.3,n); m=r.integers(count[0],count[1]+1,n); i=np.repeat(np.arange(n),m); j=np.concatenate([np.arange(a)-(a-1)/2 for a in m])
    N=len(i); u=np.c_[np.cos(th),np.sin(th)][i]; v=np.c_[-u[:,1],u[:,0]]; g=w*gap*r.uniform(.8,1.25,n)[i]
    a=th[i]+fan*j+r.normal(0,.035,N); u=np.c_[np.cos(a),np.sin(a)]; mid=q[i]+v*(j*g+r.normal(0,.14*w,N))[:,None]+u*(r.normal(0,.09,N)*L_[i])[:,None]
    l=L_[i]*(1-.28*(2*j/m[i])**2)*r.uniform(.8,1.12,N); b=(r.normal(0,.05,n)[i]+r.normal(0,.015,N))*l; t=np.linspace(-.5,.5,7)
    P=mid[:,None]+u[:,None]*(t*l[:,None])[...,None]+np.c_[-u[:,1],u[:,0]][:,None]*((1-4*t*t)*b[:,None])[...,None]
    f=P.reshape(-1,2); d=sd(f); e=np.zeros(len(f)) if edge is None else edge(f); e=np.where(e>0,e*np.repeat(r.random(N)**1.6,7),0); ok=(d>w/2-e).reshape(N,7); out=[]
    full=ok.all(1); out+=[dict(p=p,w=w,c=c) for p in P[full]]
    # strokes that meet the edge are cut on a fine scale
    part=np.flatnonzero(ok.any(1)&~full)
    if len(part):
        tt=np.linspace(0,6,49); k0=np.minimum(tt.astype(int),5); fr=(tt-k0)[None,:,None]; Q=P[part][:,k0]*(1-fr)+P[part][:,k0+1]*fr; f=Q.reshape(-1,2); e=0 if edge is None else np.repeat(r.random(len(part))**1.6,49)*edge(f); good=(sd(f)>w/2-e).reshape(len(part),49)
        for p,g_ in zip(Q,good):
            for x,y in runs(g_,4): out.append(dict(p=p[[x,(x+y-1)//2,y-1]] if y-x>4 else p[[x,y-1]],w=w,c=c))
    return out
def away(sd):
    "Unit direction along the contour lines of the distance field."
    gy,gx=np.gradient(gaussian_filter(sd.a,8)); 
    def f(q): i=[(q[:,1]+sd.pad)/sd.h,(q[:,0]+sd.pad)/sd.h]; return np.arctan2(map_coordinates(gx,i,order=1,mode="nearest"),-map_coordinates(gy,i,order=1,mode="nearest"))
    return f
def place(P, k, turn, at):
    U=unary_union(P); c=U.centroid; return [translate(rotate(scale(g,k,k,origin=c),turn,origin=c),at[0]-c.x,at[1]-c.y) for g in P]
def curls(sd, cover, amount, way, radius, w, c, seed, run=70., edge=None, step=.55):
    "Scribble: a small loop that never closes, wandering along way(q). radius(q) mm; run: mm of ground one scribble covers; cover: ink per area."
    r=np.random.default_rng(seed); ys,xs=np.nonzero(sd.a>0); lo=A([xs.min(),ys.min()])*sd.h-sd.pad; hi=A([xs.max(),ys.max()])*sd.h-sd.pad; box=np.prod(hi-lo)
    turns=run/1.5; n=max(3,int(cover*box/(w*turns*2*np.pi*2.))); q=lo+(hi-lo)*((r.random(2)+np.arange(n)[:,None]*A([.7548776662,.5698402910]))%1); q=q[sd(q)>0]; n=len(q); out=[]
    if not n: return out
    m=int(turns*13); ph=r.uniform(0,6.28,n); sg=r.choice([-1,1],n); C=q.copy(); P=np.zeros((m,n,2)); am=np.zeros((m,n)); hd=way(q)+r.choice([0,np.pi],n); wob=gaussian_filter1d(r.normal(size=(m,n)),30,axis=0)*8; rw=1+.35*gaussian_filter1d(r.normal(size=(m,n)),9,axis=0)*4
    for t in range(m):                                                            # all scribbles step together
        if t%6==0: a=way(C)+wob[t]*.6; hd=np.where(np.cos(a-hd)<0,a+np.pi,a); R_=radius(C); am[t:t+6]=amount(C)
        C=C+np.c_[np.cos(hd),np.sin(hd)]*(1.5/13); f=ph+sg*t*2*np.pi/13; P[t]=C+np.c_[np.cos(f),np.sin(f)*.8]*(R_*rw[t])[:,None]
    f=P.reshape(-1,2); e=np.zeros(len(f)) if edge is None else edge(f); ok=((sd(f)>w/2-e)&(np.repeat(r.random((m//26+1,n)),26,axis=0)[:m].reshape(-1)<am.reshape(-1))).reshape(m,n)
    for k in range(n):
        for a,b in runs(ok[:,k],7): out.append(line(P[a:b,k],w,c,.03))
    return out
def scrape(sd, ang, cover, amount, w, c, seed, length=70., grain=(22.,1.1), dry=.5, edge=None, bow=None):
    "Dry strokes in one direction: each breaks up where the paper's tooth is low. grain: how long and how wide the tooth is; dry 0..1; bow(q) adds to the angle."
    r=np.random.default_rng(seed); ys,xs=np.nonzero(sd.a>0); lo=A([xs.min(),ys.min()])*sd.h-sd.pad; hi=A([xs.max(),ys.max()])*sd.h-sd.pad; n=int(cover*np.prod(hi-lo)/(length*w)); q=lo+(hi-lo)*((r.random(2)+np.arange(n)[:,None]*A([.7548776662,.5698402910]))%1)
    q=q[sd(q)>-2]; n=len(q); a=ang+r.normal(0,.025,n)+(0 if bow is None else bow(q)); u=np.c_[np.cos(a),np.sin(a)]; l=length*r.uniform(.35,1.3,n); t=np.linspace(-.5,.5,int(length*1.3/.45)); b=r.normal(0,.006,n)*l
    P=q[:,None]+u[:,None]*(t*l[:,None])[...,None]+np.c_[-u[:,1],u[:,0]][:,None]*((1-4*t*t)*b[:,None])[...,None]; f=P.reshape(-1,2)
    ca,sa=np.cos(ang),np.sin(ang); g=np.c_[f@A([ca,sa])/grain[0],f@A([-sa,ca])/grain[1]]; N_=Noise(2.4,seed+5,size=700,h=1.); tooth=map_coordinates(N_.a,[(g[:,1]*3)%760,(g[:,0]*3)%760],order=1); e=0 if edge is None else edge(f)
    ok=((sd(f)>w/2-e)&(tooth>dry*(1.25-amount(f)))&(amount(f)>.02)).reshape(P.shape[:2]); out=[]
    for k in range(n):
        for x,y in runs(ok[k],3): out.append(dict(p=P[k][[x,(x+y)//2,y-1]],w=w,c=c))
    return out
class Page:
    "The whole sheet as an area (or any box), for surfaces without an outline."
    def __init__(s,W,H,m=9.,h=.5,pad=60): s.h,s.pad=h,pad; X,Y=np.meshgrid(np.arange(-pad,W+pad,h),np.arange(-pad,H+pad,h)); s.a=np.minimum(np.minimum(X-m,W-m-X),np.minimum(Y-m,H-m-Y))
    __call__=SD.__call__
def hairs(sd, cover, amount, way, length, w, c, seed, step=1.2, wander=.05, tuft=1):
    "Long strokes that follow way(q). length(q) mm, at most 90. tuft: how many lie together, each letting go at its own place."
    r=np.random.default_rng(seed); ys,xs=np.nonzero(sd.a>0); lo=A([xs.min(),ys.min()])*sd.h-sd.pad; hi=A([xs.max(),ys.max()])*sd.h-sd.pad; box=np.prod(hi-lo)
    n=int(cover*box/(w*30*tuft)); q=lo+(hi-lo)*((r.random(2)+np.arange(n)[:,None]*A([.7548776662,.5698402910]))%1); q=q[(sd(q)>-1)&(q>4).all(1)&(q<590).all(1)]; n=len(q); q=q[r.random(n)<amount(q)*np.clip(30/length(q),.2,3)]; n=len(q)
    if not n: return []
    th=way(q); q=np.repeat(q,tuft,0)+np.c_[-np.sin(th),np.cos(th)].repeat(tuft,0)*(np.tile(np.arange(tuft)-(tuft-1)/2,n)*w*1.5+r.normal(0,.3*w,n*tuft))[:,None]; N=len(q)
    L_=np.minimum(90,length(q)*r.uniform(.45,1.35,N)); m=int(L_.max()/step/2)+2; hd0=way(q); dr=np.repeat(r.normal(0,wander*2,n),tuft)+r.normal(0,wander,N); arms=[]
    for sgn in (1,-1):
        C=q.copy(); hd=hd0+(0 if sgn>0 else np.pi); tr=[C.copy()]
        for t in range(m): a=way(C)+dr; a=np.where(np.cos(a-hd)<0,a+np.pi,a); hd=a; C=C+step*np.c_[np.cos(a),np.sin(a)]; tr.append(C.copy())
        arms.append(A(tr))
    out=[]; half=np.maximum(2,(L_/2/step).astype(int)); P=np.concatenate([arms[1][:0:-1],arms[0]]); ok=(sd(P.reshape(-1,2))>w/2).reshape(P.shape[:2]); idx=np.arange(-m,m+1)
    for k in range(N):
        for a,b in runs(ok[:,k]&(np.abs(idx)<=half[k]),3): out.append(line(P[a:b,k],w,c,.03))
    return out
class Slip:
    """Two parts of a surface have slid along an undrawn line by `far` mm. back(q): where the stuff at q came from; strain(q): 0..1 how much it was drawn out; dir(q): along what.
    wide(u): half-width of the slip at 0..1 along the line; reach: how far the movement is felt."""
    def __init__(s, p, far, wide, reach=150.): s.p=res(p,1.); s.k=cKDTree(s.p); t=np.gradient(gaussian_filter1d(s.p,6,axis=0,mode="nearest"),axis=0); s.t=t/np.hypot(*t.T)[:,None]; s.u=np.linspace(0,1,len(s.p)); s.far,s.wide,s.reach=far,wide,reach
    def at(s,q): d,i=s.k.query(q); t=s.t[i]; v=q-s.p[i]; sg=np.sign(t[:,0]*v[:,1]-t[:,1]*v[:,0]); end=np.minimum(1,np.minimum(s.u[i],1-s.u[i])*6); return d,t,sg,s.wide(s.u[i]),end
    def back(s,q): d,t,sg,w,e=s.at(q); return q-t*(s.far*sg*np.tanh(d/w)*np.exp(-d/s.reach)*e)[:,None]
    def strain(s,q): d,t,sg,w,e=s.at(q); return e/np.cosh(np.minimum(d/w,20))**2
    def dir(s,q): t=s.at(q)[1]; return np.arctan2(t[:,1],t[:,0])
class Table:
    "A field worked out once on a grid (1.5 mm) and read off afterwards. angle=True: a direction without a head."
    def __init__(s,f,W,H,angle=False,h=1.5,pad=70):
        s.h,s.pad,s.angle=h,pad,angle; X,Y=np.meshgrid(np.arange(-pad,W+pad,h),np.arange(-pad,H+pad,h)); v=f(np.c_[X.ravel(),Y.ravel()]); s.a=[(np.cos(2*v)).reshape(X.shape),np.sin(2*v).reshape(X.shape)] if angle else [np.asarray(v,float).reshape(X.shape)]
    def __call__(s,q): i=[(q[:,1]+s.pad)/s.h,(q[:,0]+s.pad)/s.h]; r=[map_coordinates(a,i,order=1,mode="nearest") for a in s.a]; return np.arctan2(r[1],r[0])/2 if s.angle else r[0]
