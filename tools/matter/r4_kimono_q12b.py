"""q12 again, with thickness. A crew no longer rules straight: its first row lies along the nearest bank and each row lies on the last,
so new fill takes its shape from an edge that is itself old fill. Then more is pushed aside."""
from r4_kimono_lib import *; from r4_kimono_push import wander; from r4_kimono_beads import Field
from PIL import Image,ImageDraw; from scipy.ndimage import distance_transform_edt as edt,gaussian_filter
from skimage.measure import find_contours
r=np.random.default_rng(64); W,H=1300,900
def dist(S):
    im=Image.new("L",(W,H),255); d=ImageDraw.Draw(im)
    for s in S: d.line([tuple(p) for p in s],fill=0)
    return edt(np.asarray(im)>0)
def bank(S,c,reach,p,yarn):
    D=gaussian_filter(dist(S),1.2); yy,xx=np.mgrid[0:H,0:W]; X=np.hypot(xx-c[0],yy-c[1]); out=[];used=0
    for k in range(1,60):
        n=0
        for q in find_contours(D,k*p+.8):
            q=q[:,::-1]; m=(np.hypot(*(q-c).T)<reach*(1-.006*k))&(q[:,0]>25)&(q[:,0]<W-25)&(q[:,1]>25)&(q[:,1]<H-25); e=np.flatnonzero(np.diff(np.r_[0,m.astype(int),0]))
            for a,b in zip(e[::2],e[1::2]):
                if b-a>14: l=q[a:b][::3]; out.append(l); L=np.hypot(*np.diff(l,axis=0).T).sum(); used+=L; n+=1
            if used>yarn: return out
        if not n: break
    return out
F=Field(.9)
def straight(c,wide,high,ang,p): return [l for _,l in scan(af.rotate(box(c[0]-wide,c[1]-high,c[0]+wide,c[1]+high),ang),p,ang)]
F.add(straight((330,560),215,170,-7,3.6)); F.add(straight((880,300),260,120,96,5.4))
for rnd,(np_,nb) in enumerate(((5,3),(4,3),(3,2),(2,0))):
    for _ in range(np_):
        X=F.P; p=X[int(r.integers(len(X)))]; h=r.uniform(0,6.28); p=p-150*np.array([np.cos(h),np.sin(h)]); R=float(r.choice([13,22,36,55,78])); F.shove(*wander(r,p,h,int(r.uniform(260,520)),R,.025,grow=r.uniform(0,.5)),W,H)
    for _ in range(nb):
        S=F.strokes(2); X=F.P[np.all((F.P>60)&(F.P<[W-60,H-60]),axis=1)]; c=X[int(r.integers(len(X)))]; F.add(bank(S,c,r.uniform(90,210),float(r.choice([2.6,3.4,4.8])),r.uniform(5000,14000)))
    print(rnd,len(F.P))
S=[s for s in F.strokes(4) if (s.min()>8) and (s.max(0)<[W-8,H-8]).all()]; print(F.P.min(0),F.P.max(0)); save("q12-new-rows-lie-on-old-edges",S,(W,H),seed=64,px=3200,params=dict(thickness=.9,rounds=4))
