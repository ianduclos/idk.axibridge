"""q04: darning. The damage is not drawn. Every row runs on until it has crossed enough sound cloth, both sides; worn cloth counts for little."""
from r4_kimono_lib import *
from scipy.ndimage import gaussian_filter
r=np.random.default_rng(14); W,H,h=900,620,1.
yy,xx=np.mgrid[0:H,0:W]; f=gaussian_filter(r.normal(size=(H,W)),(26,60)); f/=f.std(); sound=np.clip(1.05-.42*np.clip(f-.2,0,3)*1.1,.06,1.)
hole=np.zeros((H,W),bool)
for c,n,sp in (((270,210),9,60),((610,400),13,75),((760,130),2,20)):
    for i in range(n):
        p=np.array(c)+r.normal(size=2)*sp*[1.4,.7]; hole|=((xx-p[0])/(R:=r.gamma(2.5,5)+3))**2+((yy-p[1])/(R*r.uniform(.6,1.3)))**2<1
sound[hole]=0
def rows(sound,hole,pitch,need,vert=False):
    if vert: sound,hole=sound.T,hole.T
    out=[]
    for j,y in enumerate(np.arange(pitch,sound.shape[0]-1,pitch)):
        s,b=sound[int(y)],hole[int(y)]; cum=np.cumsum(s); e=np.flatnonzero(np.diff(np.r_[0,b.astype(int),0])); I=[]
        nd=need*(1+.22*(j%2))                             # rows staggered, as the manuals ask, so the strain is not all on one thread
        for a,z in zip(e[::2],e[1::2]):
            x0=np.searchsorted(cum,cum[max(a-1,0)]-nd); x1=np.searchsorted(cum,cum[min(z,len(cum)-1)]+nd); 
            if I and x0<=I[-1][1]: I[-1][1]=max(x1,I[-1][1])
            else: I.append([x0,x1])
        out.append((y,I))
    P=[];live=[]                                          # one thread as long as the next row lies beside the last
    for y,I in out:
        new=[]
        for a,z in I:
            m=[t for t in live if t[1]<z and t[2]>a]
            if m: t=m[0]; live.remove(t); L=t[0]
            else: L=[]
            fwd=len(L)%2==0; q=[(a,y),(z,y)] if fwd else [(z,y),(a,y)]; L.append(q); new.append((L,a,z))
        P+=[t[0] for t in live]; live=new
    P+=[t[0] for t in live]; S=[]
    for L in P:
        pts=[]
        for q in L:
            if pts:                                       # the small loop left at each turn
                (x0,y0),(x1,y1)=pts[-1],q[0]; s=1 if q[0][0]>q[1][0] else -1; X=max(x0*s,x1*s)*s+s*2.6; pts+=[(X,y0+.15*(y1-y0)),(X,y1-.15*(y1-y0))]
            pts+=q
        S.append(np.array(pts,float)[:,::-1] if vert else np.array(pts,float))
    return S
if __name__=="__main__":
    A=rows(sound,hole,2.2,34); s2=sound.copy(); 
    for l in A:
        for a,b in zip(l[:-1],l[1:]):
            if a[1]==b[1]: y=int(a[1]); x0,x1=sorted((int(a[0]),int(b[0]))); s2[y:y+2,x0:x1]+=.8     # the first thread is something to hold on to
    s2[hole]=0; B=rows(s2,hole,4.4,30,True)
    save("q04-darn-without-its-holes",A+B,(W,H),seed=14,px=3200,params=dict(need=34,pitch=2.2,holes=24))
