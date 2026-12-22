"""Several lines share a sheet. Between generations the sheet is refolded, and the
hand goes over each line beside what still shows of it. Where a line slips under a
flap the hand carries on along whatever showing line continues it best, its own or not."""
import sys
from fold_hand import *
from scipy.ndimage import gaussian_filter1d

def showing(line,pk,step=.8):
    X=dens(line,step); T=[]
    for i,f in enumerate(pk.F):
        if not f.up: continue
        j=np.where(((X@(f.n@f.A).T-(f.d-f.n@f.t))>=-1e-6).all(1))[0]
        if not len(j): continue
        Y=f.fwd(X); v=np.zeros(len(X),bool); v[j]=pk.top(Y[j])==i
        e=np.flatnonzero(np.diff(np.r_[0,v.astype(int),0]))
        T+=[(a,Y[a:b]) for a,b in zip(e[::2],e[1::2]) if b-a>4]
    return [t[1] for t in sorted(T,key=lambda z:z[0])]

def follow(j,shows,R=45,loyal=12,cap=1600,maxsw=99,turn=-2.):
    """trace lineage j through the packet. returns path, number of times it changed line"""
    own=shows[j]
    if not own: return None,0
    P=[own[0]]; used={(j,0)}; cur=(j,0); L=len(own[0])*.8; sw=0; dirn=1
    while L<cap:
        e=P[-1][-1]; u=unit(e-P[-1][max(-8,-len(P[-1]))]); best=None
        for l,ps in enumerate(shows):
            for k,q in enumerate(ps):
                if (l,k) in used: continue
                nxt=(l==cur[0] and k==cur[1]+dirn)
                D=np.hypot(*(q-e).T); m=int(D.argmin())
                for s in (1,-1):
                    r=q[m:] if s>0 else q[:m+1][::-1]
                    if len(r)<10: continue
                    t=unit(r[min(8,len(r)-1)]-r[0]); gap=D[m]
                    go_=unit(r[0]-e)@u if gap>1.5 else 1
                    if not nxt and (t@u<turn or go_<turn): continue
                    if l!=cur[0] and l!=j and sw>=maxsw: continue
                    c=gap+22*(1-t@u)+8*(1-go_)+(0 if l==j else loyal)-(18 if nxt and s==dirn else 0)
                    if gap<R*(3 if nxt else 1) and (best is None or c<best[0]): best=(c,l,k,r,s)
        if best is None or best[0]>R*1.6: break
        _,l,k,r,s=best; sw+=l!=cur[0]; cur=(l,k); dirn=s; used.add((l,k)); P.append(r); L+=len(r)*.8
    return np.vstack(P),sw

def remember(rng,W,H,lines,gens,nf=(1,3),off=1.5,smooth=1.5,ws=None,anchor=None,R=45,loyal=12,mistakes=True,cap=1600,maxsw=99,turn=-2.,grow=None,**k):
    """lines: list of dict(p, w=first weight, ws=weights by generation, off=)"""
    S=[]; cur=[]
    for l in lines:
        S.append(dict(p=l['p'],w=l.get('w',.35),c=l.get('c',IK),lin=len(cur),gen=0)); cur.append(l['p'])
    sw=0; len0=[np.hypot(*np.diff(p,axis=0).T).sum() for p in cur]
    for i in range(1,gens+1):
        c=anchor if anchor is not None else rng.uniform(.25,.75,2)*[W,H]
        pk=refold(rng,W,H,int(rng.integers(nf[0],nf[1]+1)),c,**k)
        sh=[showing(c_,pk) for c_ in cur]; new=list(cur)
        for j,l in enumerate(lines):
            if i>l.get('gens',gens): continue
            h,n=follow(j,sh if mistakes else [s if q==j else [] for q,s in enumerate(sh)],R,loyal,cap if grow is None else grow*len0[j],maxsw,turn)
            if h is None: continue
            g=dens(h,1.)
            if len(g)<8: continue
            g=gaussian_filter1d(g,l.get('smooth',smooth),axis=0,mode='nearest') if l.get('smooth',smooth) else g
            L=one(pk,g+np.array(l['shift']) if 'shift' in l else rake(g,[l.get('off',off)])[0])
            if not L: continue
            sw+=n; w=l.get('ws',(.35,)); S+=[dict(p=p,w=w[i%len(w)],c=l.get('c',IK),lin=j,gen=i) for p in L]
            new[j]=max(L,key=lambda p:np.hypot(*np.diff(p,axis=0).T).sum())
        cur=new
    return S,sw
