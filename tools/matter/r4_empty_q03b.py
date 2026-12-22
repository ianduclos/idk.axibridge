"""q03: a line that arrives at another stops short, by a share of the smaller blank it keeps apart"""
from r4_empty_lib import *; from r4_empty_lib import _ray
from ink import save; from shapely.geometry import LineString,Point
from r4_empty_q02b import held
import solids_sewn_gen as G
def rs(p,l=1.): 
    L_=LineString(p); n=max(2,int(L_.length/l)+1); return np.array([L_.interpolate(t).coords[0] for t in np.linspace(0,L_.length,n)])
def shorten(S,size,share=.55,touch=2.5):
    m0=raster(S,size); k=L/max(size); S=[rs(s) for s in S]; gone=[]
    order=sorted(range(len(S)),key=lambda i:len(S[i]))
    for i in order:
        for side in(0,1):
            p=S[i]
            if p is None or len(p)<4: continue
            q=p if side==0 else p[::-1]; e=Point(q[0])
            if not any(j!=i and S[j] is not None and len(S[j])>1 and LineString(S[j]).distance(e)<touch for j in range(len(S))): continue
            # widths of the two blanks this line parts, read a little way in
            w=[]
            for a in np.linspace(.15,.7,6):
                c=int(a*(len(q)-1)); t=q[min(c+3,len(q)-1)]-q[max(c-3,0)]; t/=np.hypot(*t)+1e-9
                if m0.shape[0]>q[c][1]*k>0 and m0.shape[1]>q[c][0]*k>0:
                    w.append(min(_ray(m0,q[c][1]*k,q[c][0]*k,s*t[0],-s*t[1],3)[0] for s in(1,-1))/k)
            if not w: continue
            g=share*np.median(w)/2; n=int(g); gone.append(g); q=q[n:] if len(q)-n>4 else None
            S[i]=None if q is None else (q if side==0 else q[::-1])
    return [s for s in S if s is not None and len(s)>1],gone
if __name__=="__main__":
    S,z=G.generate(3); S=[np.asarray(s["p"] if isinstance(s,dict) else s) for s in S]
    size=(420,297); c=np.array([165,120.]); S=[(s-c)*1.75+np.array([215,140]) for s in S]
    print("closed",held(S,size)); T,g=shorten(S,size); print("opened",held(T,size)); print("gaps mm",np.round(sorted(g),1))
    save("r4-empty","q03-stops-short",T,size=size,seed=3,params=dict(source="solids_sewn_gen 3",share=.55))
