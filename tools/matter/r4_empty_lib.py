"""empty: measure the blank, not the ink. Everything on a grid of L px on the long side."""
import json, glob, random
from pathlib import Path
import numpy as np
from numba import njit
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from skimage.morphology import skeletonize, remove_small_objects
Image.MAX_IMAGE_PIXELS=None
R=Path(__file__).resolve().parents[2]; W=R/".local/matter/out/r4-empty/work"
C=R/".local/gesture/corpus"; L=1000
# crop boxes by eye (fractions x0,y0,x1,y1): the sheet or the plate, without mounts and scanner edges
CROP={"matisse/KKS10069":(.03,.02,.97,.98),"matisse/KKS10070":(.03,.02,.97,.98),"matisse/KKS10071":(.02,.03,.98,.95),
"matisse/KKS10289_5":(.02,.03,.98,.97),"matisse/KKS10289_6":(.02,.03,.98,.97),"matisse/KKS13215":(.03,.02,.97,.98),
"matisse/KKS13216":(.02,.03,.98,.97),"matisse/KKS13600":(.02,.03,.98,.97),"matisse/KKS1966-159":(.03,.02,.97,.98),
"matisse/KKS1971-302":(.03,.02,.97,.98),"matisse/KKS1971-93":(.02,.02,.98,.98),"matisse/KKS21178":(.12,.1,.88,.8),
"hokusai/57252":(.09,.08,.91,.92),"hokusai/57254":(.09,.09,.91,.91),"hokusai/57257":(.08,.08,.92,.93),"hokusai/57259":(.08,.06,.92,.92),
"hokusai/57263":(.09,.07,.83,.85),"hokusai/57265":(.075,.07,.94,.93),"hokusai/57267":(.07,.05,.92,.92),"hokusai/57270":(.09,.07,.91,.93),
"hokusai/57271":(.09,.07,.91,.93),"hokusai/57272":(.09,.09,.91,.9),"hokusai/57279":(.07,.05,.91,.91),"hokusai/57285":(.07,.06,.93,.94),
"hokusai/57288":(.05,.04,.95,.96),
"ingres/334075":(.03,.03,.97,.97),"ingres/337339":(.03,.03,.97,.97),"ingres/337431":(.05,.04,.95,.96),"ingres/337445":(.04,.04,.96,.96),
"ingres/337473":(.04,.04,.96,.96),"ingres/366342":(.05,.04,.95,.96),"ingres/409002":(.05,.04,.95,.96),"ingres/409005":(.05,.04,.95,.96)}
def scan(key,k=.10):
    im=Image.open(C/f"{key}.jpg").convert("L"); w,h=im.size; a,b,c,d=CROP[key]
    im=im.crop((int(a*w),int(b*h),int(c*w),int(d*h))); s=2*L/max(im.size); im=im.resize((int(im.width*s),int(im.height*s)),Image.LANCZOS)
    g=np.asarray(im,float)/255; bg=ndi.percentile_filter(ndi.zoom(g,.125,order=1),75,size=31); bg=ndi.zoom(bg,np.array(g.shape)/bg.shape,order=1)
    m=(bg-g)>k; m=remove_small_objects(m,40)
    h2,w2=m.shape[0]//2*2,m.shape[1]//2*2
    return m[:h2,:w2].reshape(h2//2,2,w2//2,2).any((1,3))
def ours(f):
    d=json.loads(Path(f).read_text()); return raster([s["p"] for s in d["strokes"]],d["size"])
def raster(strokes,size):
    k=L/max(size); im=Image.new("L",(round(size[0]*k),round(size[1]*k)),0); D=ImageDraw.Draw(im)
    for p in strokes:
        if len(p)>1: D.line([tuple(np.asarray(v)*k) for v in p],fill=255,width=max(1,round(.4*k)))
    return np.asarray(im)>0
def dist(m,wall=True):
    q=np.pad(m,1,constant_values=wall); return ndi.distance_transform_edt(~q)[1:-1,1:-1]
@njit
def _tree(order,D,H,Wd):
    """flood from the deepest blank down; when two rooms meet, note the door"""
    n=H*Wd; par=np.full(n,-1); peak=np.zeros(n,np.int64); lab=np.full(n,-1)
    out=[]
    def_f=0
    for i in order:
        y,x=i//Wd,i%Wd; best=-1
        roots=[-1]
        for dy in (-1,0,1):
            for dx in (-1,0,1):
                yy,xx=y+dy,x+dx
                if (dy or dx) and 0<=yy<H and 0<=xx<Wd:
                    j=yy*Wd+xx
                    if par[j]>=0:
                        r=j
                        while par[r]!=r: par[r]=par[par[r]]; r=par[r]
                        if r not in roots: roots.append(r)
        if len(roots)==1: par[i]=i; peak[i]=i; lab[i]=i; continue
        b=roots[1]
        for r in roots[2:]:
            if D[peak[r]]>D[peak[b]]: b=r
        par[i]=b
        for r in roots[1:]:
            if r!=b: out.append((peak[r],peak[b],i)); par[r]=b
    return out
def rooms(D,minr=12,ratio=.8):
    """each room: peak (y,x), r, door radius m, door (y,x), peak it opens to. m=0: sealed"""
    H,Wd=D.shape; f=D.ravel(); o=np.argsort(-f,kind="stable"); o=o[f[o]>0]
    ev=_tree(o,f,H,Wd); got={}
    for p,b,d in ev:
        if f[p]>=minr and f[d]/f[p]<ratio: got[p]=(f[p],f[d],d,b)
    # roots of sealed components
    lab,n=ndi.label(D>0,np.ones((3,3))); 
    if n:
        for q in ndi.maximum_position(D,lab,range(1,n+1)):
            i=int(q[0])*Wd+int(q[1])
            if f[i]>=minr: got[i]=(f[i],0.,-1,-1)
    return [dict(p=divmod(int(p),Wd),r=float(v[0]),m=float(v[1]),d=divmod(int(v[2]),Wd) if v[2]>=0 else None,to=divmod(int(v[3]),Wd) if v[3]>=0 else None) for p,v in sorted(got.items(),key=lambda t:-t[1][0])]
@njit
def _ray(m,y,x,dy,dx,skip):
    H,Wd=m.shape; t=0.; out=False
    while True:
        t+=.7; yy=int(round(y+dy*t)); xx=int(round(x+dx*t))
        if yy<0 or xx<0 or yy>=H or xx>=Wd: return t,1
        if not m[yy,xx]: out=True
        elif out and t>skip: return t,0
def flanks(m,step=5,win=7):
    """for bits of line: free distance on each side, (y,x,ny,nx,a,edge_a,b,edge_b)"""
    sk=skeletonize(m); ys,xs=np.nonzero(sk); rng=np.random.default_rng(0); pick=rng.permutation(len(ys))[:len(ys)//step]
    H,Wd=m.shape; o=[]
    for i in pick:
        y,x=ys[i],xs[i]; w=sk[max(0,y-win):y+win+1,max(0,x-win):x+win+1]; q=np.argwhere(w)
        if len(q)<8: continue
        ev,V=np.linalg.eigh(np.cov((q-q.mean(0)).T)); 
        if ev[0]>.12*ev[1]: continue
        n=V[:,0]; a,ea=_ray(m,y,x,n[0],n[1],3); b,eb=_ray(m,y,x,-n[0],-n[1],3); o.append((y,x,n[0],n[1],a,ea,b,eb))
    return np.array(o).reshape(-1,8)
def ends(m):
    """line ends: how far from the tip, straight on, to the next ink"""
    sk=skeletonize(m); nb=ndi.convolve(sk.astype(int),np.ones((3,3),int),mode="constant")-1
    lab,n=ndi.label(sk,np.ones((3,3))); sz=np.bincount(lab.ravel()); o=[]
    for y,x in np.argwhere(sk&(nb==1)):
        if sz[lab[y,x]]<25: continue
        # walk back 12 px along the skeleton
        py,px=y,x; seen={(y,x)}
        for _ in range(12):
            c=[(py+a,px+b) for a in(-1,0,1) for b in(-1,0,1) if 0<=py+a<m.shape[0] and 0<=px+b<m.shape[1] and sk[py+a,px+b] and (py+a,px+b) not in seen]
            if not c: break
            py,px=c[0]; seen.add((py,px))
        v=np.array([y-py,x-px],float); nrm=np.hypot(*v)
        if nrm<5: continue
        v/=nrm; t,e=_ray(m,y,x,v[0],v[1],3); o.append((y,x,v[0],v[1],t,e))
    return np.array(o).reshape(-1,6)
def summary(m):
    D=dist(m); ro=rooms(D); s=min(m.shape); r=np.array([q["r"] for q in ro]) ; rt=np.array([q["m"]/q["r"] for q in ro[1:]]) 
    fl=flanks(m); en=ends(m); tot=m.size
    o=dict(ink=m.mean()*100,big=2*r[0]/s if len(r) else 0,r1r2=r[0]/r[1] if len(r)>1 else np.nan,r1r5=r[0]/r[4] if len(r)>4 else np.nan,rooms=len(r))
    o["shut"]=np.mean(rt==0) if len(rt) else np.nan; o["ajar"]=np.mean((rt>0)&(rt<.35)) if len(rt) else np.nan; o["open"]=np.mean(rt>=.35) if len(rt) else np.nan
    if len(fl): o["flank"]=np.median(np.abs(np.log2(fl[:,4]/fl[:,6]))); o["flank3"]=np.mean(np.abs(np.log2(fl[:,4]/fl[:,6]))>3)
    o["ends"]=len(en); o["run"]=np.median(en[:,4])/s if len(en) else np.nan
    return o
