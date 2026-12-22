"""q02: equal days. Each day has the same length of line, leans on an edge that is already dry, and ends when the line is used up."""
from r4_large_lib import *
from scipy.ndimage import distance_transform_edt as edt, gaussian_filter, binary_dilation, label
from skimage.measure import find_contours
W,H=1000,700; R=1.0            # one cell per mm
r=np.random.default_rng(11); DAY=11000.; gaps=np.exp(np.linspace(np.log(.95),np.log(34),17)); 
order=[9,3,14,0,11,6,16,2,8,13,1,5,12,4]
dry=np.zeros((H,W),bool); o=[]; days=[]
def edge_run(L,first):
    """a stretch of edge: of the paper at the top on day one, after that of what is dry"""
    if first: x=np.linspace(150,150+L,int(L)); return np.c_[x,np.zeros(len(x))]
    c=max(find_contours(np.pad(gaussian_filter(dry.astype(float),2),1),.5),key=len)[:,::-1]-1
    ok=(c[:,0]>4)&(c[:,0]<W-5)&(c[:,1]>4)&(c[:,1]<H-5); best=None
    for _ in range(300):
        i=r.integers(len(c)); q=np.roll(c,-i,axis=0); s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(q,axis=0),axis=1))]; n=np.searchsorted(s,L); q=q[:n]
        if n<10 or not np.roll(ok,-i)[:n].all(): continue
        chord=np.linalg.norm(q[-1]-q[0])/L; z=q[:,1].mean()/H*1.1+(1-chord)*-.5+r.random()*.9      # high on the wall first, corners preferred
        if best is None or z<best[0]: best=(z,q)
    return None if best is None else best[1]
yy,xx=np.mgrid[0:H,0:W]
for n,g in enumerate(gaps[order]):
    L=np.clip(np.sqrt(DAY*g)*r.uniform(.7,1.6),40,620); a=None
    while a is None and L>25: a=edge_run(L,n==0); L*=.8
    m=np.ones((H,W),bool); ix=np.clip(a.round().astype(int),0,[W-1,H-1]); m[ix[:,1],ix[:,0]]=False
    d,(jy,jx)=edt(m,return_indices=True); idx=np.full((H,W),-1); idx[ix[:,1],ix[:,0]]=np.arange(len(a)); u=idx[jy,jx]/(len(a)-1)     # how far along the edge this place belongs
    lean=r.normal(size=2)*.35; lo=.0+np.clip(lean[0],-.1,.5)*d/(3*len(a)); hi=1-np.clip(lean[1],-.1,.5)*d/(3*len(a))
    # past the two ends the row carries straight on for a little, never round the corner
    free=~dry&(u>lo)&(u<hi)&(d>.3); left=DAY; k=.5; mine=np.zeros_like(dry); D=gaussian_filter(d,1.2)
    flip=False
    while left>0 and k<4000:
        rows=[]
        for c in find_contours(D,k*g,mask=binary_dilation(free,iterations=2)): 
            c=c[:,::-1]
            if len(c)<4: continue
            inside=free[np.clip(c[:,1].round().astype(int),0,H-1),np.clip(c[:,0].round().astype(int),0,W-1)]
            j=np.flatnonzero(np.diff(np.r_[0,inside.astype(int),0]))
            rows+=[c[p:q] for p,q in zip(j[::2],j[1::2]) if q-p>3]
        if not rows: break
        for c in (rows[::-1] if flip else rows):
            c=rs(c[::-1] if flip else c,1.5); s=ln([c])
            if s>left: c=c[:max(2,int(left/1.5))]; s=left
            left-=s; o.append(c); 
            if left<=0: break
        flip=not flip; k+=1
    mine=free&(d<=(k-.2)*g); lb,q=label(mine); dry|=mine
    days.append((round(float(g),1),int(mine.sum()/100),round(DAY-left))); 
    if dry.mean()>.80: break
print(days,"covered",round(dry.mean(),2)); save(sys.argv[1],o,(W,H),params=dict(day=DAY,days=days))
