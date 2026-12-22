"""q04: the blank of a lithograph is a film of water. A dampening roller (circumference C) picks up ink where it has rolled over
lines and then brings less water one turn later; where the film is too thin the blank takes ink, and that ink dirties the roller again.
The roller also sways sideways. Drawn: the lines, and the runs where the blank failed (one pen line per track of the roller)."""
from r4_empty_lib import *; from ink import save
import json
def go(strokes,size,C=118.,sway=7.,swayT=171.,pick=.55,keep=.72,need=.30,step=1.5,dy=.5,seed=0,turns=1):
    n=int(size[0]/step)+20; ny=int(size[1]/dy); nc=int(C/dy); rng=np.random.default_rng(seed)
    k=4; im=Image.new("L",(int(size[0]*k),int(size[1]*k)),0); d=ImageDraw.Draw(im)
    for s in strokes: d.line([tuple(v*k) for v in np.asarray(s)],fill=255,width=3)
    ink=ndi.uniform_filter(np.asarray(im)/255.,(int(2*k),int(step*k)))
    dirt=np.zeros((nc,n)); film=1+.16*np.cumsum(rng.normal(size=n))/np.sqrt(n)*2; scum=np.zeros((ny,n),bool); X=np.zeros((ny,n))
    for r in range(turns):
        for j in range(ny):
            y=j*dy; ph=j%nc; x=(np.arange(n)-10)*step+sway*np.sin(2*np.pi*(y+r*size[1])/swayT); X[j]=x
            xi=np.clip((x*k).astype(int),0,ink.shape[1]-1); yi=min(int(y*k),ink.shape[0]-1); a=ink[yi,xi]
            w=film*(1-dirt[ph]); on=(w<1-need)&(a<.15); scum[j]=on
            dirt[ph]=np.clip(dirt[ph]*keep+pick*np.minimum(1,a*1.6)+.34*on,0,1)
            dirt[ph]=.88*dirt[ph]+.06*(np.roll(dirt[ph],1)+np.roll(dirt[ph],-1))
    out=[]
    for i in range(n):
        lab,m=ndi.label(scum[:,i]); 
        for sl in ndi.find_objects(lab):
            a,b=sl[0].start,sl[0].stop
            if (b-a)*dy>1.2: out.append(np.c_[X[a:b,i],np.arange(a,b)*dy])
    return out,scum
if __name__=="__main__":
    src=json.load(open(W.parent/"all/q03-stops-short.json")); S=[np.array(s["p"])*.62+[30,18] for s in src["strokes"]]
    size=(320,640); S=[s[(s[:,1]>=6)] for s in S]; S=[s for s in S if len(s)>1]
    o,sc=go(S,size); print(len(o),sum(np.ptp(s[:,1]) for s in o),"share failed by eighth",np.round([a.mean() for a in np.array_split(sc,8)],3))
    save("r4-empty","q04-water-fails",S+o,size=size,px=2400,params=dict(C=118,source="q03-stops-short"))
