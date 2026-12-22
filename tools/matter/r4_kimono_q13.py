"""q13: leftovers as ancestors. A ground is ruled, most of it is swept off the sheet, the next rows are laid on whatever is left, and so on for five generations.
Pen width tells nothing here; the only sign of age is what lies on what."""
from r4_kimono_lib import *; from r4_kimono_push import wander; from r4_kimono_beads import Field
from PIL import Image,ImageDraw; from scipy.ndimage import distance_transform_edt as edt,gaussian_filter
from skimage.measure import find_contours
r=np.random.default_rng(90); W,H=1300,900
def dist(S):
    im=Image.new("L",(W,H),255); d=ImageDraw.Draw(im)
    for s in S: d.line([tuple(p) for p in s],fill=0)
    return edt(np.asarray(im)>0)
def inside(S,m=14): return [s for s in S if (s.min()>m) and (s.max(0)<[W-m,H-m]).all()]
def laid(S,mask,p,rows):
    D=gaussian_filter(dist(S),1.); out=[]
    for k in range(1,rows+1):
        for q in find_contours(D,k*p+.6):
            q=q[:,::-1]; i=q.astype(int).clip(0,[W-1,H-1]); m=mask[i[:,1],i[:,0]]; e=np.flatnonzero(np.diff(np.r_[0,m.astype(int),0]))
            out+=[q[a:b][::3] for a,b in zip(e[::2],e[1::2]) if b-a>16]
    return out
yy,xx=np.mgrid[0:H,0:W]
S=[l for _,l in scan(blob(r,(620,440),330,5,.25,sq=.8),4.6,-22)]; first=sum(np.hypot(*np.diff(s,axis=0).T).sum() for s in S)
for g in range(5):
    F=Field(.9); F.add(S)
    for _ in range((7,7,6,5,3)[g]):                        # broad sweeps, straight across and off the sheet
        X=F.P[int(r.integers(len(F.P)))]; h=r.uniform(0,6.28); F.shove(*wander(r,X-330*np.array([np.cos(h),np.sin(h)]),h,int(r.uniform(520,800)),float(r.choice([30,55,85])),.012),W,H,it=4)
    S=inside(F.strokes(4))
    if g<4:
        X=np.vstack(S); c=X[int(r.integers(len(X)))]; R=(150,190,170,210)[g]; mask=(np.hypot((xx-c[0])/1.5,yy-c[1])<R)&(xx>30)&(xx<W-30)&(yy>30)&(yy<H-30); S=S+laid(S,mask,(3.2,5.2,2.8,4.)[g],(16,14,22,17)[g])
    print(g,len(S),flush=True)
save("q13-five-times-swept-and-laid-on-the-rest",S,(W,H),seed=90,px=3200,params=dict(generations=5))
