"""q09: who stops at whom, in a circle. Kind 0 stops at 1 and cuts 2; 1 stops at 2 and cuts 0; 2 stops at 0 and cuts 1.
A cut line loses everything beyond the cut. New lines start beside their own kind or, sometimes, anywhere."""
from r4_kimono_lib import *
r=np.random.default_rng(23); W,H=900,640; own=-np.ones((H,W),int); idx=np.zeros((H,W),int); L=[]; PITCH=[3.4,5.2,2.6]; BEND=[.0025,.0012,.006]; cuts=0; stops=np.zeros((3,3),int)
def free(x,y,R,k):
    a=own[max(0,int(y)-R):int(y)+R+1,max(0,int(x)-R):int(x)+R+1]; return (a<0).all()
def birth(k):
    m=[i for i,l in enumerate(L) if l["k"]==k and len(l["p"])>25]
    if m and r.random()<.93:
        l=L[m[int(len(m)*r.random()**.5)]]; i=int(r.integers(0,max(1,len(l["p"])//3))); s=r.choice([-1,1]); p=np.array(l["p"][i])+s*PITCH[k]*np.array([-np.sin(l["a"][i]),np.cos(l["a"][i])]); return p,l["a"][i],l["c"]+r.normal()*BEND[k]*.06,l
    return r.uniform([40,40],[W-40,H-40]),r.uniform(0,2*np.pi),r.normal()*BEND[k],None
live=[]
for step in range(9000):
    if len(live)<26:
        k=int(r.integers(3)); p,a,c,par=birth(k)
        if 14<p[0]<W-14 and 14<p[1]<H-14 and free(*p,max(1,int(PITCH[k]*.6)),k):
            L.append(dict(k=k,p=[tuple(p)],a=[a],c=c,x=p,h=a,room=int(r.gamma(3,95)))); live.append(len(L)-1)
    for i in list(live):
        l=L[i]
        for _ in range(3):
            l["h"]+=l["c"]; d=np.array([np.cos(l["h"]),np.sin(l["h"])]); q=l["x"]+d; X,Y=int(q[0]),int(q[1])
            if not(12<q[0]<W-12 and 12<q[1]<H-12) or len(l["p"])>l["room"]: live.remove(i); break
            z=l["x"]+2.0*d; o=own[int(z[1]),int(z[0])]; o=o if o!=i else -1
            if o>=0:
                kk=L[o]["k"]
                if kk==l["k"] or kk==(l["k"]+1)%3: stops[l["k"],kk]+=1; live.remove(i); break
                j=idx[int(z[1]),int(z[0])]; cuts+=1          # it is the kind I cut: all beyond this point falls away
                for u,(x,y) in enumerate(L[o]["p"][j:]):
                    if own[int(y),int(x)]==o: own[int(y),int(x)]=-1
                del L[o]["p"][j:]; del L[o]["a"][j:]
                if o in live: live.remove(o)
                if o<i and i not in live: break
            l["x"]=q; l["p"].append(tuple(q)); l["a"].append(l["h"]); own[Y,X]=i; idx[Y,X]=len(l["p"])-1
S=[np.array(l["p"]) for l in L if len(l["p"])>3]; print(len(L),cuts,stops,[sum(len(l["p"]) for l in L if l["k"]==k) for k in range(3)])
save("q09-stops-in-a-circle",S,(W,H),seed=23,px=3200,params=dict(cuts=cuts,lines=len(L)))
