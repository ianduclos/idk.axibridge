"""q02: blanks are bodies that grow; threads are only what they push aside. Bodies are never drawn. The paper edge is no wall."""
import sys,time; from r4_empty_lib import *; from ink import save,draw
@njit
def relax(x,typ,own,idx,cnt,n,cell,H,Wd,ox,oy,dtt,dtm,push):
    # typ 0 thread 1 membrane ; own = body id
    M=8; grid=np.full((H,Wd,M),-1); fill=np.zeros((H,Wd),np.int64)
    gx=np.empty(n,np.int64); gy=np.empty(n,np.int64)
    for i in range(n):
        a=int((x[i,0]-ox)/cell); b=int((x[i,1]-oy)/cell); a=min(max(a,0),Wd-1); b=min(max(b,0),H-1); gx[i]=a; gy[i]=b
        if fill[b,a]<M: grid[b,a,fill[b,a]]=i; fill[b,a]+=1
    d=np.zeros((n,2)); c=np.zeros(n)
    for i in range(n):
        for b in range(max(0,gy[i]-1),min(H,gy[i]+2)):
            for a in range(max(0,gx[i]-1),min(Wd,gx[i]+2)):
                for s in range(fill[b,a]):
                    j=grid[b,a,s]
                    if j<=i: continue
                    if own[i]==own[j] and (typ[i]==1 or abs(i-j)<3): continue
                    m=dtt if typ[i]==0 and typ[j]==0 else dtm
                    ux=x[i,0]-x[j,0]; uy=x[i,1]-x[j,1]; q=ux*ux+uy*uy
                    if q>=m*m or q<1e-12: continue
                    q=np.sqrt(q); k=.5*(m-q)/q
                    d[i,0]+=k*ux; d[i,1]+=k*uy; d[j,0]-=k*ux; d[j,1]-=k*uy; c[i]+=1; c[j]+=1
    for i in range(n):
        if c[i]>0: x[i]+=d[i]/max(1.,c[i]*.6)
@njit
def chain(x,st,en,l,bend,it):
    for _ in range(it):
        for k in range(len(st)):
            for i in range(st[k],en[k]-1):
                u=x[i+1]-x[i]; q=np.sqrt(u[0]**2+u[1]**2)+1e-9; w=.5*(q-l)/q*u; x[i]+=w; x[i+1]-=w
            for i in range(st[k]+2,en[k]-2):
                w=(4*(x[i-1]+x[i+1])-x[i-2]-x[i+2])/6-x[i]; x[i]+=bend*w
def smooth_noise(rng,n,s): return ndi.gaussian_filter1d(rng.normal(size=n+8*int(s)),s)[4*int(s):][:n]*np.sqrt(2*np.sqrt(np.pi)*s)
def run(size,seeds,threads,steps=500,l=1.1,dtt=1.3,dtm=1.2,tension=.25,bend=.12,seed=0,log=None,cell=1.5,m=80.):
    """seeds: list (x,y,final radius,birth fraction)"""
    X=[];typ=[];own=[];st=[];en=[];n=0
    for t in threads: X.append(t);typ+= [0]*len(t);own+=[len(st)]*len(t);st.append(n);n+=len(t);en.append(n)
    B=[]
    for q,(a,b,r,birth) in enumerate(seeds):
        k=max(30,int(2*np.pi*r/1.0)); t=np.linspace(0,2*np.pi,k,endpoint=False); X.append(np.c_[a+.6*np.cos(t),b+.6*np.sin(t)]); typ+=[1]*k; own+=[10**6+q]*k; B.append((n,n+k,r,birth)); n+=k
    x=np.concatenate(X).astype(float); typ=np.array(typ);own=np.array(own);st=np.array(st);en=np.array(en); H=int((size[1]+2*m)/cell)+1;Wd=int((size[0]+2*m)/cell)+1
    for s in range(steps):
        f=(s+1)/steps
        for a,b,r,birth in B:
            p=x[a:b]; g=np.clip((f-birth)/max(1e-6,.92-birth),0,1); R=.6+(r-.6)*g; ta=np.pi*R*R
            nx=np.roll(p,-1,0)-np.roll(p,1,0); ar=.5*np.sum(p[:,0]*np.roll(p[:,1],-1)-p[:,1]*np.roll(p[:,0],-1)); per=np.hypot(*(np.roll(p,-1,0)-p).T).sum()
            nn=np.c_[nx[:,1],-nx[:,0]]; nn/=np.hypot(*nn.T)[:,None]+1e-9
            p+=nn*np.clip((ta-ar)/per,-.4,.4)*1.; p+=tension*((np.roll(p,1,0)+np.roll(p,-1,0))/2-p); x[a:b]=p
        for _ in range(4): relax(x,typ,own,typ,typ,n,cell,H,Wd,-m,-m,dtt,dtm,1.); chain(x,st,en,l,bend,2)
    return [x[a:b].copy() for a,b in zip(st,en)],[x[a:b].copy() for a,b,_,_ in B]
def loose(rng,size,n,lo=15,hi=260,l=1.1,wob=.035):
    o=[]
    for _ in range(n):
        L_=lo*(hi/lo)**rng.random(); k=int(L_/l); th=rng.random()*6.283+np.cumsum(wob*smooth_noise(rng,k,12)); p=np.cumsum(np.c_[np.cos(th),np.sin(th)]*l,0); p+=np.array([rng.random()*size[0],rng.random()*size[1]])-p.mean(0); o.append(p)
    return o
if __name__=="__main__":
    t=time.time(); size=(420,297); rng=np.random.default_rng(11); T=loose(rng,size,58)
    S=[(250,120,88,0),(95,190,52,.1),(70,60,34,.2),(330,255,40,.15),(170,262,17,.4),(400,60,30,.3),(150,95,11,.5)]
    out,mem=run(size,S,T); print(time.time()-t)
    save("r4-empty","q02-pushed-aside",out,size=size,seed=11,params=dict(blanks=S,threads=58))
    draw(T,size).save(W/"q02-before.jpg"); np.save(W/"q02-mem.npy",np.array(mem,dtype=object),allow_pickle=True)
