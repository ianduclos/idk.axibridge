"""q02b: equal days on a finer wall; the tightest days are there now. The wall is left when the season is over, not when it is full."""
from r4_large_lib import *
from scipy.ndimage import distance_transform_edt as edt, gaussian_filter, binary_dilation
from skimage.measure import find_contours
W,H=1000,700; Q=2; hh,ww=H*Q,W*Q
seed,DAY,N,name=int(sys.argv[1]),float(sys.argv[2]),int(sys.argv[3]),sys.argv[4]
r=np.random.default_rng(seed); gaps=np.exp(np.linspace(np.log(.9),np.log(40),N)); r.shuffle(gaps); gaps[0]=max(gaps[0],3)
dry=np.zeros((hh,ww),bool); o=[]; days=[]; centres=[]
def edge_run(L,first):
    if first: x=np.linspace(620,620+min(L,300),int(2*min(L,300))); return np.c_[x,np.zeros(len(x))]
    cs=[c[:,::-1]/Q for c in find_contours(np.pad(gaussian_filter(dry.astype(float),2),1),.5) if len(c)>80]; best=None
    for _ in range(400):
        c=cs[r.integers(len(cs))]; i=r.integers(len(c)); q=np.roll(c,-i,axis=0); s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(q,axis=0),axis=1))]; n=np.searchsorted(s,L); q=q[:n]
        if n<20 or ((q[:,0]<2)|(q[:,0]>W-3)|(q[:,1]<2)|(q[:,1]>H-3)).any(): continue
        t=q[-1]-q[0]; z=q[:,1].mean()/H*.8+r.random()
        if best is None or z<best[0]: best=(z,q)
    return None if best is None else best[1]
for n,g in enumerate(gaps):
    L=np.clip(np.sqrt(DAY*g)*r.uniform(.8,1.8),30,520); 
    for attempt in range(12):
        a=edge_run(L,n==0)
        if a is None: L*=.75; continue
        ix=np.clip((a*Q).round().astype(int),0,[ww-1,hh-1]); m=np.ones((hh,ww),bool); m[ix[:,1],ix[:,0]]=False
        d,(jy,jx)=edt(m,return_indices=True); d=gaussian_filter(d/Q,1.5); idx=np.zeros((hh,ww)); idx[ix[:,1],ix[:,0]]=np.linspace(0,1,len(a)); u=idx[jy,jx]
        s0,s1=np.clip(r.normal(0,.3,2),-.05,.5); free=~dry&(u>.004+s0*d/(2*L))&(u<.996-s1*d/(2*L))
        if (free&(d<np.sqrt(DAY*g)*.5)).sum()/Q/Q<.35*DAY*g*.5: L*=.85; continue
        break
    fr=binary_dilation(free,iterations=2); left=DAY; k=.6; flip=False
    while left>0 and k<900:
        rows=[]
        for c in find_contours(d,k*g):
            c=c[:,::-1]; i=c.round().astype(int); ins=free[np.clip(i[:,1],0,hh-1),np.clip(i[:,0],0,ww-1)]; j=np.flatnonzero(np.diff(np.r_[0,ins.astype(int),0])); rows+=[c[p:q]/Q for p,q in zip(j[::2],j[1::2]) if q-p>6]
        if not rows: break
        for c in rows:
            c=rs(c[::-1] if flip else c,1.); s=ln([c])
            if s>left: c=c[:max(2,int(left/1.))]; s=left
            left-=s; o.append(c)
            if left<=0: break
        flip=not flip; k+=1
    mine=free&(d<=(k-.3)*g); dry|=mine; days.append((round(float(g),1),int(mine.sum()/Q/Q/100),round(DAY-left)))
print(days,"covered",round(dry.mean(),2)); save(name,o,(W,H),params=dict(seed=seed,day=DAY,days=days),seed=seed)
