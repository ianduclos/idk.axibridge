"""q09: a tapered bottle rolls over a wet drawing. Every turn puts it down again, round the bottle's own point, with what ink is left."""
from r4_large_q08 import *
from scipy.ndimage import gaussian_filter, map_coordinates
def knot(sd,thread,c0,k=1.0,pl=None,seed=3):
    """a hand-sized drawing on a small sheet, pleated, opened and mended"""
    r=np.random.default_rng(seed); P=Pleated(); pl=pl or [((900,0),np.pi/2-.2,55,.10),((0,120),.1,45,-.08),((800,0),np.pi/2+.12,70,.05),((0,205),-.15,60,.05)]; [P.pleat(*a) for a in pl]; b=P.bounds()
    c=np.array([b[2]-175,b[1]+165]); A=P.draw(solid(sd,"thicket",c,1.,k)); M,pol=mended(A,P,thread,200); A=clip(A,pol.buffer(.6),out=True); o=A+M; q=np.vstack([s["p"] for s in o]); m=(q.min(0)+q.max(0))/2; print("knot size",np.ptp(q,axis=0).round()); return [{**s,"p":s["p"]-m+c0} for s in o]
def wetfield(r,W,H,cell=2.,blur=9):
    f=sum(a*(lambda g:(g-g.mean())/g.std())(gaussian_filter(r.normal(size=(int(H/cell)+1,int(W/cell)+1)),b/cell)) for a,b in((1,38),(.75,blur),(.35,2.2))); return f/f.std()
def left(o,F,lev,o0,cell=2.):
    """the stretches still wet enough at this turn"""
    out=[]
    for s in o:
        p=rs(s["p"],.8); q=(p-o0)/cell; v=map_coordinates(F,[q[:,1],q[:,0]],order=1,mode="nearest"); j=np.flatnonzero(np.diff(np.r_[0,(v>lev).astype(int),0])); out+=[{**s,"p":p[a:b]} for a,b in zip(j[::2],j[1::2]) if b-a>2]
    return out
def turn(o,ap,a): R=rot(a).T; return [{**s,"p":(s["p"]-ap)@R+ap} for s in o]
if __name__=="__main__":
    W,H=1500,760; r=np.random.default_rng(5); c=np.array([210.,520.]); K=knot(36,2600,c,.95); ap=np.array([1010.,1240.]); st=.262*1.0
    F=wetfield(r,520,520); o=list(K); lev=[-.75,-.2,.3,.75,1.15,1.55]
    for k,l in enumerate(lev,1): o+=turn(left(K,F,l,c-260),ap,k*st)
    save("q09-bottle",clip(o,box(0,0,W,H)),(W,H),params=dict(apex=ap.tolist(),step=st,levels=lev))
