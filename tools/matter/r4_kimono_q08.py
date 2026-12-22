"""q08: a loom that is never finished. Rows lie on the rows below. Yarn runs out, is unpicked from any uncovered heap, and keeps the bends of its old place."""
from r4_kimono_lib import *
from scipy.ndimage import gaussian_filter1d as gf
def loom(seed,W=1160,H=760,sittings=70,crew=None,keep=.8,ball=16000,log=False,tension=1.0,steam=0.):
    r=np.random.default_rng(seed); h=np.zeros(W); heaps=[]; stat=dict(unpicked=0,ranout=0,left=0)
    crew=crew or [dict(at=.1,reach=170,t=2.2,white=0),dict(at=.35,reach=250,t=3.4,white=0),dict(at=.62,reach=230,t=2.6,white=1),dict(at=.88,reach=140,t=1.9,white=0)]
    for c in crew: c["yarn"]=dict(left=ball*r.uniform(.5,1.4),kinks=[],white=c["white"],t=c["t"],s=0.)
    def unpick(c):
        """rows nothing lies on, taken from their last end back; the nearest heap to where the weaver sits"""
        best=None
        for q in heaps:
            if len(q["rows"])<8: continue
            n=0; g=h.copy()
            for R in q["rows"][::-1]:
                if np.abs(g[R["a"]:R["b"]]-R["top"]).max()>1e-6: break
                g[R["a"]:R["b"]]=R["under"]; n+=1
            if n>7:
                k=abs((q["rows"][-1]["a"]+q["rows"][-1]["b"])/2/W-c["at"])-.0006*n
                if best is None or k<best[0]: best=(k,q,n)
        if best is None: return False
        _,q,n=best; n=int(max(6,n*r.uniform(.45,1))); y=dict(left=0.,kinks=[],white=q["white"],t=q["t"],s=0.)
        for R in q["rows"][-n:][::-1]:
            h[R["a"]:R["b"]]=R["under"]; L=R["len"]
            y["kinks"]+=[(y["left"]+L-s,k) for s,k in R["kinks"] if k>.12]; y["left"]+=L
        y["kinks"].sort(); del q["rows"][-n:]; q["cut"]=True; c["yarn"]=y; stat["unpicked"]+=n; return True
    for it in range(sittings):
        c=crew[int(r.integers(len(crew)))]; m=int(np.clip((c["at"]+r.normal()*.10)*W,0,W-1)); lo,hi=max(0,m-c["reach"]),min(W,m+c["reach"]); k=lo+int(np.argmin(gf(h[lo:hi],14)))
        half=int(r.uniform(.3,.95)*c["reach"]); a,b=max(0,k-half),min(W,k+half); rows=[]; Y=c["yarn"]; will=int(r.uniform(25,130)); st=r.choice([1,1,2,3]); right=1; q=dict(rows=rows,white=Y["white"],t=Y["t"],by=c["at"]); heaps.append(q)
        for j in range(will):
            if b-a<16 or h[a:b].mean()>H*.97: break
            if Y["left"]<=0:
                stat["ranout"]+=1; 
                if not unpick(c): break
                Y=c["yarn"]
                if q["rows"] is rows and not rows: q["white"],q["t"]=Y["white"],Y["t"]
                else: rows=[]; q=dict(rows=rows,white=Y["white"],t=Y["t"],by=c["at"]); heaps.append(q)
                a,b=max(a,0),min(b,W); 
            T=h[a:b].copy(); d=Y["t"]; x=np.arange(b-a); 
            if Y["left"]<b-a:                                   # runs out in mid row
                n=max(8,int(Y["left"])); a,b=(a,a+n) if right else (b-n,b); b=min(b,W);a=max(a,0); T=h[a:b].copy(); x=np.arange(b-a)
            press=np.clip(1-(T-T.mean())*.035/d*2,.4,1.6); S0=gf(T,tension,mode="nearest"); y=np.maximum(S0+d*press,T+.45*d)
            ln=np.hypot(1,np.gradient(y)); cum=np.cumsum(ln if right else ln[::-1]); L=cum[-1]; new=[]
            while Y["kinks"] and Y["kinks"][0][0]<Y["s"]+L:
                s,kk=Y["kinks"].pop(0); u=int(np.searchsorted(cum,s-Y["s"])); u=min(u,b-a-1); u=u if right else b-a-1-u; amp=kk*keep*d*1.5; v=x-u; w=3.5+kk*3; y=y+amp*np.exp(-.5*(v/w)**2)-.35*amp*np.exp(-.5*((v-(1 if right else -1)*2.6*w)/(1.6*w))**2); new.append((s-Y["s"],kk*keep*(1-steam)))
            y=np.maximum(y,T+.4*d); cv=np.abs(np.gradient(np.gradient(gf(y,1.5)))); pk=np.flatnonzero((cv>.09)&(cv>=np.roll(cv,1))&(cv>np.roll(cv,-1)))
            new+=[(float(cum[p] if right else L-cum[p]),min(.8,float(cv[p])*3)) for p in pk]; new.append((L,1.))
            rows.append(dict(a=a,b=b,under=h[a:b].copy(),top=y,right=right,len=L+d,kinks=new)); h[a:b]=y; Y["left"]-=L+d; Y["s"]+=L+d; right=1-right
            if Y["left"]<=0: continue
            a=a+st if a>0 and h[a-1]<h[a]-d*.5 else max(0,a-st); b=b-st if b<W and h[b]<h[b-1]-d*.5 else min(W,b+st)
        if r.random()<.3: c["at"]=float(np.clip(c["at"]+r.normal()*.2,.03,.97))
    S=[]
    for q in heaps:
        if q["white"] or not q["rows"]: continue
        S.append(np.vstack([ (np.c_[np.arange(R["a"],R["b"]),H-R["top"]] if R["right"] else np.c_[np.arange(R["a"],R["b"]),H-R["top"]][::-1]) for R in q["rows"]]))
    print(stat,len(heaps),"heaps",h.max()); return S,stat,heaps
if __name__=="__main__":
    S,stat,hp=loom(17); save("q08-unpicked-and-used-again",[s+[40,40] for s in S],(1240,840),seed=17,px=3200,params=stat)
