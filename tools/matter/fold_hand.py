"""The hand: works on the packet, sees only what is showing, and does something
sensible about it. Lines live on the sheet and grow when ink meets their end."""
import numpy as np
from ink import save
from fold import *
BL="#205EA6"; RD="#AF3029"; IK="#100F0F"
def go(name,strokes,size,**k):
    S=[dict(s,p=thin(np.asarray(s['p']))) for s in strokes if len(s['p'])>1]
    print(name,len(S),"lines"); return save("fold",name,S,size=size,**k)

def packet(rng,n,W,H,minside=70,**k):
    pk=Packet(W,H); t=0
    while len(pk.folds)<n and t<60:
        t+=1; q=pk.copy()
        if rfold(q,rng,**k) and len(q.F)<260:
            a,b=q.box()
            if min(b-a)>minside: pk=q
    return pk

class Sheet:
    def __init__(s,W,H): s.W,s.H=W,H; s.L=[]; s.log=[]
    def add(s,p,w,c=IK,tol=.6,tag=None):
        """join p to a line whose end it meets with matching weight, else start a line"""
        for flip in (0,1):
            q=p[::-1] if flip else p
            for l in s.L:
                if l['w']!=w or l['c']!=c: continue
                for e in (0,1):
                    P=l['p'] if e else l['p'][::-1]
                    if np.hypot(*(P[-1]-q[0]))<tol:
                        l['p']=np.vstack([P,q]); return l
        l=dict(p=p,w=w,c=c,tag=tag); s.L.append(l); return l
    def draw(s,pk,g,w,c=IK,back=None,tag=None):
        n=0
        for p,f,_,_ in pk.ink(g):
            if len(p)<5: continue
            if f: s.add(p,w,c,tag=tag); n+=1
            elif f is False and back: s.add(p,back[0],back[1],tag='back')
        return n
    def ends(s,pk):
        """visible ends: (point, outward direction, true end?, line)"""
        E=[]
        for l in s.L:
            if l.get('tag')=='back': continue
            for q,a,b in pk.see(l['p']):
                k=min(8,len(q)-1)
                E.append((q[0],unit(q[0]-q[k]),a,l)); E.append((q[-1],unit(q[-1]-q[-1-k]),b,l))
        return E
def unit(v): return v/(np.hypot(*v)+1e-9)
def hermite(p,u,q,v,k=1.1,n=120):
    d=np.hypot(*(q-p))*k; t=np.linspace(0,1,n)[:,None]
    return (2*t**3-3*t**2+1)*p+(t**3-2*t**2+t)*u*d+(-2*t**3+3*t**2)*q+(t**3-t**2)*(-v)*d*1.0
def sweep(pk,rng,k=4,over=.1):
    a,b=pk.box(); s=b-a
    return spline(a-s*over+s*(1+2*over)*rng.random((k,2)))
def repair(sh,pk,rng,n=2,mind=12,maxd=1e9,shape=hermite,true=1.0):
    """join the pairs of showing ends that agree best"""
    E=sh.ends(pk); done=0; used=set(); C=[]
    for i in range(len(E)):
        for j in range(i+1,len(E)):
            p,u,a,l=E[i]; q,v,b,m=E[j]
            if not(a or b): continue
            r=q-p; D=np.hypot(*r)
            if D<mind or D>maxd: continue
            r=r/D; agree=(u@r)+(v@-r)          # 2 = facing each other
            C.append((agree+.5*true*(a+b)+rng.normal(0,.15)+(.3 if l is not m else 0)-D/400,i,j))
    for sc,i,j in sorted(C,reverse=True):
        if done>=n or sc<.6: break
        if i in used or j in used: continue
        used|={i,j}; p,u,a,l=E[i]; q,v,b,m=E[j]
        if not a: p,u,a,l,q,v,b,m=q,v,b,m,p,u,a,l
        sh.draw(pk,shape(p,u,q,v),l['w'],l['c']); done+=1
    return done
def edges(pk,step=1.):
    """showing flap edges, as runs in packet coords"""
    out=[]
    for i,f in enumerate(pk.F):
        c=f.Q.mean(0)
        for a,b in zip(f.Q,np.roll(f.Q,-1,0)):
            X=dens(np.array([a,b]),step)
            nn=np.array([-(b-a)[1],(b-a)[0]]); nn=unit(nn); nn*=np.sign((c-a)@nn)
            ok=(pk.top(X+nn*.3)==i)&(pk.top(X-nn*.3)!=i)
            e=np.flatnonzero(np.diff(np.r_[0,ok.astype(int),0]))
            for s0,s1 in zip(e[::2],e[1::2]):
                if s1-s0>8: out.append((X[s0],X[s1-1],nn))
    return out
def pleat(pk,p,ang,d,skew=0):
    """fold everything past the line over, then most of it back again: hides a strip of width ~2d"""
    n=np.array([np.cos(ang),np.sin(ang)]); p=np.asarray(p,float); q=pk.copy()
    if not q.fold(p,ang): return False
    r=q.copy()
    # everything newly laid on the static side, folded back out along a line d inside it
    if not r.fold(p-n*d,ang+np.pi+skew,only=q.nstay): return False
    if len(r.F)>300: return False
    pk.F,pk.folds=r.F,r.folds; return True
def crumple(rng,W,H,n,dlo=3,dhi=14,skew=.0,angs=None):
    pk=Packet(W,H); t=0;m=0
    while m<n and t<n*5:
        t+=1; a,b=pk.box(); ang=rng.uniform(0,2*np.pi) if angs is None else rng.choice(angs)+rng.normal(0,.04)
        m+=pleat(pk,a+(b-a)*rng.uniform(.12,.88,2),ang,rng.uniform(dlo,dhi),rng.normal(0,skew) if skew else 0)
    return pk
def normals(p):
    t=np.gradient(p,axis=0); t/=np.hypot(*t.T)[:,None]+1e-9; return np.stack([-t[:,1],t[:,0]],1)
def rake(g,off): 
    n=normals(g); return [g+n*o for o in off]
def nolift(pk,g,w=.8,wj=.2,c=IK,cj=IK,back=False):
    """the pen never leaves the paper: between two layers it draws the straight way on the open sheet"""
    out=[];last=None
    for p,f,_,_ in pk.ink(g):
        if len(p)<4: continue
        if f is None or (f is False and not back): continue
        if last is not None: out.append(dict(p=np.array([last,p[0]]),w=wj,c=cj,j=1))
        out.append(dict(p=p,w=w if f else wj,c=c)); last=p[-1]
    return out
def shown(pk,step=10):
    a,b=pk.box(); X=np.stack(np.meshgrid(np.arange(a[0],b[0],step),np.arange(a[1],b[1],step)),-1).reshape(-1,2)
    t=pk.top(X); up=np.array([f.up for f in pk.F]+[False]); return up[t].sum()*step*step/(pk.W*pk.H)
def mixed(rng,W,H,npl=4,nf=1,dlo=8,dhi=30,want=.4,skew=.0,tries=25,has=None):
    """a few wide pleats and a flap or two, keeping much of the front showing"""
    best=None
    for _ in range(tries):
        pk=Packet(W,H); ops=['p']*npl+['f']*nf; rng.shuffle(ops)
        for o in ops:
            a,b=pk.box()
            if o=='p': pleat(pk,a+(b-a)*rng.uniform(.15,.85,2),rng.uniform(0,2*np.pi),rng.uniform(dlo,dhi),rng.normal(0,skew) if skew else 0)
            else:
                e=rng.uniform(0,2*np.pi); n=np.array([np.cos(e),np.sin(e)]); Q=np.concatenate([f.Q for f in pk.F])@n
                q=pk.copy()
                if q.fold(n*(Q.max()-rng.uniform(.12,.45)*np.ptp(Q)),e): pk=q
        if has is not None and not any(f.up and f.has(f.fwd(has[None]))[0] and pk.top(f.fwd(has[None]))[0]==i and np.abs(f.d-0).size and ((f.fwd(has[None])@f.n.T-f.d)>1).all() for i,f in enumerate(pk.F) if ((has@(f.n@f.A).T-(f.d-f.n@f.t))>-1e-6).all()): continue
        s=shown(pk)
        if best is None or s>best[0]: best=(s,pk)
        if s>=want: break
    return best[1] if best else None
def at(pk,x):
    for i,f in enumerate(pk.F):
        y=f.fwd(x[None])
        if f.up and f.has(y,1e-6)[0] and pk.top(y)[0]==i: return y[0]
def stay(pk,g,back=False):
    """clip a gesture (starting on the packet) where it first leaves the packet"""
    X=dens(g,.5); t=pk.top(X); k=np.flatnonzero(t<0)
    return X[:k[0]] if len(k) else X
def one(pk,g,minseg=.8,brk=1e9):
    """never lifting, one weight: list of long sheet polylines (split only where a jump exceeds brk)"""
    out=[]
    for p,f,_,_ in pk.ink(g):
        if not f or np.hypot(*(p[0]-p[-1]))<minseg and len(p)<30: continue
        if out and np.hypot(*(out[-1][-1]-p[0]))<brk: out[-1]=np.vstack([out[-1],p])
        else: out.append(p)
    return out
def more(pk,rng,dlo=5,dhi=22,flap=0,keep=None,want=.0):
    """fold the packet once more (in place on a copy)"""
    for _ in range(30):
        q=pk.copy(); a,b=q.box()
        if rng.random()<flap:
            e=rng.uniform(0,2*np.pi); n=np.array([np.cos(e),np.sin(e)]); Q=np.concatenate([f.Q for f in q.F])@n
            ok=q.fold(n*(Q.max()-rng.uniform(.1,.35)*np.ptp(Q)),e)
        else: ok=pleat(q,a+(b-a)*rng.uniform(.1,.9,2),rng.uniform(0,2*np.pi),rng.uniform(dlo,dhi))
        if ok and len(q.F)<700 and shown(q)>want: return q
    return pk
def one(pk,g,minseg=.8,brk=1e9,off=3.,front=True):
    """never lifting on the packet; lifts only when the hand runs off it for more than `off` mm.
    On a flap whose back is up the ink is lost and the pen reappears by the straight way."""
    out=[];new=True;G=len(dens(g,.12))
    for p,f,u0,u1 in pk.ink(g):
        if f is None:
            if np.hypot(*np.diff(p,axis=0).T).sum()>off: new=True
            continue
        if f!=front or len(p)<3 or (np.hypot(*(p[0]-p[-1]))<minseg and len(p)<30): continue
        if out and not new and np.hypot(*(out[-1][-1]-p[0]))<brk: out[-1]=np.vstack([out[-1],p])
        else: out.append(p)
        new=False
    return [p for p in out if np.hypot(*np.diff(p,axis=0).T).sum()>2]
def fold_on(pk,rng,anchor,dlo=5,dhi=22,flap=0,near=.1,angs=None,want=.2,cap=500):
    """one more pleat (or flap); the paper under `anchor` keeps still"""
    c=np.asarray(anchor,float)
    for _ in range(40):
        q=pk.copy(); a,b=q.box(); p=a+(b-a)*rng.uniform(near,1-near,2)
        an=rng.uniform(0,2*np.pi) if angs is None else float(rng.choice(angs))+rng.normal(0,.05)
        n=np.array([np.cos(an),np.sin(an)]); 
        if n@(c-p)>0: an+=np.pi; n=-n
        d=rng.uniform(dlo,dhi)
        if n@(p-c)<2*d*.6: continue
        if rng.random()<flap: ok=q.fold(p,an)
        else: ok=pleat(q,p,an,d)
        if ok and len(q.F)<cap and shown(q)>want: return q
    return pk
def refold(rng,W,H,n,anchor,**k):
    pk=Packet(W,H)
    for i in range(n): pk=fold_on(pk,rng,anchor,**k)
    return pk
def retrace(sh_line,pk,off=1.2,smooth=0,maxgap=200):
    """what the hand draws when it goes over a line it can only partly see: showing
    pieces in order, the gaps bridged by the straight or smooth way in the packet"""
    V=[(q,k) for k,q in enumerate(x[0] for x in pk.see(sh_line))]
    if not V: return None
    X=dens(sh_line,.4)
    # order pieces by where they sit along the line, keep their direction
    T=[]
    for i,f in enumerate(pk.F):
        if not f.up: continue
        Y=f.fwd(X); m=((X@(f.n@f.A).T-(f.d-f.n@f.t))>=-1e-6).all(1); j=np.where(m)[0]
        if not len(j): continue
        v=np.zeros(len(X),bool); v[j]=pk.top(Y[j])==i
        e=np.flatnonzero(np.diff(np.r_[0,v.astype(int),0]))
        for a,b in zip(e[::2],e[1::2]):
            if b-a>5: T.append((a,Y[a:b]))
    if not T: return None
    T.sort(key=lambda z:z[0]); g=np.vstack([t[1] for t in T]); g=dens(g,1.)
    if smooth:
        from scipy.ndimage import gaussian_filter1d
        g=gaussian_filter1d(g,smooth,axis=0,mode='nearest')
    if len(g)<4: return None
    return rake(g,[off])[0]
