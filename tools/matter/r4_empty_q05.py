"""q05: a cleared woodblock. Paper lies on the lines and sags between them (membrane: lap u = -1, u=0 on ink, free at the sheet's edge).
The gouge left ridges between its scoops. A ridge prints where the paper hangs low enough to touch it. The lines are NOT drawn."""
from r4_empty_lib import *; from ink import save
from scipy.sparse import coo_matrix; from scipy.sparse.linalg import cg
import scipy.sparse as sp
def sag(m):
    H,Wd=m.shape; n=H*Wd; idx=np.arange(n).reshape(H,Wd); f=~m; A=[];B=[];deg=np.zeros(n)
    for a,b in((idx[:,:-1],idx[:,1:]),(idx[:-1],idx[1:])):
        a=a.ravel();b=b.ravel(); A+=[a,b];B+=[b,a]
    A=np.concatenate(A);B=np.concatenate(B); G=coo_matrix((np.ones(len(A)),(A,B)),(n,n)).tocsr(); La=sp.diags(np.asarray(G.sum(1)).ravel())-G
    q=np.flatnonzero(f.ravel()); M=La[q][:,q]; from scipy.sparse.linalg import spsolve
    u=np.zeros(n); u[q]=spsolve(M.tocsc(),np.ones(len(q))); return u.reshape(H,Wd)
def scoops(size,rng,w=3.1,lo=14,hi=46,grain=.05):
    """ridges between passes of the gouge: short, slightly bowed, roughly with the grain"""
    o=[]; y=0
    while y<size[1]+4:
        x=-rng.random()*40
        while x<size[0]:
            l=rng.uniform(lo,hi); a=grain+rng.normal()*.05; b=rng.normal()*.9; t=np.linspace(0,1,int(l/.5)); o.append((np.c_[x+t*l,y+rng.normal()*.35+a*(t-.5)*l+b*4*t*(1-t)],np.sin(np.pi*np.clip(t,0.02,.98))**.4*rng.uniform(.75,1.1))); x+=l*rng.uniform(.8,1.0)
        y+=w
    return o
def prints(u,k,ridges,top,span):
    """top: sag (sorted share) at which the tallest ridge touches"""
    H,Wd=u.shape; o=[]
    for p,h in ridges:
        i=np.clip((p[:,1]*k).astype(int),0,H-1); j=np.clip((p[:,0]*k).astype(int),0,Wd-1); on=(u[i,j]>top+span*(1-h))&(p[:,0]>0)&(p[:,0]*k<Wd)&(p[:,1]>0)&(p[:,1]*k<H)
        lab,_=ndi.label(on); o+=[p[s[0]] for s in ndi.find_objects(lab) if s[0].stop-s[0].start>3]
    return o
if __name__=="__main__":
    src=json.load(open(W.parent/"all/q03-stops-short.json")); size=(420,297); g=600/420
    im=Image.new("L",(600,int(297*g)),0); d=ImageDraw.Draw(im); [d.line([tuple(np.array(v)*g) for v in s["p"]],fill=255,width=1) for s in src["strokes"]]
    m=np.asarray(im)>0; u=sag(m); print("sag pct",np.percentile(u,[50,75,90,95,99,100]).round()); np.save(W/"q05-u.npy",u)
    Image.fromarray((255*(u/u.max())**.5).astype("uint8")).save(W/"q05-sag.png")
    S=prints(u,g,scoops(size,np.random.default_rng(2)),np.percentile(u,45),np.percentile(u,70)*1.0); print(len(S))
    save("r4-empty","q05-where-paper-sags",S,size=size,seed=2,params=dict(lines="q03-stops-short, not drawn"))
